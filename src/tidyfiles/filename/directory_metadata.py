"""Read-only directory observations and bounded caching for filename evaluation."""

from __future__ import annotations

import os
import stat
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace

from tidyfiles.collection.collection import FileSystemIdentitySnapshot, normalize_windows_path
from tidyfiles.filename.filename_evaluator import EvaluationCancelledError

_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)

CancelCheck = Callable[[], bool]


@dataclass(frozen=True, slots=True)
class DirectoryMetadataFailure:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class DirectoryMetadataObservation:
    path: str
    normalized_path_key: str
    filesystem_identity: FileSystemIdentitySnapshot | None
    physical_file_count: int | None
    physical_directory_count: int | None
    failure: DirectoryMetadataFailure | None = None
    cache_hit: bool = False
    enumeration_attempted: bool = False

    @property
    def available(self) -> bool:
        return (
            self.failure is None
            and self.physical_file_count is not None
            and self.physical_directory_count is not None
        )


class _ObservationError(Exception):
    def __init__(self, failure: DirectoryMetadataFailure) -> None:
        self.failure = failure
        super().__init__(failure.message)


def _identity(info: os.stat_result) -> FileSystemIdentitySnapshot | None:
    device = getattr(info, "st_dev", None)
    file_id = getattr(info, "st_ino", None)
    if (
        isinstance(device, int)
        and not isinstance(device, bool)
        and isinstance(file_id, int)
        and not isinstance(file_id, bool)
        and file_id != 0
    ):
        return FileSystemIdentitySnapshot(device, file_id)
    return None


def _is_reparse(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & _REPARSE_POINT
    )


def _path_error(error: OSError) -> DirectoryMetadataFailure:
    if isinstance(error, FileNotFoundError):
        code = "missing_directory"
    elif isinstance(error, NotADirectoryError):
        code = "not_a_directory"
    elif isinstance(error, PermissionError):
        code = "inaccessible_directory"
    else:
        code = "filesystem_error"
    detail = error.strerror or str(error)
    return DirectoryMetadataFailure(code, f"{type(error).__name__}: {detail}")


def _absolute_directory(path: str | os.PathLike[str]) -> str:
    value = os.fspath(path)
    if not isinstance(value, str) or not value:
        raise ValueError("directory path must be a nonempty string")
    # abspath is lexical; it does not resolve symlinks or inspect directory contents.
    return os.path.abspath(value)


def _inspect_directory(path: str) -> tuple[str, FileSystemIdentitySnapshot | None]:
    """lstat every component so a static link or reparse path is refused."""
    drive, tail = os.path.splitdrive(path)
    current = drive + os.sep if drive else os.sep
    try:
        info = os.lstat(current)
    except OSError as error:
        raise _ObservationError(_path_error(error)) from error
    if _is_reparse(info):
        raise _ObservationError(
            DirectoryMetadataFailure("linked_path", "Directory path contains a linked root")
        )
    if not stat.S_ISDIR(info.st_mode):
        raise _ObservationError(
            DirectoryMetadataFailure(
                "not_a_directory", "A directory path component is not a directory"
            )
        )

    parts = [part for part in tail.split(os.sep) if part]
    for part in parts:
        current = os.path.join(current, part)
        try:
            info = os.lstat(current)
        except OSError as error:
            raise _ObservationError(_path_error(error)) from error
        if _is_reparse(info):
            raise _ObservationError(
                DirectoryMetadataFailure(
                    "linked_path", "Directory path contains a symlink or reparse point"
                )
            )
        if not stat.S_ISDIR(info.st_mode):
            raise _ObservationError(
                DirectoryMetadataFailure(
                    "not_a_directory", "A directory path component is not a directory"
                )
            )
    return current, _identity(info)


class DirectoryCountCache:
    """A bounded LRU keyed by lexical path plus available directory identity."""

    def __init__(self, *, max_entries: int = 256) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be positive")
        self.max_entries = max_entries
        self._observations: OrderedDict[
            tuple[str, FileSystemIdentitySnapshot], DirectoryMetadataObservation
        ] = OrderedDict()
        self._lock = threading.RLock()

    def invalidate(self, directory_path: str | os.PathLike[str] | None = None) -> None:
        """Drop cached observations for one lexical path, or clear the cache."""
        with self._lock:
            if directory_path is None:
                self._observations.clear()
                return
            key = normalize_windows_path(_absolute_directory(directory_path))
            for cache_key in tuple(self._observations):
                if cache_key[0] == key:
                    self._observations.pop(cache_key, None)

    def refresh(
        self,
        directory_path: str | os.PathLike[str],
        *,
        cancel_check: CancelCheck | None = None,
    ) -> DirectoryMetadataObservation:
        """Force a new observation, bypassing prior successes and failures."""
        return self.observe(directory_path, force=True, cancel_check=cancel_check)

    def observe(
        self,
        directory_path: str | os.PathLike[str],
        *,
        force: bool = False,
        cancel_check: CancelCheck | None = None,
    ) -> DirectoryMetadataObservation:
        path = _absolute_directory(directory_path)
        path_key = normalize_windows_path(path)
        with self._lock:
            if force:
                for cache_key in tuple(self._observations):
                    if cache_key[0] == path_key:
                        self._observations.pop(cache_key, None)
            self._check_cancel(cancel_check)
            try:
                actual_path, identity = _inspect_directory(path)
            except _ObservationError as error:
                return DirectoryMetadataObservation(path, path_key, None, None, None, error.failure)

            cache_key = (path_key, identity) if identity is not None else None
            if cache_key is not None and not force:
                cached = self._observations.pop(cache_key, None)
                if cached is not None:
                    self._observations[cache_key] = cached
                    return replace(cached, cache_hit=True, enumeration_attempted=False)

            observation = self._enumerate(
                actual_path, path_key, identity, cancel_check=cancel_check
            )
            if cache_key is not None:
                self._observations[cache_key] = observation
                while len(self._observations) > self.max_entries:
                    self._observations.popitem(last=False)
            return observation

    @staticmethod
    def _check_cancel(cancel_check: CancelCheck | None) -> None:
        if cancel_check is not None and cancel_check():
            raise EvaluationCancelledError("Filename evaluation was cancelled")

    def _enumerate(
        self,
        path: str,
        path_key: str,
        initial_identity: FileSystemIdentitySnapshot | None,
        *,
        cancel_check: CancelCheck | None,
    ) -> DirectoryMetadataObservation:
        files = directories = 0
        try:
            iterator = os.scandir(path)
        except OSError as error:
            return DirectoryMetadataObservation(
                path,
                path_key,
                initial_identity,
                None,
                None,
                _path_error(error),
                enumeration_attempted=True,
            )

        try:
            with iterator:
                while True:
                    self._check_cancel(cancel_check)
                    try:
                        entry = next(iterator)
                    except StopIteration:
                        break
                    except OSError as error:
                        raise _ObservationError(
                            DirectoryMetadataFailure(
                                "partial_enumeration",
                                f"Directory enumeration was incomplete: {type(error).__name__}: "
                                f"{error.strerror or str(error)}",
                            )
                        ) from error
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError as error:
                        raise _ObservationError(
                            DirectoryMetadataFailure(
                                "partial_enumeration",
                                f"Entry metadata was incomplete: {type(error).__name__}: "
                                f"{error.strerror or str(error)}",
                            )
                        ) from error
                    if _is_reparse(info):
                        continue
                    if stat.S_ISREG(info.st_mode):
                        files += 1
                    elif stat.S_ISDIR(info.st_mode):
                        directories += 1
        except _ObservationError as error:
            return DirectoryMetadataObservation(
                path,
                path_key,
                initial_identity,
                None,
                None,
                error.failure,
                enumeration_attempted=True,
            )

        try:
            _, final_identity = _inspect_directory(path)
        except _ObservationError as error:
            return DirectoryMetadataObservation(
                path,
                path_key,
                initial_identity,
                None,
                None,
                DirectoryMetadataFailure(
                    "directory_changed_during_enumeration",
                    "Directory could not be revalidated after enumeration: "
                    f"{error.failure.message}",
                ),
                enumeration_attempted=True,
            )
        if initial_identity != final_identity and (
            initial_identity is not None or final_identity is not None
        ):
            return DirectoryMetadataObservation(
                path,
                path_key,
                initial_identity,
                None,
                None,
                DirectoryMetadataFailure(
                    "directory_replaced_during_enumeration",
                    "Directory identity changed during enumeration",
                ),
                enumeration_attempted=True,
            )
        return DirectoryMetadataObservation(
            path,
            path_key,
            initial_identity,
            files,
            directories,
            enumeration_attempted=True,
        )
