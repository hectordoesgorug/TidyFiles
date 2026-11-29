from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from os import link
from pathlib import Path
from threading import Barrier, Lock

import pytest
from PIL import Image
from test_perceptual_analysis import _collection

import tidyfiles.repack_executor as execution
import tidyfiles.transaction_journal as journals
from tidyfiles.config import default_config, get_repacker_preferences
from tidyfiles.destination_observation import WindowsPathObserver
from tidyfiles.media_tools import MediaTool, MediaTools
from tidyfiles.modifying_jobs import ModifyingJobCoordinator
from tidyfiles.repack_executor import RepackExecutor, RepackOutcome
from tidyfiles.repacker import ConversionResult, ConversionStatus
from tidyfiles.transaction_journal import JournalStore, RecoveryStatus
from tidyfiles.transaction_record import OperationType
from tidyfiles.verification import IntegrityVerifier, VerificationStatus
from tidyfiles.windows_rename import BoundRename

_DEFAULT = get_repacker_preferences(default_config())
_PHOTO = replace(_DEFAULT, photo=replace(_DEFAULT.photo, enabled=True))


@pytest.fixture
def runtime(tmp_path):
    folder = tmp_path / "inputs"
    folder.mkdir()
    portable = tmp_path / "portable"
    local = tmp_path / "local"
    portable.mkdir()
    local.mkdir()
    store = JournalStore(app_dir=portable, local_app_data=local)
    executor = RepackExecutor(ModifyingJobCoordinator(), store)
    return folder, store, executor


def _image(folder, name, format="PNG"):
    path = folder / name
    with Image.new("RGB", (24, 12), "blue") as image:
        image.save(path, format)
    return path


def _output(path, *, contents=None, image_format=None):
    if image_format is not None:
        _image(path.parent, path.name, image_format)
    else:
        path.write_bytes(contents)
    metadata = WindowsPathObserver(capture_identity=True)(str(path)).object_metadata
    assert metadata is not None
    return ConversionResult(
        ConversionStatus.CONVERTED, path, temporary_identity=metadata.identity
    )


def test_photo_replacement_and_equivalent_format(runtime):
    folder, store, executor = runtime
    png = _image(folder, "convert.png")
    jpeg = _image(folder, "keep.jpeg", "JPEG")
    original_jpeg = jpeg.read_bytes()
    snapshot = _collection(png, jpeg).snapshot()
    progress = []

    result = executor.execute(snapshot, _PHOTO, progress=progress.append)

    assert not result.recovery_required and result.transaction_id is not None, result
    assert {Path(row.source_path).name: row.outcome for row in result.entries} == {
        "convert.png": RepackOutcome.INSTALLED,
        "keep.jpeg": RepackOutcome.SKIPPED,
    }
    (output,) = [
        Path(row.output_path) for row in result.entries if row.output_path is not None
    ]
    with Image.open(output) as image:
        image.load()
        assert image.format == "JPEG" and image.size == (24, 12)
    assert jpeg.read_bytes() == original_jpeg
    assert {path.name for path in folder.iterdir()} == {"convert.jpg", "keep.jpeg"}
    assert (
        len(progress) == 1 and progress[0].category == "photo" and progress[0].completed == 1
    )
    assert not store.discover().transactions and not executor.coordinator.busy


@pytest.mark.parametrize(
    "kind", ["missing", "empty", "wrong_format", "invalid", "interrupted"]
)
def test_mandatory_photo_verification_protects_original(runtime, monkeypatch, kind):
    folder, store, executor = runtime
    original = _image(folder, "source.png")
    before = original.read_bytes()
    config = default_config()
    assert (
        not config["global_settings"]["pre_verify"]
        and not config["global_settings"]["post_verify"]
    )

    def convert(source, options, directory, *, temporary_name):
        path = directory / temporary_name
        if kind == "missing":
            return ConversionResult(ConversionStatus.CONVERTED, path)
        if kind in {"wrong_format", "interrupted"}:
            return _output(path, image_format="PNG" if kind == "wrong_format" else "JPEG")
        return _output(path, contents=b"" if kind == "empty" else b"invalid image")

    def incomplete(*args, **kwargs):
        return VerificationStatus.INCOMPLETE, "verification timed out"

    monkeypatch.setattr(execution, "convert_photo", convert)
    if kind == "interrupted":
        monkeypatch.setattr(IntegrityVerifier, "check_converted_output", incomplete)
    result = executor.execute(_collection(original).snapshot(), _PHOTO)

    assert result.entries[0].outcome is RepackOutcome.VERIFICATION_FAILED, result
    assert not result.recovery_required and not store.discover().transactions
    assert original.read_bytes() == before and list(folder.iterdir()) == [original]


def test_case_folded_plan_collisions_and_independent_success(runtime):
    folder, store, executor = runtime
    first = _image(folder, "Photo.png")
    second = _image(folder, "PHOTO.bmp", "BMP")
    blocked = _image(folder, "blocked.png")
    occupied = folder / "BLOCKED.jpg"
    occupied.write_bytes(b"unrelated")
    independent = _image(folder, "independent.png")

    result = executor.execute(
        _collection(first, second, blocked, independent).snapshot(), _PHOTO
    )

    assert {Path(row.source_path).name: row.outcome for row in result.entries} == {
        "Photo.png": RepackOutcome.CONFLICT,
        "PHOTO.bmp": RepackOutcome.CONFLICT,
        "blocked.png": RepackOutcome.CONFLICT,
        "independent.png": RepackOutcome.INSTALLED,
    }
    assert all(path.exists() for path in (first, second, blocked))
    assert occupied.read_bytes() == b"unrelated" and not independent.exists()
    assert not result.recovery_required and not store.discover().transactions


@pytest.mark.parametrize("action", ["destination", "missing", "replace"])
def test_rechecks_reviewed_source_and_destination(runtime, monkeypatch, action):
    folder, store, executor = runtime
    original = _image(folder, "source.png")
    target = original.with_suffix(".jpg")
    prepare = executor._prepare

    def changed(work):
        if action == "missing":
            original.unlink()
        prepared = prepare(work)
        if action == "destination":
            target.write_bytes(b"unrelated")
        elif action == "replace":
            original.rename(folder / "original-kept.png")
            original.write_bytes(b"replacement")
        return prepared

    monkeypatch.setattr(executor, "_prepare", changed)
    result = executor.execute(_collection(original).snapshot(), _PHOTO)

    expected = RepackOutcome.CONFLICT if action == "destination" else RepackOutcome.STALE
    assert result.entries[0].outcome is expected, result
    if action == "destination":
        assert target.read_bytes() == b"unrelated" and original.exists()
        assert not result.recovery_required
    else:
        assert not target.exists() and result.recovery_required
        if action == "replace":
            assert original.read_bytes() == b"replacement"
    assert not list(folder.glob(".tidyfiles-*"))


@pytest.mark.parametrize(
    "point", ["before_protection", "before_installation", "before_retirement"]
)
def test_journal_checkpoint_failure_preserves_and_recovers(runtime, monkeypatch, point):
    folder, store, executor = runtime
    original = _image(folder, "original.png")
    before = original.read_bytes()
    target = original.with_suffix(".jpg")
    checkpoint = journals.JournalSession._persist

    def fail(session, updated):
        if updated.entries[0].stage == point:
            session._failed = True
            raise journals.JournalError("checkpoint fault")
        return checkpoint(session, updated)

    with monkeypatch.context() as patch:
        patch.setattr(journals.JournalSession, "_persist", fail)
        result = executor.execute(_collection(original).snapshot(), _PHOTO)

    identifier = result.transaction_id
    assert identifier is not None and result.recovery_required, result
    (transaction,) = store.inspect_recovery().transactions
    assert transaction.journal_status is RecoveryStatus.UNRESOLVED
    assert not executor.coordinator.busy
    recovered = executor.recover(identifier)

    assert not recovered.recovery_required, recovered
    if point == "before_retirement":
        assert recovered.entries[0].outcome is RepackOutcome.INSTALLED
        assert target.is_file() and not original.exists()
    else:
        assert recovered.entries[0].outcome is RepackOutcome.RECOVERED
        assert not target.exists() and original.read_bytes() == before
    assert not list(folder.glob(".tidyfiles-*"))
    assert not store.discover().transactions
    assert not executor.recover(identifier).recovery_required


@pytest.mark.parametrize("move_index", [1, 2])
def test_protection_or_installation_fault_restores_original(runtime, monkeypatch, move_index):
    folder, store, executor = runtime
    source = _image(folder, "source.png")
    before = source.read_bytes()
    move = BoundRename.move
    attempts = 0

    def fail_once(bound):
        nonlocal attempts
        attempts += 1
        if attempts == move_index:
            raise OSError("simulated native move failure")
        return move(bound)

    monkeypatch.setattr(BoundRename, "move", fail_once)
    result = executor.execute(_collection(source).snapshot(), _PHOTO)

    assert not result.recovery_required, result
    expected = (
        RepackOutcome.INSTALLATION_FAILED if move_index == 1 else RepackOutcome.RECOVERED
    )
    assert result.entries[0].outcome is expected
    assert source.read_bytes() == before and list(folder.iterdir()) == [source]
    assert not store.discover().transactions


def test_retirement_failure_keeps_protected_original_until_retry(runtime, monkeypatch):
    folder, store, executor = runtime
    source = _image(folder, "source.png")
    before = source.read_bytes()
    target = source.with_suffix(".jpg")

    def deny(*args):
        raise PermissionError("simulated deletion denial")

    with monkeypatch.context() as patch:
        patch.setattr(execution, "remove_file", deny)
        result = executor.execute(_collection(source).snapshot(), _PHOTO)

    assert result.recovery_required and result.transaction_id is not None, result
    assert result.entries[0].outcome is RepackOutcome.RECOVERY_REQUIRED
    (staged,) = result.entries[0].retained_paths
    assert Path(staged).read_bytes() == before and target.exists() and not source.exists()
    recovered = executor.recover(result.transaction_id)
    assert not recovered.recovery_required, recovered
    assert recovered.entries[0].output_path == str(target)
    assert not Path(staged).exists() and not store.discover().transactions


def test_job_lock_reader_barrier_and_preparation_cancellation(runtime):
    folder, store, executor = runtime
    source = _image(folder, "source.png")
    snapshot = _collection(source).snapshot()
    coordinator = executor.coordinator
    other = coordinator.reserve(OperationType.RENAME)
    result = executor.execute(snapshot, _PHOTO)
    assert "Another modifying job" in result.detail
    coordinator.finish(other.job_id)

    assert (
        "release" in executor.execute(snapshot, _PHOTO, release_readers=lambda: False).detail
    )

    def cancel():
        job = coordinator.current
        assert job is not None
        return coordinator.cancel_preparation(job.job_id)

    result = executor.execute(snapshot, _PHOTO, release_readers=cancel)
    assert result.cancelled and source.exists()
    assert not store.discover().transactions and not coordinator.busy


def test_worker_limit_and_result_order(runtime, monkeypatch):
    folder, _, executor = runtime
    files = [_image(folder, f"source-{index}.png") for index in range(4)]
    original_convert = execution.convert_photo
    lock = Lock()
    barrier = Barrier(2)
    active = maximum = 0

    def convert(*args, **kwargs):
        nonlocal active, maximum
        with lock:
            active += 1
            maximum = max(active, maximum)
        barrier.wait(timeout=5)
        try:
            return original_convert(*args, **kwargs)
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(execution, "convert_photo", convert)
    snapshot = _collection(*files).snapshot()
    preferences = replace(_PHOTO, photo=replace(_PHOTO.photo, workers=2))
    with ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(executor.execute, snapshot, preferences).result(timeout=30)

    assert maximum == 2
    assert [row.entry_id for row in result.entries] == [
        entry.entry_id for entry in snapshot.entries
    ]
    assert all(row.outcome is RepackOutcome.INSTALLED for row in result.entries), result


def test_media_output_without_verification_dependency_is_never_installed(runtime, monkeypatch):
    folder, store, executor = runtime
    source = folder / "source.flac"
    source.write_bytes(b"original audio")
    preferences = replace(_DEFAULT, audio=replace(_DEFAULT.audio, enabled=True))

    def convert(source, options, directory, *, temporary_name):
        return _output(directory / temporary_name, contents=b"unverified audio output")

    monkeypatch.setattr(execution, "convert_audio", convert)
    monkeypatch.setattr(
        execution,
        "check_media_tools",
        lambda: MediaTools(
            MediaTool("ffmpeg"),
            MediaTool("ffprobe", problem="Missing"),
        ),
    )
    result = executor.execute(_collection(source).snapshot(), preferences)

    assert result.entries[0].outcome is RepackOutcome.VERIFICATION_FAILED, result
    assert "FFprobe" in result.entries[0].detail
    assert list(folder.iterdir()) == [source] and source.read_bytes() == b"original audio"
    assert not result.recovery_required and not store.discover().transactions


def test_repack_retires_only_the_selected_hard_link(runtime):
    folder, _, executor = runtime
    source = _image(folder, "source.png")
    alias = folder / "untouched.png"
    link(source, alias)
    before = source.read_bytes()

    result = executor.execute(_collection(source).snapshot(), _PHOTO)

    assert result.entries[0].outcome is RepackOutcome.INSTALLED, result
    assert not source.exists() and alias.read_bytes() == before


def test_source_is_pinned_during_conversion(runtime, monkeypatch):
    folder, _, executor = runtime
    source = _image(folder, "source.png")
    original_convert = execution.convert_photo

    def convert(path, *args, **kwargs):
        with pytest.raises(PermissionError):
            path.write_bytes(b"unexpected writer")
        with pytest.raises(PermissionError):
            path.rename(path.with_name("moved.png"))
        return original_convert(path, *args, **kwargs)

    monkeypatch.setattr(execution, "convert_photo", convert)
    result = executor.execute(_collection(source).snapshot(), _PHOTO)

    assert result.entries[0].outcome is RepackOutcome.INSTALLED, result
    assert not source.with_name("moved.png").exists()


def test_changed_installed_output_cannot_authorize_retirement(runtime, monkeypatch):
    folder, store, executor = runtime
    source = _image(folder, "source.png")
    before = source.read_bytes()
    target = source.with_suffix(".jpg")
    retire = executor._retire_original

    def changed(journal, row, installed):
        target.unlink()
        target.write_bytes(b"unrelated replacement")
        retire(journal, row, installed)

    monkeypatch.setattr(executor, "_retire_original", changed)
    result = executor.execute(_collection(source).snapshot(), _PHOTO)

    assert result.entries[0].outcome is RepackOutcome.RECOVERED, result
    assert source.read_bytes() == before and target.read_bytes() == b"unrelated replacement"
    assert not result.recovery_required and not store.discover().transactions


def test_cleanup_failure_is_reported_and_retry_removes_only_known_artifact(
    runtime, monkeypatch
):
    folder, store, executor = runtime
    source = _image(folder, "source.png")
    before = source.read_bytes()

    def convert(source, options, directory, *, temporary_name):
        return _output(directory / temporary_name, contents=b"invalid output")

    def deny(*args):
        raise PermissionError("cleanup denied")

    monkeypatch.setattr(execution, "convert_photo", convert)
    with monkeypatch.context() as patch:
        patch.setattr(execution, "remove_file", deny)
        result = executor.execute(_collection(source).snapshot(), _PHOTO)
    assert result.recovery_required and result.transaction_id is not None
    assert result.entries[0].cleanup_error == "cleanup denied"
    (output,) = result.entries[0].retained_paths
    assert Path(output).read_bytes() == b"invalid output" and source.read_bytes() == before

    Path(output).unlink()
    Path(output).write_bytes(b"unrelated replacement")
    for _ in range(2):
        unresolved = executor.recover(result.transaction_id)
        assert (
            unresolved.recovery_required
            and Path(output).read_bytes() == b"unrelated replacement"
        )
    assert store.discover().transactions and source.read_bytes() == before


def test_failed_finalization_preserves_installed_output_for_recovery(runtime, monkeypatch):
    folder, store, executor = runtime
    source = _image(folder, "source.png")

    def fail(*args):
        raise journals.JournalError("simulated finalization fault")

    with monkeypatch.context() as patch:
        patch.setattr(journals.JournalSession, "finalize", fail)
        result = executor.execute(_collection(source).snapshot(), _PHOTO)

    assert result.recovery_required and result.transaction_id is not None, result
    assert result.entries[0].outcome is RepackOutcome.INSTALLED and not source.exists()
    target = source.with_suffix(".jpg")
    before = target.read_bytes()
    recovered = executor.recover(result.transaction_id)
    assert not recovered.recovery_required and not store.discover().transactions, recovered
    assert target.read_bytes() == before
