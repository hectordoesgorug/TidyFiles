"""Journaled, same-directory Repacker execution and recovery."""

from __future__ import annotations

import logging
import ntpath
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import batched
from pathlib import Path
from uuid import UUID, uuid4

from tidyfiles.collection import CollectionEntry, CollectionSnapshot
from tidyfiles.destination_observation import (
    PathObservation,
    PathOccupancy,
    WindowsPathObserver,
)
from tidyfiles.destination_planning import _observed_path_key
from tidyfiles.duplicate_analysis import _observe, _open_read_path
from tidyfiles.filename_evaluator import FileEvaluationContext
from tidyfiles.filename_validation import sanitize_and_validate_filename
from tidyfiles.media_conversion import convert_audio, convert_video
from tidyfiles.media_tools import check_media_tools
from tidyfiles.modifying_jobs import ModifyingJobCoordinator
from tidyfiles.photo_conversion import convert_photo
from tidyfiles.recovery import RecoveryGuard
from tidyfiles.rename_executor import (
    _expected_file,
    _new_staging_path,
    _parents_match,
    _retain,
)
from tidyfiles.repacker import (
    REPACKER_OUTPUT_EXTENSIONS,
    ConversionStatus,
    RepackerOptions,
    RepackerPreferences,
    repack_target_extension,
)
from tidyfiles.transaction_journal import JournalSession, JournalStore
from tidyfiles.transaction_record import (
    EntryOutcome,
    EntryVerification,
    OperationType,
    TransactionEntry,
    TransactionRecord,
    TransactionState,
    VerifiedOutcome,
)
from tidyfiles.verification import IntegrityVerifier, VerificationStatus
from tidyfiles.windows_cleanup import remove_file
from tidyfiles.windows_rename import _check_open_source, bind_rename

_LOGGER = logging.getLogger(__name__)
_INSTALL_ATTEMPTED = frozenset({"before_installation", "before_retirement", "retired"})


class RepackOutcome(StrEnum):
    INSTALLED = "installed"
    SKIPPED = "skipped"
    CONFLICT = "destination_conflict"
    STALE = "stale_source"
    CONVERSION_FAILED = "conversion_failed"
    VERIFICATION_FAILED = "verification_failed"
    INSTALLATION_FAILED = "installation_failed"
    RECOVERED = "recovered"
    RECOVERY_REQUIRED = "recovery_required"
    NOT_PROCESSED = "not_processed"


@dataclass(frozen=True, slots=True)
class RepackEntryResult:
    entry_id: UUID
    source_path: str
    outcome: RepackOutcome
    output_path: str | None = None
    detail: str = ""
    retained_paths: tuple[str, ...] = ()
    cleanup_error: str | None = None
    destination_path: str | None = None


@dataclass(frozen=True, slots=True)
class RepackResult:
    entries: tuple[RepackEntryResult, ...]
    transaction_id: UUID | None = None
    recovery_required: bool = False
    cancelled: bool = False
    detail: str = ""


@dataclass(frozen=True, slots=True)
class RepackProgress:
    job_id: UUID
    entry_id: UUID
    category: str
    category_completed: int
    category_total: int
    completed: int
    total: int


@dataclass(frozen=True, slots=True)
class _Work:
    row: TransactionEntry
    category: str
    options: RepackerOptions
    extension: str


@dataclass(frozen=True, slots=True)
class _Prepared:
    output: PathObservation | None = None
    outcome: RepackOutcome | None = None
    detail: str = ""
    cleanup_error: str | None = None


def _paths(row: TransactionEntry) -> tuple[str, str]:
    assert row.staging_path is not None and row.temporary_path is not None
    return row.staging_path, row.temporary_path


def _at_path(baseline: PathObservation, path: str, parent: PathObservation) -> PathObservation:
    return replace(
        parent, actual_name=ntpath.basename(path), object_metadata=baseline.object_metadata
    )


def _result(
    row: TransactionEntry,
    outcome: RepackOutcome,
    *,
    detail: str = "",
    retained: tuple[str, ...] = (),
    cleanup_error: str | None = None,
) -> RepackEntryResult:
    return RepackEntryResult(
        row.entry_id,
        row.source_path,
        outcome,
        row.destination_path if outcome is RepackOutcome.INSTALLED else None,
        detail,
        retained,
        cleanup_error,
        row.destination_path,
    )


class RepackExecutor:
    def __init__(self, coordinator: ModifyingJobCoordinator, journals: JournalStore) -> None:
        self.coordinator = coordinator
        self.journals = journals

    def _observer(self) -> WindowsPathObserver:
        return WindowsPathObserver(self.journals.managed_paths, capture_identity=True)

    def _cancelled(self, job_id: UUID) -> bool:
        job = self.coordinator.current
        return bool(job and job.job_id == job_id and job.cancel_requested)

    def execute(
        self,
        snapshot: CollectionSnapshot,
        preferences: RepackerPreferences,
        *,
        release_readers: Callable[[], bool] | None = None,
        progress: Callable[[RepackProgress], None] | None = None,
    ) -> RepackResult:
        """Process the authorized snapshot with one modifying job for all categories."""
        results = {
            entry.entry_id: RepackEntryResult(
                entry.entry_id,
                entry.source_path,
                RepackOutcome.NOT_PROCESSED,
            )
            for entry in snapshot.entries
        }
        if snapshot.finalized_entries != snapshot.entries:
            return RepackResult(
                tuple(results.values()), detail="A finalized collection is required"
            )
        try:
            job = self.coordinator.reserve(OperationType.REPACK)
        except RuntimeError as error:
            return RepackResult(tuple(results.values()), detail=str(error))
        journal = None
        try:
            work = self._plan(snapshot.entries, preferences, results, job.job_id)
            if self._cancelled(job.job_id):
                return RepackResult(tuple(results.values()), cancelled=True)
            if not work:
                return RepackResult(tuple(results.values()))
            rows = tuple(item.row for item in work)
            self._check_scope(rows)
            if release_readers is not None and not release_readers():
                raise OSError("Background readers did not release their handles")
            if self._cancelled(job.job_id):
                return RepackResult(tuple(results.values()), cancelled=True)
            record = TransactionRecord.prepared(OperationType.REPACK, rows)
            journal = self.journals.prepare(record)
            self.coordinator.begin_modification(job.job_id, journal)
            self._run(journal, work, results, job.job_id, progress)
            return self._complete(journal, results)
        except Exception as error:
            return self._interrupted(journal, results, str(error), self._cancelled(job.job_id))
        finally:
            if journal is not None and journal.can_modify:
                _retain(journal, "Repacker stopped before finalization")
            self.coordinator.finish(job.job_id)

    def recover(
        self,
        transaction_id: UUID,
        *,
        release_readers: Callable[[], bool] | None = None,
    ) -> RepackResult:
        """Inspect and safely settle one registered transaction, without rerunning encoders."""
        try:
            job = self.coordinator.reserve(OperationType.REPACK)
        except RuntimeError as error:
            return RepackResult((), transaction_id, True, detail=str(error))
        journal = None
        results: dict[UUID, RepackEntryResult] = {}
        try:
            journal = self.journals.open_repack(transaction_id)
            if journal is None:
                return RepackResult(
                    (), transaction_id, detail="No registered Repacker transaction"
                )
            record = journal.record
            results.update(
                (row.entry_id, _result(row, RepackOutcome.NOT_PROCESSED))
                for row in record.entries
            )
            self._check_scope(record.entries, transaction_id)
            if release_readers is not None and not release_readers():
                raise OSError("Background readers did not release their handles")
            if record.state in {TransactionState.FINALIZED, TransactionState.FAILED_SAFE}:
                for row in record.entries:
                    proof = row.verification
                    assert proof is not None
                    if (
                        self._proof(
                            row, installed=proof.outcome is VerifiedOutcome.DESTINATION
                        )
                        is None
                    ):
                        raise OSError(
                            "The completed transaction's recorded outcome has changed"
                        )
                    results[row.entry_id] = _result(
                        row,
                        RepackOutcome.INSTALLED
                        if proof.outcome is VerifiedOutcome.DESTINATION
                        else RepackOutcome.RECOVERED,
                    )
                journal.retire_completed_repack()
                return RepackResult(tuple(results.values()), transaction_id)
            self.coordinator.begin_modification(job.job_id, journal, recovery=True)
            for row in record.entries:
                results[row.entry_id] = self._settle(journal, row, allow_retirement=True)
                if not journal.can_modify:
                    break
            return self._complete(journal, results)
        except Exception as error:
            if journal is None:
                return RepackResult((), transaction_id, True, detail=str(error))
            return self._interrupted(journal, results, str(error), self._cancelled(job.job_id))
        finally:
            if journal is not None and journal.can_modify:
                _retain(journal, "Repacker recovery stopped before finalization")
            self.coordinator.finish(job.job_id)

    def _plan(
        self,
        entries: tuple[CollectionEntry, ...],
        preferences: RepackerPreferences,
        results: dict[UUID, RepackEntryResult],
        job_id: UUID,
    ) -> list[_Work]:
        candidates = []
        observer = self._observer()
        for entry in entries:
            if self._cancelled(job_id):
                break
            for category, options in (
                ("photo", preferences.photo),
                ("video", preferences.video),
                ("audio", preferences.audio),
            ):
                if options.enabled and (
                    type(options.workers) is not int
                    or not 1 <= options.workers <= 8
                    or options.output_format not in REPACKER_OUTPUT_EXTENSIONS[category]
                ):
                    raise ValueError(f"Invalid {category} Repacker preferences")
                extension = repack_target_extension(entry.source_extension, category, options)
                if extension is not None:
                    break
            else:
                results[entry.entry_id] = replace(
                    results[entry.entry_id], outcome=RepackOutcome.SKIPPED
                )
                continue
            filename = entry.original_stem + extension
            destination = ntpath.join(ntpath.dirname(entry.source_path), filename)
            results[entry.entry_id] = replace(
                results[entry.entry_id], destination_path=destination
            )
            try:
                validated = sanitize_and_validate_filename(
                    filename,
                    generated_stem=entry.original_stem,
                    context=FileEvaluationContext(entry.original_stem, entry.source_path),
                )
                if (
                    validated != filename
                    or ntpath.basename(entry.source_path) != entry.original_filename
                ):
                    raise ValueError("The original name cannot be used literally")
            except ValueError as error:
                results[entry.entry_id] = replace(
                    results[entry.entry_id],
                    outcome=RepackOutcome.CONFLICT,
                    detail=str(error),
                )
                continue
            vacant = observer(destination)
            candidates.append((entry, category, options, extension, destination, vacant))

        counts = Counter(_observed_path_key(path, obs) for _, _, _, _, path, obs in candidates)
        work = []
        for entry, category, options, extension, destination, vacant in candidates:
            if self._cancelled(job_id):
                break
            if (
                counts[_observed_path_key(destination, vacant)] != 1
                or vacant.occupancy is not PathOccupancy.VACANT
                or vacant.read_only_volume
            ):
                results[entry.entry_id] = replace(
                    results[entry.entry_id],
                    outcome=RepackOutcome.CONFLICT,
                    detail=f"Destination is conflicting or unavailable: {destination}",
                )
                continue
            try:
                source = _observe(observer, entry).observation
                if not _parents_match(source, vacant) or not vacant.preserves_case:
                    raise OSError(
                        "Source and destination are not in the same verified directory"
                    )
            except OSError as error:
                results[entry.entry_id] = replace(
                    results[entry.entry_id],
                    outcome=RepackOutcome.STALE,
                    detail=str(error),
                )
                continue
            row = TransactionEntry(
                entry.entry_id,
                entry.source_path,
                destination,
                source,
                vacant,
                _new_staging_path(entry.source_path),
                ntpath.join(
                    ntpath.dirname(destination), f".tidyfiles-{uuid4().hex}{extension}"
                ),
            )
            if any(not self._vacant(observer(path), source) for path in _paths(row)):
                results[entry.entry_id] = _result(
                    row,
                    RepackOutcome.CONFLICT,
                    detail="Protected staging paths are unavailable",
                )
                continue
            work.append(_Work(row, category, options, extension))
        return work

    def _check_scope(
        self, rows: tuple[TransactionEntry, ...], ignore: UUID | None = None
    ) -> None:
        paths = []
        observations = []
        for row in rows:
            staged, temporary = _paths(row)
            names = (row.source_path, row.destination_path, staged, temporary)
            if (
                len({ntpath.normcase(path) for path in names}) != 4
                or len({ntpath.dirname(path) for path in names}) != 1
                or not all(
                    ntpath.basename(path).startswith(".tidyfiles-")
                    for path in (staged, temporary)
                )
                or row.destination_observation is None
                or not _parents_match(row.source_observation, row.destination_observation)
                or row.temporary_observation is not None
                and not _parents_match(
                    row.temporary_observation,
                    row.source_observation,
                )
            ):
                raise ValueError("Repacker requires distinct same-directory transaction paths")
            paths.extend(names)
            observations.extend(
                item
                for item in (
                    row.source_observation,
                    row.destination_observation,
                    row.temporary_observation,
                )
                if item is not None
            )
        RecoveryGuard(self.journals).check(
            tuple(paths),
            tuple(observations),
            ignore_transaction_id=ignore,
        )

    def _prepare(self, work: _Work) -> _Prepared:
        row = work.row
        temporary = _paths(row)[1]
        source = Path(row.source_path)
        target = Path(temporary)
        output = None
        phase = RepackOutcome.STALE
        try:
            with ExitStack() as stack:
                observer = self._observer()
                _, handle = _open_read_path(
                    observer, stack, row.source_path, row.source_observation, 1
                )
                phase = RepackOutcome.CONVERSION_FAILED
                converter = {
                    "photo": convert_photo,
                    "video": convert_video,
                    "audio": convert_audio,
                }[work.category]
                converted = converter(
                    source, work.options, target.parent, temporary_name=target.name
                )
                if (
                    converted.temporary_path == target
                    and converted.temporary_identity is not None
                ):
                    candidate = observer(temporary)
                    metadata = candidate.object_metadata
                    if (
                        metadata is not None
                        and metadata.identity == converted.temporary_identity
                    ):
                        output = candidate
                if converted.status is not ConversionStatus.CONVERTED:
                    return _Prepared(output, phase, converted.detail, converted.cleanup_error)
                phase = RepackOutcome.VERIFICATION_FAILED
                if output is None:
                    return _Prepared(
                        outcome=phase, detail="The converter output identity is unavailable"
                    )
                probe = check_media_tools().ffprobe if work.category != "photo" else None
                status, detail = IntegrityVerifier(
                    self.journals.managed_paths
                ).check_converted_output(
                    temporary,
                    work.extension,
                    work.options.output_format,
                    output,
                    probe,
                )
                if status is not VerificationStatus.VERIFIED:
                    return _Prepared(output, phase, f"{status.value}: {detail}")
                phase = RepackOutcome.STALE
                _check_open_source(observer, handle, row.source_observation)
                return _Prepared(output)
        except Exception as error:
            return _Prepared(output, phase, str(error))

    def _run(
        self,
        journal: JournalSession,
        work: list[_Work],
        results: dict[UUID, RepackEntryResult],
        job_id: UUID,
        progress: Callable[[RepackProgress], None] | None,
    ) -> None:
        completed = 0
        for category in ("photo", "video", "audio"):
            items = [item for item in work if item.category == category]
            if not items or not journal.can_modify:
                continue
            limit = items[0].options.workers
            index = 0
            with ThreadPoolExecutor(max_workers=limit) as workers:
                for group in batched(items, limit):
                    if not journal.can_modify:
                        break
                    for item, prepared in zip(
                        group, workers.map(self._prepare, group), strict=True
                    ):
                        row = item.row
                        results[row.entry_id] = self._apply(journal, row, prepared)
                        completed += 1
                        index += 1
                        if progress is not None:
                            self._report(
                                progress,
                                RepackProgress(
                                    job_id,
                                    row.entry_id,
                                    category,
                                    index,
                                    len(items),
                                    completed,
                                    len(work),
                                ),
                            )

    @staticmethod
    def _report(callback: Callable[[RepackProgress], None], update: RepackProgress) -> None:
        try:
            callback(update)
        except Exception:
            _LOGGER.exception("Repacker progress callback failed")

    def _apply(
        self, journal: JournalSession, row: TransactionEntry, prepared: _Prepared
    ) -> RepackEntryResult:
        try:
            journal.require_modification()
            if prepared.output is not None:
                row = replace(
                    row,
                    temporary_observation=prepared.output,
                    stage=(
                        "output_verified" if prepared.outcome is None else "output_rejected"
                    ),
                )
                journal.checkpoint(row)
            if prepared.outcome is not None:
                cleanup_error = self._discard_output(row) or prepared.cleanup_error
                return _result(
                    row,
                    prepared.outcome,
                    detail=prepared.detail,
                    retained=self._retained(row) if cleanup_error else (),
                    cleanup_error=cleanup_error,
                )
            return self._install(journal, row)
        except Exception as error:
            latest = next(
                item for item in journal.record.entries if item.entry_id == row.entry_id
            )
            return self._settle(journal, latest, detail=str(error))

    def _install(self, journal: JournalSession, row: TransactionEntry) -> RepackEntryResult:
        staged, temporary = _paths(row)
        source, destination = row.source_path, row.destination_path
        observer = self._observer()
        if not _expected_file(observer(source), row.source_observation):
            return self._failed_before_protection(row, RepackOutcome.STALE, "Source changed")
        if observer(destination) != row.destination_observation:
            return self._failed_before_protection(
                row, RepackOutcome.CONFLICT, "Destination changed"
            )
        assert (
            row.temporary_observation is not None and row.destination_observation is not None
        )
        if observer(temporary) != row.temporary_observation:
            return self._failed_before_protection(
                row, RepackOutcome.VERIFICATION_FAILED, "Verified output changed"
            )
        row = replace(row, stage="before_protection")
        self._move(
            journal, row, source, row.source_observation, staged, row.source_observation
        )
        row = replace(row, stage="before_installation")
        installed = self._move(
            journal,
            row,
            temporary,
            row.temporary_observation,
            destination,
            row.destination_observation,
        )
        self._retire_original(journal, row, installed)
        return _result(row, RepackOutcome.INSTALLED)

    def _failed_before_protection(
        self,
        row: TransactionEntry,
        outcome: RepackOutcome,
        detail: str,
    ) -> RepackEntryResult:
        cleanup = self._discard_output(row)
        return _result(
            row,
            outcome,
            detail=detail,
            cleanup_error=cleanup,
            retained=self._retained(row) if cleanup else (),
        )

    def _move(
        self,
        journal: JournalSession,
        row: TransactionEntry,
        source: str,
        expected: PathObservation,
        target: str,
        parent: PathObservation,
    ) -> PathObservation:
        observer = self._observer()
        current, vacant = observer(source), observer(target)
        if (
            not _expected_file(current, expected)
            or vacant.occupancy is not PathOccupancy.VACANT
            or not _parents_match(vacant, parent)
            or current.read_only_volume
            or vacant.read_only_volume
            or not vacant.preserves_case
        ):
            raise OSError(
                f"Cannot move {source} to {target}: the source or destination changed"
            )
        with bind_rename(observer, source, current, target, vacant) as bound:
            journal.checkpoint(row)
            fresh = self._observer()
            if fresh(source) != current or fresh(target) != vacant:
                raise OSError("Source or destination changed after the checkpoint")
            bound.move()
        actual = self._observer()(target)
        if not _expected_file(actual, _at_path(current, target, vacant), renamed=True):
            raise OSError(f"The completed move could not be confirmed: {target}")
        return actual

    def _state(self, row: TransactionEntry) -> tuple[PathObservation, ...]:
        observer = self._observer()
        return tuple(
            observer(path) for path in (row.source_path, row.destination_path, *_paths(row))
        )

    def _retire_original(
        self,
        journal: JournalSession,
        row: TransactionEntry,
        installed: PathObservation | None = None,
    ) -> None:
        staged_path, _ = _paths(row)
        source, destination, staged, temporary = self._state(row)
        baseline = row.source_observation
        if (
            not self._vacant(source, baseline)
            or not self._vacant(temporary, baseline)
            or not _expected_file(
                staged, _at_path(baseline, staged_path, baseline), renamed=True
            )
            or not self._installed(row, destination)
            or installed is not None
            and destination != installed
        ):
            raise OSError("Cannot establish verified installation and protected original")
        observer = self._observer()
        with ExitStack() as stack:
            _, handle = _open_read_path(observer, stack, row.destination_path, destination, 1)
            if installed is None:
                extension = ntpath.splitext(row.destination_path)[1]
                target = next(
                    name
                    for formats in REPACKER_OUTPUT_EXTENSIONS.values()
                    for name, suffix in formats.items()
                    if suffix == extension
                )
                probe = (
                    check_media_tools().ffprobe
                    if target in {"MP4", "MKV", "MP3", "WAV"}
                    else None
                )
                status, detail = IntegrityVerifier(
                    self.journals.managed_paths
                ).check_converted_output(
                    row.destination_path,
                    extension,
                    target,
                    destination,
                    probe,
                )
                if status is not VerificationStatus.VERIFIED:
                    raise OSError(f"Installed output could not be reverified: {detail}")
            row = replace(row, stage="before_retirement")
            journal.checkpoint(row)
            fresh = self._observer()
            if fresh(row.source_path) != source or fresh(staged_path) != staged:
                raise OSError(
                    "The original staging state changed after the retirement checkpoint"
                )
            _check_open_source(observer, handle, destination)
            remove_file(fresh, staged_path, staged)
        if self._proof(row, installed=True) is None:
            raise OSError("Cannot confirm the installed output and retirement")
        journal.checkpoint(replace(row, stage="retired", outcome=EntryOutcome.SUCCEEDED))

    @staticmethod
    def _vacant(current: PathObservation, parent: PathObservation) -> bool:
        return current.occupancy is PathOccupancy.VACANT and _parents_match(current, parent)

    @staticmethod
    def _installed(row: TransactionEntry, destination: PathObservation) -> bool:
        output, parent = row.temporary_observation, row.destination_observation
        return bool(
            output is not None
            and parent is not None
            and _expected_file(
                destination,
                _at_path(output, row.destination_path, parent),
                renamed=True,
            )
        )

    def _discard_output(self, row: TransactionEntry) -> str | None:
        temporary = _paths(row)[1]
        observer = self._observer()
        current = observer(temporary)
        if self._vacant(current, row.source_observation):
            return None
        if row.temporary_observation is None or not _expected_file(
            current, row.temporary_observation
        ):
            return "Temporary output ownership could not be confirmed"
        try:
            remove_file(observer, temporary, current)
        except OSError as error:
            return str(error)
        if not self._vacant(self._observer()(temporary), row.source_observation):
            return "Temporary output cleanup could not be confirmed"
        return None

    def _retained(self, row: TransactionEntry) -> tuple[str, ...]:
        observer = self._observer()
        return tuple(
            path
            for path in _paths(row)
            if not self._vacant(
                observer(path),
                row.source_observation,
            )
        )

    def _proof(self, row: TransactionEntry, *, installed: bool) -> EntryVerification | None:
        source, destination, staged, temporary = self._state(row)
        baseline = row.source_observation
        if not self._vacant(staged, baseline) or not self._vacant(temporary, baseline):
            return None
        if installed:
            if self._vacant(source, baseline) and self._installed(row, destination):
                return EntryVerification(
                    row.entry_id,
                    VerifiedOutcome.DESTINATION,
                    row.destination_path,
                    destination,
                    _paths(row),
                )
        elif _expected_file(source, baseline, renamed=True):
            return EntryVerification(
                row.entry_id, VerifiedOutcome.ORIGINAL, row.source_path, source, _paths(row)
            )
        return None

    def _settle(
        self,
        journal: JournalSession,
        row: TransactionEntry,
        *,
        allow_retirement: bool = False,
        detail: str = "",
    ) -> RepackEntryResult:
        try:
            source, destination, staged, temporary = self._state(row)
            baseline = row.source_observation
            staged_path, _ = _paths(row)
            stage_expected = _at_path(baseline, staged_path, baseline)
            if row.stage in _INSTALL_ATTEMPTED and self._installed(row, destination):
                if row.stage in {"before_retirement", "retired"} and self._proof(
                    row, installed=True
                ):
                    return _result(row, RepackOutcome.INSTALLED, detail=detail)
                if allow_retirement:
                    self._retire_original(journal, row)
                    return _result(row, RepackOutcome.INSTALLED, detail=detail)
                raise OSError(
                    "Verified output is installed and original retirement is pending"
                )
            rolled_back = False
            if (
                _expected_file(staged, stage_expected, renamed=True)
                and self._vacant(source, baseline)
                and row.stage in {*_INSTALL_ATTEMPTED, "before_protection", "before_rollback"}
            ):
                self._move(
                    journal,
                    replace(row, stage="before_rollback"),
                    staged_path,
                    staged,
                    row.source_path,
                    baseline,
                )
                rolled_back = True
            if _expected_file(self._observer()(row.source_path), baseline, renamed=True):
                journal.require_modification()
                cleanup = self._discard_output(row)
                if cleanup is not None:
                    return _result(
                        row,
                        RepackOutcome.RECOVERY_REQUIRED,
                        detail=detail,
                        retained=self._retained(row),
                        cleanup_error=cleanup,
                    )
                if self._proof(row, installed=False):
                    return _result(
                        row,
                        RepackOutcome.RECOVERED
                        if rolled_back or allow_retirement
                        else RepackOutcome.INSTALLATION_FAILED,
                        detail=detail,
                    )
            raise OSError("Original or temporary artifact state requires recovery inspection")
        except Exception as error:
            return _result(
                row,
                RepackOutcome.RECOVERY_REQUIRED,
                detail=f"{detail}. {error}" if detail else str(error),
                retained=self._retained(row),
            )

    def _complete(
        self, journal: JournalSession, results: dict[UUID, RepackEntryResult]
    ) -> RepackResult:
        evidence = []
        for row in journal.record.entries:
            result = results[row.entry_id]
            proof = self._proof(row, installed=result.outcome is RepackOutcome.INSTALLED)
            if proof is not None:
                evidence.append(proof)
        identifier = journal.record.transaction_id
        if journal.can_modify and len(evidence) == len(journal.record.entries):
            journal.finalize(tuple(evidence))
            return RepackResult(tuple(results.values()), identifier)
        return self._interrupted(
            journal, results, "Repacker transaction requires recovery inspection"
        )

    @staticmethod
    def _interrupted(
        journal: JournalSession | None,
        results: dict[UUID, RepackEntryResult],
        detail: str,
        cancelled: bool = False,
    ) -> RepackResult:
        if journal is None:
            return RepackResult(tuple(results.values()), cancelled=cancelled, detail=detail)
        return RepackResult(
            tuple(results.values()),
            journal.record.transaction_id,
            True,
            cancelled,
            _retain(journal, detail),
        )
