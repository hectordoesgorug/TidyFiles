from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest

import tidyfiles.transactions.transaction_journal as journal_module
import tidyfiles.transactions.transaction_record as record_module
from tidyfiles.collection.collection import (
    FileMetadataSnapshot,
    FileSystemIdentitySnapshot,
    ImportMode,
    WorkingCollection,
)
from tidyfiles.filename.filename_integration import evaluate_collection
from tidyfiles.operations.destination_observation import (
    PathObservation,
    PathOccupancy,
    WindowsObjectObservation,
    WindowsPathObserver,
)
from tidyfiles.operations.execution_preflight import (
    PreflightRequest,
    capture_review_plan,
    run_preflight,
)
from tidyfiles.operations.modifying_jobs import ModifyingJobCoordinator, ModifyingJobError
from tidyfiles.transactions.recovery import RecoveryConflict, RecoveryGuard
from tidyfiles.transactions.transaction_journal import (
    JournalError,
    JournalStore,
    RecoveryStatus,
)
from tidyfiles.transactions.transaction_record import (
    EntryOutcome,
    EntryVerification,
    OperationType,
    TransactionEntry,
    TransactionRecord,
    TransactionState,
    VerifiedOutcome,
    record_from_json,
    record_to_json,
)


@pytest.fixture
def locations(tmp_path):
    portable = tmp_path / "portable"
    local = tmp_path / "local"
    portable.mkdir()
    local.mkdir()
    return portable, local, JournalStore(app_dir=portable, local_app_data=local)


def _record(tmp_path):
    serial = (1 << 64) - 13
    identity = FileSystemIdentitySnapshot(serial, (1 << 128) - 17)
    parent = FileSystemIdentitySnapshot(serial, (1 << 127) + 19)
    source = PathObservation(
        PathOccupancy.FILE,
        actual_name="before.txt",
        actual_parent=r"\example",
        volume_key=r"\DEVICE\HARDDISKVOLUME2",
        volume_guid="test-volume-guid",
        parent_identity=parent,
        object_metadata=WindowsObjectObservation(identity, 10, 20, 30, 40, 32),
    )
    target = replace(source, occupancy=PathOccupancy.VACANT, actual_name=None, object_metadata=None)
    entry = TransactionEntry(
        uuid4(), str(tmp_path / "before.txt"), str(tmp_path / "after.txt"), source, target
    )
    return TransactionRecord.prepared(OperationType.RENAME, (entry,))


def _index(store):
    return json.loads(store.locator_path.read_text(encoding="utf-8"))["journals"]


def _found(store):
    discovered = store.discover()
    assert not discovered.storage_issues
    (transaction,) = discovered.transactions
    (location,) = transaction.locations
    return location


def test_explicit_recovery_record_clearing_removes_only_selected_journals(
    locations, tmp_path
):
    _, local, store = locations
    source = tmp_path / "before.txt"
    destination = tmp_path / "after.txt"
    source.write_bytes(b"source remains")
    destination.write_bytes(b"destination remains")
    staging = tmp_path / "staging.tmp"
    staging.write_bytes(b"staging remains")

    selected_record = _record(tmp_path)
    staged_entry = replace(
        selected_record.entries[0], stage="before_staging", staging_path=str(staging)
    )
    selected = store.prepare(selected_record)
    selected.start()
    selected.checkpoint(staged_entry)
    duplicate = local / "TidyFiles" / "journals" / selected.path.name
    duplicate.parent.mkdir(parents=True)
    duplicate.write_bytes(selected.path.read_bytes())

    unrelated_directory = tmp_path / "unrelated"
    unrelated_directory.mkdir()
    unrelated = store.prepare(_record(unrelated_directory))
    unrelated.start()

    with pytest.raises(RecoveryConflict):
        RecoveryGuard(store).check((str(source),))

    result = store.clear_recovery_records(
        (selected.record.transaction_id,), manually_authorized=True
    )

    assert result.cleared_ids == (selected.record.transaction_id,)
    assert result.failures == ()
    assert not selected.path.exists()
    assert not duplicate.exists()
    assert unrelated.path.exists()
    assert _index(store) == {str(unrelated.record.transaction_id): str(unrelated.path)}
    assert source.read_bytes() == b"source remains"
    assert destination.read_bytes() == b"destination remains"
    assert staging.read_bytes() == b"staging remains"
    RecoveryGuard(store).check((str(source),))


def test_recovery_record_clearing_removes_stale_locator_for_missing_journal(
    locations, tmp_path
):
    _, _, store = locations
    source = tmp_path / "before.txt"
    source.write_bytes(b"manually removed before record dismissal")
    session = store.prepare(_record(tmp_path))
    session.start()
    identifier = session.record.transaction_id
    session.path.unlink()
    source.unlink()

    result = store.clear_recovery_records((identifier,), manually_authorized=True)

    assert result.cleared_ids == (identifier,)
    assert result.failures == ()
    assert _index(store) == {}
    assert store.discover().transactions == ()
    assert not source.exists()


def test_recovery_record_clearing_requires_explicit_authorization(locations, tmp_path):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    session.start()
    identifier = session.record.transaction_id

    result = store.clear_recovery_records((identifier,))

    assert result.cleared_ids == ()
    assert result.failures == ("Explicit authorization is required.",)
    assert session.path.exists()
    assert _index(store) == {str(identifier): str(session.path)}


def _evidence(entry, outcome=VerifiedOutcome.DESTINATION, artifacts=()):
    path = entry.destination_path if outcome is VerifiedOutcome.DESTINATION else entry.source_path
    actual = replace(entry.source_observation, actual_name=Path(path).name)
    return (EntryVerification(entry.entry_id, outcome, path, actual, tuple(artifacts)),)


def test_c01_c02_c03_c06_portable_round_trip_and_checkpoint(locations, tmp_path):
    portable, local, store = locations
    record = _record(tmp_path)
    session = store.prepare(record)
    assert session.path == portable / "journals" / f"{record.transaction_id}.json"
    assert not (local / "TidyFiles" / "journals").exists()
    assert _index(store) == {str(record.transaction_id): str(session.path)}
    assert not session.can_modify
    payload = json.loads(session.path.read_text(encoding="utf-8"))
    encoded = payload["entries"][0]["source_observation"]["object"]["identity"]
    assert encoded == {
        "file_id": f"{((1 << 128) - 17):032x}",
        "volume_serial": f"{((1 << 64) - 13):016x}",
    }
    assert _found(store).record == record

    session.start()
    assert session.can_modify
    row = replace(record.entries[0], stage="before_staging", staging_path=str(tmp_path / "stage"))
    updated = session.checkpoint(row)
    assert updated.state is TransactionState.IN_PROGRESS
    assert updated.entries == (row,)
    assert _found(store).record == updated
    mtime = session.path.stat().st_mtime_ns
    assert session.checkpoint(row) == updated
    assert session.path.stat().st_mtime_ns == mtime
    with pytest.raises(ValueError, match="recorded artifact"):
        session.checkpoint(replace(row, staging_path=None))


@pytest.mark.parametrize("changed_count", [1, 2])
def test_d2_01_02_03_06_11_checkpoint_reuses_only_unchanged_rows(
    locations, tmp_path, monkeypatch, changed_count
):
    portable, local, store = locations
    record = _record(tmp_path)
    entries = record.entries + tuple(
        replace(
            record.entries[0],
            entry_id=uuid4(),
            source_path=str(tmp_path / f"before-{index}.txt"),
            destination_path=str(tmp_path / f"after-{index}.txt"),
        )
        for index in (1, 2)
    )
    session = store.prepare(replace(record, entries=entries))
    session.start()
    encoded, decoded = [], []
    encode = record_module._entry_to_json
    decode = record_module._entry_from_json

    def trace_encode(entry):
        encoded.append(entry.entry_id)
        return encode(entry)

    def trace_decode(data):
        decoded.append(data["entry_id"])
        return decode(data)

    monkeypatch.setattr(record_module, "_entry_to_json", trace_encode)
    monkeypatch.setattr(record_module, "_entry_from_json", trace_decode)
    changed = tuple(replace(entry, stage="before_rename") for entry in entries[:changed_count])
    tail = replace(entries[-1], stage="before_install")

    # Supply changes out of order and then update a row untouched by the first checkpoint.
    session.checkpoint(*reversed(changed))
    updated = session.checkpoint(tail)
    ids = [entry.entry_id for entry in (*changed, tail)]
    assert encoded == ids
    assert decoded == [str(identifier) for identifier in ids]
    assert updated.entries == (*changed, *entries[changed_count:-1], tail)
    expected = record_to_json(updated)
    assert expected["schema_version"] == 1
    assert session.path.read_bytes() == journal_module._encode(expected)
    assert record_from_json(expected) == updated
    assert _found(JournalStore(app_dir=portable, local_app_data=local)).record == updated


@pytest.mark.parametrize(
    ("invalid", "reason"),
    [
        ("changed_path", "Expected an absolute path"),
        ("changed_metadata", "Expected an integer"),
        ("verification", "Finalization evidence does not match transaction state"),
        ("duplicate_id", "Duplicate transaction entry ID"),
        ("timestamp", "An update predates transaction creation"),
    ],
)
def test_d2_04_05_06_invalid_checkpoint_matches_full_codec(tmp_path, invalid, reason):
    prepared = _record(tmp_path)
    first = prepared.entries[0]
    second = replace(first, entry_id=uuid4())
    previous = replace(prepared, state=TransactionState.IN_PROGRESS, entries=(first, second))
    _, rows = journal_module._record_payload(previous)
    changed = second
    updated_at = previous.updated_at
    if invalid == "changed_path":
        changed = replace(second, staging_path="relative")
    elif invalid == "changed_metadata":
        original = second.source_observation
        assert original.object_metadata is not None
        changed = replace(
            second,
            source_observation=replace(
                original, object_metadata=replace(original.object_metadata, size_bytes=True)
            ),
        )
    elif invalid == "verification":
        changed = replace(second, verification=_evidence(second)[0])
    elif invalid == "duplicate_id":
        changed = replace(second, entry_id=first.entry_id)
    else:
        updated_at = previous.created_at - timedelta(seconds=1)
    candidate = replace(previous, updated_at=updated_at, entries=(first, changed))

    for cache in (None, (previous, rows)):
        with pytest.raises(ValueError, match=reason):
            journal_module._record_payload(candidate, previous=cache)


def test_d2_04_05_session_rejects_invalid_scope_and_changed_row(locations, tmp_path):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    session.start()
    prior = session.record
    row = prior.entries[0]
    payload = session.path.read_bytes()
    with pytest.raises(ValueError, match="outside the transaction"):
        session.checkpoint(replace(row, entry_id=uuid4()))
    with pytest.raises(ValueError, match="changes the scope"):
        session.checkpoint(replace(row, destination_path=str(tmp_path / "other.txt")))
    assert session.can_modify

    with pytest.raises(JournalError, match="Expected nonempty text"):
        session.checkpoint(replace(row, stage=""))
    assert session.record is prior
    assert session.path.read_bytes() == payload
    assert not session.can_modify


@pytest.mark.parametrize(
    "terminal", [TransactionState.FINALIZED, TransactionState.RECOVERY_REQUIRED]
)
def test_d2_07_12_state_transitions_use_full_codec(locations, tmp_path, monkeypatch, terminal):
    _, _, store = locations
    decoded_states = []

    def trace(data):
        decoded_states.append(data["state"])
        return record_from_json(data)

    monkeypatch.setattr(journal_module, "record_from_json", trace)
    session = store.prepare(_record(tmp_path))
    session.start()
    current = session.checkpoint(replace(session.record.entries[0], stage="before_rename"))

    if terminal is TransactionState.FINALIZED:
        with pytest.raises(ValueError, match="complete ordered transaction scope"):
            session.finalize(())
        finalized = session.finalize(_evidence(current.entries[0]))
        assert finalized.state is terminal
        assert not session.path.exists()
        assert _index(store) == {}
        assert not store.discover().transactions
    else:
        retained = session.checkpoint(recovery_required="Unresolved stage")
        assert retained.state is terminal
        assert not session.can_modify

    assert decoded_states == [TransactionState.PREPARED, TransactionState.IN_PROGRESS, terminal]


@pytest.mark.parametrize("failure", ["journal", "locator", "publish"])
def test_d2_08_09_10_failed_checkpoint_keeps_last_published_cache(
    locations, tmp_path, monkeypatch, failure
):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    session.start()
    prior = session.checkpoint(replace(session.record.entries[0], stage="before_rename"))
    cached = session._serialized_rows
    payload = session.path.read_bytes()
    expected = payload
    if failure == "journal":
        expected = payload + b"\n"
        session.path.write_bytes(expected)
        assert json.loads(expected) == json.loads(payload)
        message = "changed outside this session"
    elif failure == "locator":
        other = tmp_path / "other" / "journals" / session.path.name
        store._write_locator({prior.transaction_id: other}, overwrite=True)
        message = "no longer registered"
    else:

        def fail(_source, _target, *, overwrite):
            assert overwrite
            assert session._serialized_rows is cached
            raise OSError("injected publication failure")

        monkeypatch.setattr(journal_module, "_publish", fail)
        message = "injected publication failure"

    changed = replace(prior.entries[0], stage="installed", outcome=EntryOutcome.SUCCEEDED)
    with pytest.raises(JournalError, match=message):
        session.checkpoint(changed)
    assert session.record is prior
    assert session._serialized_rows is cached
    assert cached == tuple(record_to_json(prior)["entries"])
    assert session.path.read_bytes() == expected
    assert not session.can_modify
    with pytest.raises(JournalError, match="healthy in-progress journal"):
        session.checkpoint(changed)


@pytest.mark.parametrize("winerror", [5, 32])
def test_checkpoint_retries_transient_windows_publication_denial(
    locations, tmp_path, monkeypatch, winerror
):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    session.start()
    prior_record = session.record
    prior_payload = session.path.read_bytes()
    publish = journal_module._publish
    attempts = 0

    def transient_failure(source, target, *, overwrite):
        nonlocal attempts
        attempts += 1
        assert target == session.path
        assert session.path.read_bytes() == prior_payload
        if attempts == 1:
            error = PermissionError("injected transient publication denial")
            error.winerror = winerror
            raise error
        publish(source, target, overwrite=overwrite)

    monkeypatch.setattr(journal_module, "_publish", transient_failure)
    changed = replace(prior_record.entries[0], stage="before_rename")
    updated = session.checkpoint(changed)

    assert attempts == 2
    assert updated.entries == (changed,)
    assert session.can_modify
    assert _found(store).record == updated


def test_checkpoint_stops_after_bounded_windows_publication_denials(
    locations, tmp_path, monkeypatch
):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    session.start()
    prior_record = session.record
    prior_payload = session.path.read_bytes()
    attempts = 0

    def denied(_source, target, *, overwrite):
        nonlocal attempts
        attempts += 1
        assert target == session.path and overwrite
        assert session.path.read_bytes() == prior_payload
        error = PermissionError("injected access denied")
        error.winerror = 5
        raise error

    monkeypatch.setattr(journal_module, "_publish", denied)
    with pytest.raises(JournalError, match="injected access denied"):
        session.checkpoint(replace(prior_record.entries[0], stage="before_rename"))

    assert attempts == 3
    assert session.record == prior_record
    assert session.path.read_bytes() == prior_payload
    assert not session.can_modify


@pytest.mark.parametrize("boundary", ["initial", "locator"])
def test_c04_c08_failed_preparation_never_returns_a_modification_session(
    locations, tmp_path, monkeypatch, boundary
):
    portable, local, store = locations
    publish = journal_module._publish

    def fail(source, target, *, overwrite):
        if (boundary == "locator") == (target.name == "recovery_index.json"):
            raise PermissionError("injected publication failure")
        publish(source, target, overwrite=overwrite)

    monkeypatch.setattr(journal_module, "_publish", fail)
    record = _record(tmp_path)
    with pytest.raises(JournalError, match="Cannot prepare"):
        store.prepare(record)
    assert not store.locator_path.exists()
    portable_journal = portable / "journals" / f"{record.transaction_id}.json"
    assert portable_journal.exists() == (boundary == "locator")
    assert not list(local.rglob("*.tmp"))
    assert not list(portable.rglob("*.tmp"))
    if boundary == "locator":
        assert _found(store).record.state is TransactionState.PREPARED


@pytest.mark.parametrize("boundary", ["flush", "replace", "index_lost", "damaged"])
def test_c05_failed_update_latches_closed_and_retains_evidence(
    locations, tmp_path, monkeypatch, boundary
):
    _, local, store = locations
    session = store.prepare(_record(tmp_path))
    session.start()
    expected = session.path.read_bytes()

    def fail(*_args, **_kwargs):
        raise OSError("injected checkpoint failure")

    if boundary == "flush":
        monkeypatch.setattr(journal_module.os, "fsync", fail)
    elif boundary == "replace":
        monkeypatch.setattr(journal_module, "_publish", fail)
    elif boundary == "index_lost":
        store.locator_path.unlink()
    else:
        expected = b"damaged record"
        session.path.write_bytes(expected)
    row = replace(session.record.entries[0], stage="before_install")
    with pytest.raises(JournalError, match="Cannot persist"):
        session.checkpoint(row)
    assert session.path.read_bytes() == expected
    assert not session.can_modify
    with pytest.raises(JournalError):
        session.require_modification()
    assert not (local / "TidyFiles" / "journals").exists()
    assert not list(session.path.parent.glob("*.tmp"))


def test_c07_c10_fallback_journal_stays_pinned_when_portable_becomes_available(locations, tmp_path):
    portable, local, store = locations
    unavailable = portable / "journals"
    unavailable.write_bytes(b"test-owned obstruction")
    record = _record(tmp_path)
    session = store.prepare(record)
    assert session.path == local / "TidyFiles" / "journals" / f"{record.transaction_id}.json"
    unavailable.unlink()
    session.start()
    assert not unavailable.exists()
    assert _found(store).path == session.path
    assert _index(store) == {str(record.transaction_id): str(session.path)}


def test_c09_relocation_and_multiple_discovery_paths(locations, tmp_path):
    portable, local, store = locations
    session = store.prepare(_record(tmp_path))
    assert _found(store).path == session.path  # Directory plus locator produce one observation.
    session.start()
    moved_app = tmp_path / "new-app-location"
    moved_app.mkdir()
    relocated = JournalStore(app_dir=moved_app, local_app_data=local)
    assert _found(relocated).record == session.record
    assert not (moved_app / "journals").exists()
    moved_journals = (portable / "journals").rename(moved_app / "journals")
    (found,) = relocated.discover().transactions
    by_status = {item.status: item.path for item in found.locations}
    assert by_status == {
        RecoveryStatus.UNRESOLVED: moved_journals / session.path.name,
        RecoveryStatus.MISSING: session.path,
    }
    inspection = relocated.inspect_recovery()
    assert not inspection.has_incomplete_discovery()
    (recovered,) = inspection.transactions
    assert recovered.journal_status is RecoveryStatus.UNRESOLVED
    assert recovered.entries[0].source_path == session.record.entries[0].source_path
    assert {item.status for item in recovered.journal_locations} == {
        RecoveryStatus.UNRESOLVED,
        RecoveryStatus.MISSING,
    }
    assert _index(relocated) == {str(session.record.transaction_id): str(session.path)}


@pytest.mark.parametrize(
    ("condition", "status"),
    [
        ("missing", RecoveryStatus.MISSING),
        ("permissions", RecoveryStatus.INACCESSIBLE),
        ("malformed", RecoveryStatus.DAMAGED),
        ("version", RecoveryStatus.DAMAGED),
    ],
)
def test_c11_c12_unavailable_and_damaged_journals_are_preserved(
    locations, tmp_path, monkeypatch, condition, status
):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    before = store.locator_path.read_bytes()
    if condition == "missing":
        session.path.unlink()
    elif condition == "permissions":
        read = journal_module._read

        def inaccessible(path):
            if path == session.path:
                raise PermissionError("injected access failure")
            return read(path)

        monkeypatch.setattr(journal_module, "_read", inaccessible)
    elif condition == "malformed":
        session.path.write_bytes(b'{"bad":')
    else:
        payload = json.loads(session.path.read_text(encoding="utf-8"))
        payload["schema_version"] = 2
        session.path.write_text(json.dumps(payload), encoding="utf-8")
    content = session.path.read_bytes() if session.path.exists() else None
    found = _found(store)
    assert found.status is status and found.record is None
    inspection = store.inspect_recovery()
    assert inspection.has_incomplete_discovery()
    assert inspection.transactions[0].journal_status is status
    assert store.locator_path.read_bytes() == before
    assert (session.path.read_bytes() if session.path.exists() else None) == content


def test_c12_damaged_locator_is_visible_and_blocks_new_records(locations, tmp_path):
    portable, _, store = locations
    store.prepare(_record(tmp_path))
    corrupted = b'{"schema_version":1,"journals":{},"journals":{}}'
    store.locator_path.write_bytes(corrupted)
    report = store.discover()
    assert report.storage_issues[0].status is RecoveryStatus.DAMAGED
    assert len(report.transactions) == 1
    with pytest.raises(JournalError, match="Duplicate JSON field"):
        store.prepare(_record(tmp_path))
    assert store.locator_path.read_bytes() == corrupted
    assert len(list((portable / "journals").glob("*.json"))) == 1


def test_c08_failed_registration_preserves_other_locator_entries(locations, tmp_path, monkeypatch):
    _, _, store = locations
    prior = store.prepare(_record(tmp_path))
    before = store.locator_path.read_bytes()
    native = journal_module._publish

    def publish(source, target, *, overwrite):
        if target == store.locator_path:
            raise PermissionError("injected locator update failure")
        native(source, target, overwrite=overwrite)

    monkeypatch.setattr(journal_module, "_publish", publish)
    with pytest.raises(JournalError, match="Cannot prepare"):
        store.prepare(_record(tmp_path))
    assert store.locator_path.read_bytes() == before
    assert len(store.discover().transactions) == 2
    assert prior.path.exists()


@pytest.mark.skipif(os.name != "nt", reason="requires a Windows junction")
def test_journal_store_refuses_redirected_portable_directory(locations, tmp_path):
    import _winapi

    portable, _, store = locations
    target = tmp_path / "unrelated"
    target.mkdir()
    sentinel = target / "sentinel.txt"
    sentinel.write_bytes(b"preserve")
    _winapi.CreateJunction(str(target), str(portable / "journals"))
    session = store.prepare(_record(tmp_path))
    assert session.path.parent != portable / "journals"
    assert list(target.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"preserve"
    assert store.discover().storage_issues[0].status is RecoveryStatus.INACCESSIBLE


def test_c13_recovery_discovery_never_recovers_or_removes_any_file(locations, tmp_path):
    _, local, store = locations
    record = _record(tmp_path)
    row = record.entries[0]
    source = Path(row.source_path)
    source.write_bytes(b"test-owned original")
    stage = tmp_path / "stage.txt"
    stage.write_bytes(b"protected evidence")
    session = store.prepare(record)
    session.start()
    session.checkpoint(replace(row, staging_path=str(stage), stage="before_install"))
    expected = {
        path: path.read_bytes() for path in (source, stage, store.locator_path, session.path)
    }
    new_instance = JournalStore(app_dir=tmp_path / "absent-portable", local_app_data=local)
    location = _found(new_instance)
    assert location.status is RecoveryStatus.UNRESOLVED
    assert location.record is not None
    assert location.record.entries[0].stage == "before_install"
    assert location.record.entries[0].staging_path == str(stage)
    inspection = new_instance.inspect_recovery()
    assert not inspection.has_incomplete_discovery()
    (transaction,) = inspection.transactions
    row_inspection = transaction.entries[0]
    assert row_inspection.recorded_stage == "before_install"
    paths = {item.role: item for item in row_inspection.paths}
    assert {"source", "intended_destination", "staging"} <= paths.keys()
    assert paths["staging"].current.occupancy is PathOccupancy.FILE
    assert {path: path.read_bytes() for path in expected} == expected
    assert not (tmp_path / "absent-portable").exists()


@pytest.mark.parametrize("outcome", [VerifiedOutcome.DESTINATION, VerifiedOutcome.ORIGINAL])
def test_c14_verified_finalization_retires_only_owned_records(locations, tmp_path, outcome):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    coordinator = ModifyingJobCoordinator()
    job = coordinator.reserve(OperationType.RENAME)
    coordinator.begin_modification(job.job_id, session)
    second = store.prepare(_record(tmp_path))
    stage = tmp_path / "retained-temp.txt"
    stage.write_text("independently verified redundant artifact", encoding="utf-8")
    row = replace(session.record.entries[0], staging_path=str(stage), stage="applied")
    session.checkpoint(row)
    stage.unlink()
    result = session.finalize(_evidence(row, outcome, artifacts=(str(stage),)))
    expected = (
        TransactionState.FAILED_SAFE
        if outcome is VerifiedOutcome.ORIGINAL
        else TransactionState.FINALIZED
    )
    assert result.state is expected
    assert not session.path.exists()
    assert not session.can_modify
    coordinator.finish(job.job_id)
    assert not coordinator.busy
    assert not stage.exists()
    assert _index(store) == {str(second.record.transaction_id): str(second.path)}
    assert _found(store).record == second.record


def test_c15_uncertain_outcomes_retain_record_and_all_registered_paths(locations, tmp_path):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    session.start()
    row = replace(
        session.record.entries[0],
        stage="staged",
        staging_path=str(tmp_path / "original"),
        outcome=EntryOutcome.RECOVERY_REQUIRED,
    )
    interrupted = session.checkpoint(row)
    assert interrupted.state is TransactionState.RECOVERY_REQUIRED
    assert not session.can_modify
    before = session.path.read_bytes(), store.locator_path.read_bytes()
    with pytest.raises(ValueError, match="all recorded artifacts"):
        session.finalize(_evidence(row))
    with pytest.raises(ValueError, match="complete ordered"):
        session.finalize(())
    (proof,) = _evidence(row, artifacts=(row.staging_path,))
    other = replace(proof.observation, actual_name="another.txt")
    with pytest.raises(ValueError, match="intended location"):
        session.finalize((replace(proof, observation=other),))
    assert (session.path.read_bytes(), store.locator_path.read_bytes()) == before
    assert _found(store).record.state is TransactionState.RECOVERY_REQUIRED


@pytest.mark.parametrize("failure", ["locator", "journal", "replaced", "restore_changed"])
def test_c15_failed_finalization_retains_evidence(locations, tmp_path, monkeypatch, failure):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    session.start()
    original_publish, original_unlink = journal_module._publish, Path.unlink

    def publish(source, target, *, overwrite):
        if target == store.locator_path and failure == "locator":
            raise OSError("locator cleanup fault")
        original_publish(source, target, overwrite=overwrite)
        if target == store.locator_path and failure == "replaced" and not _index(store):
            session.path.write_bytes(b"external journal edit")

    def unlink(path, *args, **kwargs):
        if path == session.path and failure in {"journal", "restore_changed"}:
            if failure == "restore_changed":
                store.locator_path.write_bytes(b"damaged locator during cleanup")
            raise OSError("journal cleanup fault")
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(journal_module, "_publish", publish)
    monkeypatch.setattr(Path, "unlink", unlink)
    with pytest.raises(JournalError):
        session.finalize(_evidence(session.record.entries[0]))
    assert session.path.exists() and not session.can_modify
    if failure == "restore_changed":
        assert store.locator_path.read_bytes() == b"damaged locator during cleanup"
        report = store.discover()
        assert report.storage_issues[0].status is RecoveryStatus.DAMAGED
        assert report.transactions[0].locations[0].status is RecoveryStatus.CLEANUP_PENDING
        return
    assert _index(store) == {str(session.record.transaction_id): str(session.path)}
    if failure == "replaced":
        assert _found(store).status is RecoveryStatus.DAMAGED
        assert session.path.read_bytes() == b"external journal edit"
    else:
        assert _found(store).status is RecoveryStatus.CLEANUP_PENDING
        assert _found(store).record == session.record


def test_c16_c17_c18_exclusive_job_requires_persisted_modification_boundary(locations, tmp_path):
    _, _, store = locations
    coordinator = ModifyingJobCoordinator()
    session = store.prepare(_record(tmp_path))
    job = coordinator.reserve(OperationType.RENAME)
    assert coordinator.busy and coordinator.can_cancel and coordinator.normal_close_permitted
    with pytest.raises(ModifyingJobError, match="active"):
        coordinator.reserve(OperationType.TRASH)
    coordinator.begin_modification(job.job_id, session)
    current = coordinator.current
    assert current is not None and current.modifying and session.can_modify
    assert not coordinator.can_cancel and not coordinator.normal_close_permitted
    assert not coordinator.cancel_preparation(job.job_id)
    with pytest.raises(ModifyingJobError, match="verified outcome"):
        coordinator.finish(job.job_id)
    session.checkpoint(recovery_required="failed during modification")
    coordinator.finish(job.job_id)
    assert not coordinator.busy and coordinator.normal_close_permitted

    next_job = coordinator.reserve(OperationType.REPACK)
    assert coordinator.cancel_preparation(next_job.job_id)
    with pytest.raises(ModifyingJobError):
        coordinator.begin_modification(next_job.job_id, session)
    with pytest.raises(ModifyingJobError, match="does not own"):
        coordinator.finish(job.job_id)
    coordinator.finish(next_job.job_id)


def test_c17_start_boundary_failure_does_not_activate_modification(
    locations, tmp_path, monkeypatch
):
    _, _, store = locations
    session = store.prepare(_record(tmp_path))
    coordinator = ModifyingJobCoordinator()
    job = coordinator.reserve(OperationType.RENAME)

    def fail(*_args, **_kwargs):
        raise PermissionError("injected start failure")

    monkeypatch.setattr(journal_module, "_publish", fail)
    with pytest.raises(JournalError):
        coordinator.begin_modification(job.job_id, session)
    current = coordinator.current
    assert current is not None and not current.modifying and coordinator.normal_close_permitted
    assert not session.can_modify
    coordinator.finish(job.job_id)


def test_c16_two_threads_cannot_claim_the_same_job_slot():
    coordinator = ModifyingJobCoordinator()
    barrier = Barrier(2)

    def start(operation):
        barrier.wait(5)
        try:
            return coordinator.reserve(operation)
        except ModifyingJobError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = tuple(pool.map(start, (OperationType.RENAME, OperationType.TRASH)))
    (winner,) = (job for job in results if job is not None)
    coordinator.finish(winner.job_id)


@pytest.mark.skipif(os.name != "nt", reason="requires Windows file IDs")
def test_windows_preflight_intended_set_round_trips_into_journal(locations, tmp_path):
    _, _, store = locations
    source = tmp_path / "actual.txt"
    source.write_bytes(b"original")
    observation = WindowsPathObserver(capture_identity=True)(str(source))
    metadata = observation.object_metadata
    assert metadata is not None
    collection = WorkingCollection()
    batch = collection.begin_import(ImportMode.ADD_FILES)
    entry = collection.register_path(
        batch,
        source,
        filesystem_identity=metadata.identity,
        metadata=FileMetadataSnapshot(
            size_bytes=metadata.size_bytes,
            modified_time_ns=metadata.modified_time_ns,
            created_time_ns=metadata.created_time_ns,
            attributes=metadata.attributes,
        ),
    ).entry
    collection.finalize_import(batch)
    snapshot = collection.snapshot()
    evaluated = evaluate_collection(snapshot, "candidate")
    reviewed = capture_review_plan(snapshot, evaluated, current_request_id=evaluated.request_id)
    request = PreflightRequest(
        snapshot,
        reviewed,
        evaluated,
        evaluated.request_id,
        "candidate",
        evaluated.settings,
        reviewed.options,
        (entry.entry_id,),
    )
    record = TransactionRecord.from_rename_preflight(run_preflight(request))
    store.prepare(record)
    assert _found(store).record == record
    (row,) = record.entries
    assert row.entry_id == entry.entry_id and row.source_observation == observation
    assert row.destination_path == str(tmp_path / "candidate.txt")
    assert source.read_bytes() == b"original"
    assert not Path(row.destination_path).exists()
