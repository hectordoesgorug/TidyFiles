"""Journaled Repacker execution and recovery for both processing workflows."""

from __future__ import annotations

import logging
import ntpath
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import batched
from pathlib import Path
from uuid import UUID, uuid4

from tidyfiles.analysis.duplicate_analysis import _observe, _open_read_path
from tidyfiles.analysis.verification import IntegrityVerifier, VerificationStatus
from tidyfiles.collection.collection import (
    CollectionEntry,
    CollectionSnapshot,
    FileSystemIdentitySnapshot,
    normalize_windows_path,
)
from tidyfiles.filename.filename_evaluator import FileEvaluationContext
from tidyfiles.filename.filename_validation import sanitize_and_validate_filename
from tidyfiles.filesystem.windows_cleanup import remove_file
from tidyfiles.filesystem.windows_rename import _check_open_source, bind_rename
from tidyfiles.media.media_conversion import convert_audio, convert_video
from tidyfiles.media.media_tools import check_media_tools
from tidyfiles.media.photo_conversion import convert_photo
from tidyfiles.media.repacker import (
    REPACKER_OUTPUT_EXTENSIONS,
    ConversionStatus,
    RepackerOptions,
    RepackerPreferences,
    repack_target_extension,
)
from tidyfiles.operations.destination_observation import (
    PathObservation,
    PathOccupancy,
    WindowsPathObserver,
)
from tidyfiles.operations.destination_planning import (
    DependencyKind,
    DestinationPlan,
    PathOperation,
    _observed_path_key,
)
from tidyfiles.operations.execution_preflight import PreflightResult
from tidyfiles.operations.modifying_jobs import ModifyingJobCoordinator
from tidyfiles.operations.rename_executor import (
    RenameScope,
    _expected_file,
    _new_staging_path,
    _parents_match,
    _retain,
    _validate_scope,
)
from tidyfiles.transactions.recovery import RecoveryGuard
from tidyfiles.transactions.transaction_journal import JournalSession, JournalStore
from tidyfiles.transactions.transaction_record import (
    EntryOutcome,
    EntryVerification,
    OperationType,
    TransactionEntry,
    TransactionRecord,
    TransactionState,
    VerifiedOutcome,
)

_LOGGER = logging.getLogger(__name__)
_INSTALL_ATTEMPTED = frozenset({"before_installation", "before_retirement", "retired"})
_DestinationIndex = dict[tuple[str, str], TransactionEntry]


class RepackOutcome(StrEnum):
    INSTALLED = "installed"
    RENAMED = "renamed"
    UNCHANGED = "unchanged"
    SKIPPED = "skipped"
    CONFLICT = "destination_conflict"
    STALE = "stale_source"
    CONVERSION_FAILED = "conversion_failed"
    VERIFICATION_FAILED = "verification_failed"
    INSTALLATION_FAILED = "installation_failed"
    RECOVERED = "recovered"
    RECOVERY_REQUIRED = "recovery_required"
    NOT_PROCESSED = "not_processed"


PROCESSED_OUTCOMES = frozenset({
    RepackOutcome.INSTALLED, RepackOutcome.RENAMED, RepackOutcome.UNCHANGED,
})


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
    observation: PathObservation | None = None


@dataclass(frozen=True, slots=True)
class RepackReview:
    collection_id: UUID
    revision: int
    preferences: RepackerPreferences
    entries: tuple[RepackEntryResult, ...]
    ready_ids: tuple[UUID, ...]
    collision_ids: frozenset[UUID]
    observations: tuple[tuple[UUID, PathObservation, PathObservation | None], ...]

    @property
    def blocked(self) -> tuple[RepackEntryResult, ...]:
        return tuple(row for row in self.entries
                     if row.outcome not in {RepackOutcome.SKIPPED, RepackOutcome.NOT_PROCESSED})

    @property
    def confirmable_ids(self) -> tuple[UUID, ...]:
        return (
            self.ready_ids
            if all(row.entry_id in self.collision_ids for row in self.blocked)
            else ()
        )


@dataclass(frozen=True, slots=True)
class RepackResult:
    entries: tuple[RepackEntryResult, ...]
    transaction_id: UUID | None = None
    recovery_required: bool = False
    cancelled: bool = False
    detail: str = ""
    review: RepackReview | None = None
    combined: bool = False


@dataclass(frozen=True, slots=True)
class RepackProgress:
    job_id: UUID
    entry_id: UUID
    category: str
    category_completed: int
    category_total: int
    completed: int
    total: int
    outcome: RepackOutcome | None = None
    installing: bool = False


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


def _artifacts(row: TransactionEntry) -> tuple[str, ...]:
    return tuple(path for path in (row.staging_path, row.temporary_path) if path is not None)


def _installed_outcome(row: TransactionEntry) -> RepackOutcome:
    if row.temporary_path is not None:
        return RepackOutcome.INSTALLED
    return RepackOutcome.RENAMED if row.staging_path else RepackOutcome.UNCHANGED


def _target(extension: str, preferences: RepackerPreferences) -> tuple[
    str, RepackerOptions, str
] | None:
    for category, options in (
        ("photo", preferences.photo), ("video", preferences.video), ("audio", preferences.audio),
    ):
        if options.enabled and (
            type(options.workers) is not int
            or not 1 <= options.workers <= 8
            or options.output_format not in REPACKER_OUTPUT_EXTENSIONS[category]
        ):
            raise ValueError(f"Invalid {category} Repacker preferences")
        if (target := repack_target_extension(extension, category, options)) is not None:
            return category, options, target
    return None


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
        row.destination_path if outcome in PROCESSED_OUTCOMES else None,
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
        reviewed: RepackReview | None = None,
        intended_ids: tuple[UUID, ...] = (),
        cancelled: Callable[[], bool] = lambda: False,
        preflight: PreflightResult | None = None,
        authorized: RenameScope | None = None,
        current_preflight: Callable[[], PreflightResult | None] | None = None,
    ) -> RepackResult:
        """Process the authorized snapshot with one modifying job for all categories."""
        results = self._initial_results(snapshot)
        if snapshot.finalized_entries != snapshot.entries:
            return RepackResult(
                tuple(results.values()), detail="A finalized collection is required"
            )
        try:
            job = self.coordinator.reserve(OperationType.REPACK)
        except RuntimeError as error:
            return RepackResult(tuple(results.values()), detail=str(error))
        journal = None

        def stop() -> bool:
            return cancelled() or self._cancelled(job.job_id)

        try:
            if release_readers is not None and not release_readers():
                raise OSError("Background readers did not release their handles")
            plan = None
            if preflight is None:
                fresh, work = self._review(snapshot, preferences, results, stop)
                if reviewed is not None:
                    if fresh != reviewed:
                        return RepackResult(tuple(results.values()), review=fresh)
                    if not intended_ids or intended_ids != reviewed.confirmable_ids:
                        raise ValueError(
                            "The authorized Repacker subset no longer matches the review"
                        )
                    intended = set(intended_ids)
                    work = [item for item in work if item.row.entry_id in intended]
                rows = tuple(item.row for item in work)
            else:
                plan = _validate_scope(preflight, authorized, allow_repacking=True)
                if (
                    (snapshot.collection_id, snapshot.revision)
                    != (plan.collection_id, plan.collection_revision)
                    or plan.evaluation_settings.repacker_preferences != preferences
                    or current_preflight is None
                    or current_preflight() is not preflight
                ):
                    raise ValueError("The authorized combined plan is no longer current")
                rows, work = self._combined_rows(plan, preferences, results)
            if stop():
                return RepackResult(tuple(results.values()), cancelled=True)
            if not rows:
                return RepackResult(tuple(results.values()))
            combined = plan is not None
            self._check_scope(rows, combined=combined)
            if stop():
                return RepackResult(tuple(results.values()), cancelled=True)
            record = replace(
                TransactionRecord.prepared(OperationType.REPACK, rows), combined=combined,
            )
            journal = self.journals.prepare(record)
            if stop() or (
                current_preflight is not None and current_preflight() is not preflight
            ):
                self.coordinator.cancel_preparation(job.job_id)
                # Resolve the empty prepared record through the normal recovery path.
                return self._interrupted(journal, results, "Repacker preparation canceled", True)
            self.coordinator.begin_modification(job.job_id, journal)
            if plan is None:
                self._run(journal, work, results, job.job_id, progress)
            else:
                self._run_combined(journal, plan, work, results, job.job_id, progress)
            return self._complete(journal, results)
        except Exception as error:
            return self._interrupted(journal, results, str(error), stop())
        finally:
            if journal is not None and journal.can_modify:
                _retain(journal, "Repacker stopped before finalization")
            self.coordinator.finish(job.job_id)

    @staticmethod
    def _initial_results(snapshot: CollectionSnapshot) -> dict[UUID, RepackEntryResult]:
        return {
            entry.entry_id: RepackEntryResult(
                entry.entry_id,
                entry.source_path,
                RepackOutcome.NOT_PROCESSED,
            )
            for entry in snapshot.entries
        }
    def review(
        self, snapshot: CollectionSnapshot, preferences: RepackerPreferences, *,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> RepackReview:
        if snapshot.finalized_entries != snapshot.entries:
            raise ValueError("A finalized collection is required")
        return self._review(snapshot, preferences, self._initial_results(snapshot), cancelled)[0]

    def _review(
        self, snapshot: CollectionSnapshot, preferences: RepackerPreferences,
        results: dict[UUID, RepackEntryResult], cancelled: Callable[[], bool],
    ) -> tuple[RepackReview, list[_Work]]:
        observed: dict[UUID, tuple[PathObservation, PathObservation | None]] = {}
        collisions: set[UUID] = set()
        listed = {entry.normalized_path_key for entry in snapshot.entries}
        listed.update(row.entry.normalized_path_key for row in snapshot.excluded_duplicates)
        listed.update(row.entry.normalized_path_key for row in snapshot.excluded_corruption)
        work = self._plan(
            snapshot.entries, preferences, results, cancelled, observed, collisions, listed
        )
        review = RepackReview(
            snapshot.collection_id,
            snapshot.revision,
            preferences,
            tuple(results.values()),
            tuple(item.row.entry_id for item in work),
            frozenset(collisions),
            tuple(
                (identifier, target, source)
                for identifier, (target, source) in observed.items()
            ),
        )
        return review, work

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
            self._check_scope(record.entries, transaction_id, combined=record.combined)
            destinations = self._combined_destinations(record)
            if release_readers is not None and not release_readers():
                raise OSError("Background readers did not release their handles")
            if record.state in {TransactionState.FINALIZED, TransactionState.FAILED_SAFE}:
                for row in record.entries:
                    proof = row.verification
                    assert proof is not None
                    current = self._proof(
                        row, installed=proof.outcome is VerifiedOutcome.DESTINATION,
                        destinations=destinations,
                    )
                    if current is None:
                        raise OSError(
                            "The completed transaction's recorded outcome has changed"
                        )
                    result = _result(
                        row,
                        _installed_outcome(row)
                        if proof.outcome is VerifiedOutcome.DESTINATION
                        else RepackOutcome.RECOVERED,
                    )
                    results[row.entry_id] = replace(result, observation=current.observation)
                journal.retire_completed_repack()
                return RepackResult(
                    tuple(results.values()), transaction_id, combined=record.combined,
                )
            self.coordinator.begin_modification(job.job_id, journal, recovery=True)
            for row in record.entries:
                results[row.entry_id] = self._settle(
                    journal, row, allow_retirement=True, destinations=destinations,
                )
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
        cancelled: Callable[[], bool],
        observed: dict[UUID, tuple[PathObservation, PathObservation | None]],
        collisions: set[UUID],
        listed: set[str],
    ) -> list[_Work]:
        candidates = []
        observer = self._observer()
        for entry in entries:
            if cancelled():
                break
            target = _target(entry.source_extension, preferences)
            if target is None:
                results[entry.entry_id] = replace(
                    results[entry.entry_id], outcome=RepackOutcome.SKIPPED
                )
                continue
            category, options, extension = target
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
            observed[entry.entry_id] = (vacant, None)
            candidates.append((entry, category, options, extension, destination, vacant))

        counts = Counter(_observed_path_key(path, obs) for _, _, _, _, path, obs in candidates)
        work = []
        for entry, category, options, extension, destination, vacant in candidates:
            if cancelled():
                break
            try:
                source = _observe(observer, entry).observation
            except OSError as error:
                results[entry.entry_id] = replace(
                    results[entry.entry_id], outcome=RepackOutcome.STALE, detail=str(error),
                )
                continue
            observed[entry.entry_id] = (vacant, source)
            reserved_name = normalize_windows_path(destination) in listed
            if (
                counts[_observed_path_key(destination, vacant)] != 1
                or vacant.occupancy is not PathOccupancy.VACANT
                or vacant.read_only_volume
                or reserved_name
            ):
                if not vacant.read_only_volume and (
                    vacant.occupancy is PathOccupancy.FILE
                    or vacant.occupancy is PathOccupancy.VACANT
                    and (reserved_name or counts[_observed_path_key(destination, vacant)] != 1)
                ):
                    collisions.add(entry.entry_id)
                results[entry.entry_id] = replace(
                    results[entry.entry_id],
                    outcome=RepackOutcome.CONFLICT,
                    detail=f"Destination is conflicting or unavailable: {destination}",
                )
                continue
            if not _parents_match(source, vacant) or not vacant.preserves_case:
                results[entry.entry_id] = replace(
                    results[entry.entry_id],
                    outcome=RepackOutcome.STALE,
                    detail="Source and destination are not in the same verified directory",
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

    def _combined_rows(
        self,
        plan: DestinationPlan,
        preferences: RepackerPreferences,
        results: dict[UUID, RepackEntryResult],
    ) -> tuple[tuple[TransactionEntry, ...], list[_Work]]:
        rows = []
        work = []
        for item in plan.entries:
            source, destination = item.source_path, item.destination_path
            if destination is None or item.source_observation is None:
                raise ValueError("Combined processing requires an observed destination plan")
            target = _target(ntpath.splitext(source)[1], preferences)
            stage = None if item.operation is PathOperation.NO_OP else _new_staging_path(source)
            temporary = None
            if target is not None:
                category, options, extension = target
                if stage is None or ntpath.splitext(destination)[1] != extension:
                    raise ValueError("The planned destination disagrees with the Repacker target")
                temporary = ntpath.join(
                    ntpath.dirname(source), f".tidyfiles-{uuid4().hex}{extension}"
                )
            row = TransactionEntry(
                item.entry_id, source, destination, item.source_observation,
                item.destination_observation, stage, temporary,
            )
            rows.append(row)
            if target is not None:
                work.append(_Work(row, *target))
            results[row.entry_id] = _result(row, RepackOutcome.NOT_PROCESSED)
        for identifier in plan.excluded_entry_ids:
            results[identifier] = replace(
                results[identifier], outcome=RepackOutcome.CONFLICT,
                detail="Excluded by the confirmed collision-only subset",
            )
        return tuple(rows), work

    def _check_scope(
        self, rows: tuple[TransactionEntry, ...], ignore: UUID | None = None,
        *, combined: bool = False,
    ) -> None:
        paths = []
        observations = []
        sources: set[tuple[str, str]] = set()
        destinations: set[tuple[str, str]] = set()
        artifacts: set[tuple[str, str]] = set()
        for row in rows:
            names = (row.source_path, row.destination_path, *_artifacts(row))
            source, target = row.source_observation, row.destination_observation
            if (
                target is None
                or not all(
                    ntpath.basename(path).startswith(".tidyfiles-")
                    and ntpath.dirname(path) == ntpath.dirname(row.source_path)
                    for path in _artifacts(row)
                )
                or row.temporary_observation is not None
                and not _parents_match(
                    row.temporary_observation, source,
                )
            ):
                raise ValueError("Invalid Repacker transaction paths")
            source_key = _observed_path_key(row.source_path, source)
            target_key = _observed_path_key(row.destination_path, target)
            if combined:
                if (
                    source.volume_key is None
                    or source.volume_key != target.volume_key
                    or source.volume_guid != target.volume_guid
                    or row.temporary_path is not None and row.staging_path is None
                    or row.staging_path is None and (source_key != target_key or source != target)
                    or source_key in sources
                    or target_key in destinations
                ):
                    raise ValueError("Invalid combined same-volume transaction scope")
                sources.add(source_key)
                destinations.add(target_key)
                for path in _artifacts(row):
                    key = _observed_path_key(path, source)
                    if key in artifacts:
                        raise ValueError("Combined staging paths must be distinct")
                    artifacts.add(key)
            elif (
                len(names) != 4
                or len({ntpath.normcase(path) for path in names}) != 4
                or len({ntpath.dirname(path) for path in names}) != 1
                or not _parents_match(source, target)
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
        if artifacts.intersection(sources | destinations):
            raise ValueError("Combined staging paths overlap a source or destination")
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
        for completed, (item, prepared, index, total) in enumerate(
            self._prepare_batches(journal, work), 1
        ):
            row = item.row
            result = self._apply(journal, row, prepared)
            results[row.entry_id] = result
            if progress is not None:
                self._report(progress, RepackProgress(
                    job_id, row.entry_id, item.category, index, total, completed,
                    len(work), result.outcome,
                ))

    def _prepare_batches(
        self, journal: JournalSession, work: list[_Work]
    ) -> Iterator[tuple[_Work, _Prepared, int, int]]:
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
                        index += 1
                        yield item, prepared, index, len(items)

    def _run_combined(
        self,
        journal: JournalSession,
        plan: DestinationPlan,
        work: list[_Work],
        results: dict[UUID, RepackEntryResult],
        job_id: UUID,
        progress: Callable[[RepackProgress], None] | None,
    ) -> None:
        rows = {row.entry_id: row for row in journal.record.entries}
        destinations = self._combined_destinations(journal.record)
        completed = 0
        total = len(work) + len(rows)

        def report(
            identifier: UUID, category: str, index: int, count: int,
            outcome: RepackOutcome | None = None, *, installing: bool = False,
        ) -> None:
            nonlocal completed
            completed += 1
            if progress is not None:
                self._report(progress, RepackProgress(
                    job_id, identifier, category, index, count, completed, total,
                    outcome, installing,
                ))

        for item, prepared, index, count in self._prepare_batches(journal, work):
            row = self._record_prepared(journal, item.row, prepared)
            rows[row.entry_id] = row
            failure = self._preparation_failure(row, prepared)
            if failure is not None:
                results[row.entry_id] = failure
            report(row.entry_id, item.category, index, count, prepared.outcome)

        moving = set()
        moved_objects: set[FileSystemIdentitySnapshot] = set()
        for group in plan.dependency_groups:
            moving.update(group.entry_ids)
            cyclic = group.kind in {DependencyKind.SWAP, DependencyKind.CYCLE}
            groups = (group.entry_ids,) if cyclic else ((key,) for key in group.entry_ids)
            blocked = False
            for members in groups:
                if not journal.can_modify:
                    return
                entries = tuple(rows[key] for key in members)
                if blocked or any(
                    results[key].outcome is not RepackOutcome.NOT_PROCESSED for key in members
                ):
                    for row in entries:
                        if results[row.entry_id].outcome is RepackOutcome.NOT_PROCESSED:
                            results[row.entry_id] = self._failed_before_protection(
                                row, RepackOutcome.NOT_PROCESSED,
                                "A required source or destination could not be released",
                            )
                else:
                    self._install_combined_group(
                        journal, entries, results, destinations, moved_objects,
                    )
                for key in members:
                    outcome = results[key].outcome
                    blocked |= outcome not in PROCESSED_OUTCOMES
                    report(key, "rename", completed + 1 - len(work), len(rows), outcome,
                           installing=True)
        for key in rows:
            if key in moving:
                continue
            row = rows[key]
            if self._proof(row, installed=True, destinations=destinations):
                results[key] = _result(row, RepackOutcome.UNCHANGED)
            else:
                results[key] = _result(row, RepackOutcome.STALE, detail="Source changed")
            report(key, "rename", completed + 1 - len(work), len(rows), results[key].outcome,
                   installing=True)

    def _install_combined_group(
        self,
        journal: JournalSession,
        rows: tuple[TransactionEntry, ...],
        results: dict[UUID, RepackEntryResult],
        destinations: _DestinationIndex,
        moved_objects: set[FileSystemIdentitySnapshot],
    ) -> None:
        observer = self._observer()
        group_sources = {
            _observed_path_key(row.source_path, row.source_observation) for row in rows
        }
        for row in rows:
            source = observer(row.source_path)
            destination = observer(row.destination_path)
            parent = row.destination_observation
            assert parent is not None
            key = _observed_path_key(row.destination_path, parent)
            if not self._combined_source_matches(source, row.source_observation, moved_objects):
                failure, detail = RepackOutcome.STALE, "Source changed"
            elif not (
                self._combined_source_matches(destination, parent, moved_objects)
                if key in group_sources else self._vacant(destination, parent)
            ):
                failure, detail = RepackOutcome.CONFLICT, "Destination changed"
            elif (
                row.temporary_path is not None
                and observer(row.temporary_path) != row.temporary_observation
            ):
                failure, detail = RepackOutcome.VERIFICATION_FAILED, "Verified output changed"
            else:
                continue
            for item in rows:
                results[item.entry_id] = self._failed_before_protection(
                    item, failure if item is row else RepackOutcome.NOT_PROCESSED,
                    detail if item is row else "A required source or destination changed",
                )
            return

        installed: dict[UUID, PathObservation] = {}
        try:
            for row in rows:
                assert row.staging_path is not None
                current = self._observer()(row.source_path)
                if not self._combined_source_matches(
                    current, row.source_observation, moved_objects,
                ):
                    raise OSError(f"Source changed: {row.source_path}")
                self._move(
                    journal, replace(row, stage="before_protection"),
                    row.source_path, current,
                    row.staging_path, row.source_observation,
                )
                assert current.object_metadata is not None
                moved_objects.add(current.object_metadata.identity)
            for row in rows:
                assert row.staging_path is not None and row.destination_observation is not None
                protected = self._observer()(row.staging_path)
                if not _expected_file(
                    protected, _at_path(row.source_observation, row.staging_path,
                                        row.source_observation), renamed=True,
                ):
                    raise OSError(f"Protected original changed: {row.staging_path}")
                source, expected = row.staging_path, protected
                if row.temporary_path is not None:
                    assert row.temporary_observation is not None
                    source, expected = row.temporary_path, row.temporary_observation
                installing = replace(row, stage="before_installation")
                installed[row.entry_id] = self._move(
                    journal, installing,
                    source, expected, row.destination_path, row.destination_observation,
                )
                destinations[_observed_path_key(row.destination_path, installed[row.entry_id])] = (
                    installing
                )
        except Exception as error:
            self._settle_group(journal, rows, results, destinations, str(error))
            return

        for row in rows:
            if row.temporary_path is not None:
                try:
                    self._retire_original(
                        journal, replace(row, stage="before_installation"),
                        installed[row.entry_id], destinations=destinations,
                    )
                except Exception as error:
                    results[row.entry_id] = self._settle(
                        journal, self._latest(journal, row), detail=str(error),
                        destinations=destinations,
                    )
                    continue
            results[row.entry_id] = _result(row, _installed_outcome(row))

    @staticmethod
    def _combined_source_matches(
        current: PathObservation, expected: PathObservation,
        moved_objects: set[FileSystemIdentitySnapshot],
    ) -> bool:
        info = expected.object_metadata
        return _expected_file(
            current, expected, renamed=info is not None and info.identity in moved_objects,
        )

    def _settle_group(
        self, journal: JournalSession, rows: tuple[TransactionEntry, ...],
        results: dict[UUID, RepackEntryResult], destinations: _DestinationIndex,
        detail: str,
    ) -> None:
        for row in reversed(rows):
            results[row.entry_id] = self._settle(
                journal, self._latest(journal, row), detail=detail, destinations=destinations,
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
            row = self._record_prepared(journal, row, prepared)
            if failure := self._preparation_failure(row, prepared):
                return failure
            return self._install(journal, row)
        except Exception as error:
            return self._settle(journal, self._latest(journal, row), detail=str(error))

    @staticmethod
    def _latest(journal: JournalSession, row: TransactionEntry) -> TransactionEntry:
        return next(item for item in journal.record.entries if item.entry_id == row.entry_id)

    @staticmethod
    def _record_prepared(
        journal: JournalSession, row: TransactionEntry, prepared: _Prepared
    ) -> TransactionEntry:
        journal.require_modification()
        if prepared.output is not None:
            row = replace(
                row, temporary_observation=prepared.output,
                stage="output_verified" if prepared.outcome is None else "output_rejected",
            )
            journal.checkpoint(row)
        return row

    def _preparation_failure(
        self, row: TransactionEntry, prepared: _Prepared
    ) -> RepackEntryResult | None:
        if prepared.outcome is None:
            return None
        cleanup = self._discard_output(row) or prepared.cleanup_error
        return _result(
            row, prepared.outcome, detail=prepared.detail, cleanup_error=cleanup,
            retained=self._retained(row) if cleanup else (),
        )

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
        *,
        destinations: _DestinationIndex | None = None,
    ) -> None:
        staged_path, _ = _paths(row)
        source, destination, staged, temporary = self._state(row)
        baseline = row.source_observation
        if (
            not self._source_released(row, source, destinations)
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
        if self._proof(row, installed=True, destinations=destinations) is None:
            raise OSError("Cannot confirm the installed output and retirement")
        journal.checkpoint(replace(row, stage="retired", outcome=EntryOutcome.SUCCEEDED))

    @staticmethod
    def _vacant(current: PathObservation, parent: PathObservation) -> bool:
        return current.occupancy is PathOccupancy.VACANT and _parents_match(current, parent)

    @staticmethod
    def _installed(row: TransactionEntry, destination: PathObservation) -> bool:
        if row.temporary_path is None:
            if row.staging_path is None:
                return _expected_file(destination, row.source_observation, renamed=True)
            parent = row.destination_observation
            return parent is not None and _expected_file(
                destination, _at_path(row.source_observation, row.destination_path, parent),
                renamed=True,
            )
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

    @staticmethod
    def _combined_destinations(record: TransactionRecord) -> _DestinationIndex:
        return {
            _observed_path_key(row.destination_path, row.destination_observation): row
            for row in record.entries
            if record.combined and row.destination_observation is not None
            and (
                row.stage in _INSTALL_ATTEMPTED
                or row.verification is not None
                and row.verification.outcome is VerifiedOutcome.DESTINATION
            )
        }

    def _source_released(
        self, row: TransactionEntry, source: PathObservation,
        destinations: _DestinationIndex | None,
    ) -> bool:
        if self._vacant(source, row.source_observation):
            return True
        if destinations is None:
            return False
        other = destinations.get(_observed_path_key(row.source_path, row.source_observation))
        return other is not None and self._installed(other, source)

    def _discard_output(self, row: TransactionEntry) -> str | None:
        temporary = row.temporary_path
        if temporary is None:
            return None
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
            for path in _artifacts(row)
            if not self._vacant(
                observer(path),
                row.source_observation,
            )
        )

    def _proof(
        self, row: TransactionEntry, *, installed: bool,
        destinations: _DestinationIndex | None = None,
    ) -> EntryVerification | None:
        observer = self._observer()
        source, destination = observer(row.source_path), observer(row.destination_path)
        baseline = row.source_observation
        artifacts = _artifacts(row)
        if any(not self._vacant(observer(path), baseline) for path in artifacts):
            return None
        if installed:
            if (
                (not artifacts or self._source_released(row, source, destinations))
                and self._installed(row, destination)
            ):
                return EntryVerification(
                    row.entry_id,
                    VerifiedOutcome.DESTINATION,
                    row.destination_path,
                    destination,
                    artifacts,
                )
        elif _expected_file(source, baseline, renamed=True):
            return EntryVerification(
                row.entry_id, VerifiedOutcome.ORIGINAL, row.source_path, source, artifacts
            )
        return None

    def _settle(
        self,
        journal: JournalSession,
        row: TransactionEntry,
        *,
        allow_retirement: bool = False,
        detail: str = "",
        destinations: _DestinationIndex | None = None,
    ) -> RepackEntryResult:
        try:
            observer = self._observer()
            source, destination = observer(row.source_path), observer(row.destination_path)
            baseline = row.source_observation
            staged_path = row.staging_path
            if (
                staged_path is None or row.stage in _INSTALL_ATTEMPTED
            ) and self._installed(row, destination):
                if (
                    row.temporary_path is None or row.stage in {"before_retirement", "retired"}
                ) and self._proof(
                    row, installed=True, destinations=destinations,
                ):
                    return _result(row, _installed_outcome(row), detail=detail)
                if allow_retirement and row.temporary_path is not None:
                    self._retire_original(journal, row, destinations=destinations)
                    return _result(row, RepackOutcome.INSTALLED, detail=detail)
                raise OSError("Final installation still requires recovery")
            rolled_back = False
            if (
                staged_path is not None
                and self._vacant(source, baseline)
                and row.stage in {*_INSTALL_ATTEMPTED, "before_protection", "before_rollback"}
                and _expected_file(
                    staged := observer(staged_path),
                    _at_path(baseline, staged_path, baseline), renamed=True,
                )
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
        destinations = self._combined_destinations(journal.record)
        for row in journal.record.entries:
            result = results[row.entry_id]
            proof = self._proof(
                row, installed=result.outcome in PROCESSED_OUTCOMES,
                destinations=destinations if journal.record.combined else None,
            )
            if proof is not None:
                evidence.append(proof)
                if proof.outcome is VerifiedOutcome.DESTINATION:
                    results[row.entry_id] = replace(result, observation=proof.observation)
            elif journal.record.combined:
                retained = self._retained(row)
                if (
                    row.stage in _INSTALL_ATTEMPTED
                    and self._installed(row, self._observer()(row.destination_path))
                ):
                    retained += (row.destination_path,)
                if retained or result.outcome in PROCESSED_OUTCOMES:
                    results[row.entry_id] = _result(
                        row, RepackOutcome.RECOVERY_REQUIRED, retained=retained,
                        detail=result.detail or "The final state could not be confirmed",
                        cleanup_error=result.cleanup_error,
                    )
        identifier = journal.record.transaction_id
        if journal.can_modify and len(evidence) == len(journal.record.entries):
            journal.finalize(tuple(evidence))
            return RepackResult(
                tuple(results.values()), identifier, combined=journal.record.combined,
            )
        return self._interrupted(
            journal, results, "Repacker transaction requires recovery inspection"
        )

    def _interrupted(
        self,
        journal: JournalSession | None,
        results: dict[UUID, RepackEntryResult],
        detail: str,
        cancelled: bool = False,
    ) -> RepackResult:
        if journal is None:
            return RepackResult(tuple(results.values()), cancelled=cancelled, detail=detail)
        if journal.record.combined:
            for row in journal.record.entries:
                result = results[row.entry_id]
                if result.outcome is RepackOutcome.NOT_PROCESSED:
                    retained = self._retained(row)
                    if retained:
                        results[row.entry_id] = _result(
                            row, RepackOutcome.RECOVERY_REQUIRED, retained=retained,
                            detail=result.detail or "The operation was interrupted",
                        )
        return RepackResult(
            tuple(results.values()),
            journal.record.transaction_id,
            True,
            cancelled,
            _retain(journal, detail),
            combined=journal.record.combined,
        )
