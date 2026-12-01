"""Thread-safe rotating application logging."""

from __future__ import annotations

import logging
import os
import stat
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TextIO

from tidyfiles.filesystem.windows_cleanup import remove_file
from tidyfiles.operations.destination_observation import PathOccupancy, WindowsPathObserver

MAX_LOG_BYTES = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 3
_CONFIGURE_LOCK = threading.Lock()
_HANDLER_MARKER = "_tidyfiles_managed_handler"


def _ordinary_file(path: Path) -> os.stat_result:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ) or info.st_nlink != 1:
        raise OSError("Expected an ordinary log file with one link")
    return info


def _ordinary_directory(path: Path) -> os.stat_result:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise OSError("Expected a log directory without linked ancestors")
    return info


def _directory_identity(path: Path) -> tuple[int, int]:
    for directory in reversed(path.parents):
        _ordinary_directory(directory)
    info = _ordinary_directory(path)
    return info.st_dev, info.st_ino


class _ApplicationLogHandler(RotatingFileHandler):
    def __init__(self, path: Path, max_bytes: int, backup_count: int) -> None:
        self.directory_identity = _directory_identity(path.parent)
        super().__init__(path, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8")

    def _open(self) -> TextIO:
        path = Path(self.baseFilename)
        if _directory_identity(path.parent) != self.directory_identity:
            raise OSError("The log directory changed")
        try:
            _ordinary_file(path)
        except FileNotFoundError:
            pass
        return super()._open()


def application_log_paths(active: Path) -> tuple[Path, ...]:
    """Return the active application log and its recognized archive paths."""
    if active.name != "tidyfiles.log" or not active.is_absolute():
        raise ValueError("An absolute TidyFiles log path is required")
    return (
        active, *(active.with_suffix(f".log.{index}") for index in range(1, LOG_BACKUP_COUNT + 1))
    )


def read_application_log(active: Path, selected: str) -> str:
    path = next((path for path in application_log_paths(active) if path.name == selected), None)
    if path is None:
        raise ValueError("Unknown application log")
    _directory_identity(path.parent)
    expected = _ordinary_file(path)
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if not os.path.samestat(expected, opened) or opened.st_nlink != 1:
            raise OSError("The log changed before it could be read")
        if opened.st_size > MAX_LOG_BYTES:
            stream.seek(opened.st_size - MAX_LOG_BYTES)
            return "Showing the last 5 MiB.\n\n" + stream.read(MAX_LOG_BYTES).decode(
                "utf-8", errors="replace"
            )
        return stream.read(MAX_LOG_BYTES).decode("utf-8", errors="replace")


def clear_application_logs(logger: logging.Logger, active: Path) -> tuple[int, tuple[str, ...]]:
    """Clear current log data and archives while holding the same lock used for writes."""
    paths = application_log_paths(active)
    with _CONFIGURE_LOCK:
        handler = next(
            (item for item in logger.handlers if isinstance(item, _ApplicationLogHandler)
             and Path(item.baseFilename) == active),
            None,
        )
        if handler is None:
            return 0, ("The active application log handler is unavailable.",)
        handler.acquire()
        try:
            return _clear_locked_logs(handler, paths)
        finally:
            handler.release()


def _clear_locked_logs(
    handler: _ApplicationLogHandler, paths: tuple[Path, ...]
) -> tuple[int, tuple[str, ...]]:
    active, *archives = paths
    try:
        if _directory_identity(active.parent) != handler.directory_identity:
            raise OSError("The log directory changed")
    except OSError as error:
        return 0, (str(error),)

    failures = []
    cleared = 0
    try:
        expected = _ordinary_file(active)
        stream = handler.stream
        if stream is None:
            raise OSError("The active log is no longer open at its configured path")
        opened = os.fstat(stream.fileno())
        if not os.path.samestat(expected, opened) or opened.st_nlink != 1:
            raise OSError("The active log is no longer open at its configured path")
        stream.flush()
        stream.truncate(0)
        stream.seek(0, os.SEEK_END)
        cleared += 1
    except OSError as error:
        failures.append(f"{active.name}: {error}")

    for path in archives:
        try:
            if _directory_identity(path.parent) != handler.directory_identity:
                raise OSError("The log directory changed")
            observer = WindowsPathObserver(capture_identity=True)
            observation = observer(str(path))
            if observation.occupancy is PathOccupancy.VACANT:
                continue
            if observation.occupancy is not PathOccupancy.FILE:
                raise OSError(observation.reason or "Expected an ordinary log archive")
            _ordinary_file(path)
            if _directory_identity(path.parent) != handler.directory_identity:
                raise OSError("The log directory changed")
            remove_file(observer, str(path), observation)
            cleared += 1
        except OSError as error:
            failures.append(f"{path.name}: {error}")
    return cleared, tuple(failures)


def configure_logging(
    log_path: Path | str | None,
    *,
    logger_name: str = "tidyfiles",
    max_bytes: int = MAX_LOG_BYTES,
    backup_count: int = LOG_BACKUP_COUNT,
) -> logging.Logger:
    """Configure one rotating file handler, falling back to a no-op handler."""
    if max_bytes <= 0 or backup_count < 0:
        raise ValueError("max_bytes must be positive and backup_count cannot be negative.")

    path = Path(log_path).absolute() if log_path is not None else None
    logger = logging.getLogger(logger_name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    with _CONFIGURE_LOCK:
        managed = [
            handler
            for handler in logger.handlers
            if getattr(handler, _HANDLER_MARKER, False)
        ]
        if len(managed) == 1:
            handler = managed[0]
            configuration = (path, max_bytes, backup_count)
            if (
                isinstance(handler, RotatingFileHandler)
                and getattr(handler, "_tidyfiles_configuration", None) == configuration
            ):
                return logger

        for handler in managed:
            logger.removeHandler(handler)
            handler.close()

        try:
            handler: logging.Handler = (
                _ApplicationLogHandler(path, max_bytes, backup_count)
                if path is not None
                else logging.NullHandler()
            )
        except OSError:
            handler = logging.NullHandler()

        setattr(handler, _HANDLER_MARKER, True)
        setattr(handler, "_tidyfiles_configuration", (path, max_bytes, backup_count))
        if isinstance(handler, RotatingFileHandler):
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s %(levelname)s %(name)s %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )
        logger.addHandler(handler)
    return logger
