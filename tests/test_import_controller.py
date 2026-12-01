from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

import pytest

import tidyfiles.collection.discovery as discovery_module
from tidyfiles.analysis.duplicate_analysis import DuplicateAnalyzer
from tidyfiles.collection.collection import ImportMode, WorkingCollection
from tidyfiles.collection.discovery import (
    DiscoveryDisposition,
    DiscoveryReport,
    DiscoverySession,
    DiscoveryState,
)
from tidyfiles.collection.import_controller import ImportController
from tidyfiles.config import DuplicatePreferences


class _FakeRoot:
    def __init__(self) -> None:
        self._callbacks: dict[str, tuple[float, Callable[[], None]]] = {}
        self._next = 0

    def after(self, delay_ms: int, callback: Callable[[], None]) -> str:
        self._next += 1
        callback_id = str(self._next)
        self._callbacks[callback_id] = (time.monotonic() + delay_ms / 1000, callback)
        return callback_id

    def after_cancel(self, callback_id: str) -> None:
        self._callbacks.pop(callback_id, None)

    def step(self) -> None:
        now = time.monotonic()
        due = [
            (callback_id, callback)
            for callback_id, (deadline, callback) in self._callbacks.items()
            if deadline <= now
        ]
        if not due:
            time.sleep(0.001)
            return
        callback_id, callback = min(
            due,
            key=lambda item: self._callbacks[item[0]][0],
        )
        self._callbacks.pop(callback_id, None)
        callback()


class _Harness:
    def __init__(self, collection: WorkingCollection | None = None) -> None:
        self.root = _FakeRoot()
        self.collection = collection or WorkingCollection()
        self.rows = {
            entry.entry_id: entry for entry in self.collection.snapshot().entries
        }
        self.order = [entry.entry_id for entry in self.collection.snapshot().entries]
        self.selection: tuple[UUID, ...] = ()
        self.reports: list[DiscoveryReport] = []
        self.errors: list[str] = []
        self.item_batches: list[int] = []
        self.callback_threads: set[int] = set()
        self.controller = ImportController(
            self.root,
            self.collection,
            capture_view_state=self.capture,
            on_activity=lambda *_: self._record_thread(),
            on_items=self.add_items,
            on_order_chunk=self.apply_order,
            on_remove_chunk=self.remove_rows,
            on_rollback_complete=self.finish_rollback,
            on_rollback_rebuild=self.rebuild,
            on_finished=self.reports.append,
            on_error=self.errors.append,
            on_shutdown=lambda: None,
        )

    def _record_thread(self) -> None:
        self.callback_threads.add(threading.get_ident())

    def capture(self):
        return tuple(self.order), self.selection

    def add_items(self, items) -> None:
        self._record_thread()
        self.item_batches.append(len(items))
        for item in items:
            if item.disposition is DiscoveryDisposition.ACCEPTED and item.entry:
                self.rows[item.entry.entry_id] = item.entry
                self.order.append(item.entry.entry_id)

    def apply_order(self, order, start, end, _finalized) -> None:
        self._record_thread()
        for position in range(start, end):
            entry_id = order[position]
            if entry_id in self.order:
                self.order.remove(entry_id)
            self.order.insert(position, entry_id)

    def remove_rows(self, entry_ids) -> None:
        self._record_thread()
        removed = set(entry_ids)
        self.order = [entry_id for entry_id in self.order if entry_id not in removed]

    def finish_rollback(self, entry_ids, view_state) -> None:
        for entry_id in entry_ids:
            self.rows.pop(entry_id, None)
        self.order = list(view_state[0])
        self.selection = view_state[1]

    def rebuild(self, view_state) -> None:
        self.rows = {entry.entry_id: entry for entry in self.collection.snapshot().entries}
        self.order = list(self.rows)
        self.selection = tuple(entry_id for entry_id in view_state[1] if entry_id in self.rows)

    def pump_until(self, predicate, timeout: float = 5) -> None:
        deadline = time.monotonic() + timeout
        while not predicate() and time.monotonic() < deadline:
            self.root.step()
        assert predicate(), "controller did not reach the expected state"


def _file(path: Path, content: str = "data") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def test_disabled_duplicate_checker_skips_analysis(tmp_path, monkeypatch):
    harness = _Harness()
    analyzer = DuplicateAnalyzer()

    def unexpected(*args, **kwargs):
        pytest.fail("Disabled Duplicate Checker started analysis")

    monkeypatch.setattr(analyzer, "analyze", unexpected)
    harness.controller._duplicate_analyzer = analyzer
    harness.controller._duplicate_preferences = lambda: DuplicatePreferences(enabled=False)
    paths = (_file(tmp_path / "a.txt"), _file(tmp_path / "b.txt"))

    assert harness.controller.start_files(paths)
    harness.pump_until(lambda: not harness.controller.busy)

    snapshot = harness.collection.snapshot()
    assert len(snapshot.entries) == 2 and not snapshot.excluded_duplicates
    assert harness.controller.duplicate_result is None


def test_cancel_during_duplicate_analysis_preserves_previous_exclusions(tmp_path, monkeypatch):
    harness = _Harness()
    controller = harness.controller
    analyzer = DuplicateAnalyzer()
    controller._duplicate_analyzer = analyzer
    controller._duplicate_preferences = DuplicatePreferences
    a, b, earlier = (_file(tmp_path / name) for name in ("a.txt", "b.txt", "0.txt"))
    assert controller.start_files((a, b))
    harness.pump_until(lambda: not controller.busy)
    before = harness.collection.snapshot()
    completed = controller.duplicate_result
    assert completed is not None and len(before.excluded_duplicates) == 1
    harness.rebuild(harness.capture())

    entered = threading.Event()
    release = threading.Event()
    analyze = analyzer.analyze

    def blocked(snapshot, **kwargs):
        entered.set()
        assert release.wait(5)
        return analyze(snapshot, **kwargs)

    monkeypatch.setattr(analyzer, "analyze", blocked)
    assert controller.start_files((earlier,))
    try:
        harness.pump_until(entered.is_set)
        assert controller.cancel()
    finally:
        release.set()
    harness.pump_until(lambda: not controller.busy)

    after = harness.collection.snapshot()
    assert after.entries == before.entries
    assert after.excluded_duplicates == before.excluded_duplicates
    assert controller.duplicate_result is completed
    assert harness.reports[-1].state is DiscoveryState.CANCELLED
    assert tuple(harness.order) == tuple(entry.entry_id for entry in before.entries)
    assert earlier.read_text() == "data"


def test_excluded_paths_stay_registered_and_follow_current_keeper(tmp_path):
    harness = _Harness()
    controller = harness.controller
    controller._duplicate_analyzer = DuplicateAnalyzer()
    controller._duplicate_preferences = DuplicatePreferences
    first, excluded, new_keeper = (_file(tmp_path / name) for name in ("b.txt", "c.txt", "a.txt"))
    assert controller.start_files((first, excluded))
    harness.pump_until(lambda: not controller.busy)
    prior = harness.collection.snapshot()

    assert controller.start_files((excluded, new_keeper))
    harness.pump_until(lambda: not controller.busy)
    snapshot = harness.collection.snapshot()

    assert [entry.source_path for entry in snapshot.entries] == [str(new_keeper)]
    assert tuple(item.entry.source_path for item in snapshot.excluded_duplicates) == (
        str(excluded), str(first),
    )
    assert snapshot.excluded_duplicates[0].entry == prior.excluded_duplicates[0].entry
    assert all(item.keeper == snapshot.entries[0] for item in snapshot.excluded_duplicates)
    assert harness.reports[-1].counters.already_listed == 1


def test_cumulative_import_reuses_paths_and_preserves_entry_identity(tmp_path: Path) -> None:
    harness = _Harness()
    z_path = _file(tmp_path / "z.txt")
    a_path = _file(tmp_path / "a.txt")
    b_path = _file(tmp_path / "b.txt")
    main_thread = threading.get_ident()

    assert harness.controller.start_files((z_path, a_path))
    assert not harness.controller.start_files((b_path,))
    harness.pump_until(lambda: not harness.controller.busy)
    first_ids = {
        entry.source_path: entry.entry_id
        for entry in harness.collection.snapshot().entries
    }
    assert [harness.rows[item].original_filename for item in harness.order] == [
        "a.txt",
        "z.txt",
    ]
    assert harness.reports[-1].state.value == "complete"
    assert harness.reports[-1].queue_capacity == 128
    assert harness.reports[-1].worker_count == 1
    assert max(harness.item_batches) <= ImportController.MAX_CONSUMED_PER_TICK
    assert harness.callback_threads == {main_thread}
    assert harness.controller.performance["time_to_first_visible_seconds"] is not None

    assert harness.controller.start_files((z_path, b_path))
    harness.pump_until(lambda: not harness.controller.busy)
    entries = harness.collection.snapshot().entries
    assert len(entries) == 3
    z_entry = next(entry for entry in entries if entry.source_path == str(z_path))
    assert z_entry.entry_id == first_ids[str(z_path)]
    assert len(harness.rows) == 3
    assert len(set(harness.order)) == 3
    assert harness.reports[-1].counters.accepted == 1
    assert harness.reports[-1].counters.already_listed == 1


def test_folder_results_render_before_walk_finishes_and_cancel_rolls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collection = WorkingCollection()
    prior = _file(tmp_path / "prior.txt")
    harness = _Harness(collection)
    assert harness.controller.start_files((prior,))
    harness.pump_until(lambda: not harness.controller.busy)
    previous = collection.snapshot()
    harness.selection = (previous.entries[0].entry_id,)

    root = tmp_path / "nested"
    _file(root / "one.txt")
    _file(root / "sub" / "two.txt")
    entered_wait = threading.Event()
    release_walk = threading.Event()
    original_walk = DiscoverySession._walk_folder

    def blocked_walk(session, selected_root):
        for index, record in enumerate(original_walk(session, selected_root)):
            yield record
            if index == 0:
                entered_wait.set()
                release_walk.wait(5)

    monkeypatch.setattr(DiscoverySession, "_walk_folder", blocked_walk)
    try:
        assert harness.controller.start_folder(root)
        harness.pump_until(
            lambda: entered_wait.is_set() and len(harness.rows) > len(previous.entries)
        )
        assert harness.controller.busy
        session = harness.controller.session
        assert session is not None and not session.is_terminal
        assert len(harness.rows) == 2
        assert harness.controller.cancel()
        release_walk.set()
        harness.pump_until(lambda: not harness.controller.busy)
    finally:
        release_walk.set()

    after = collection.snapshot()
    assert harness.reports[-1].state.value == "cancelled"
    assert tuple(entry.entry_id for entry in after.entries) == tuple(
        entry.entry_id for entry in previous.entries
    )
    assert after.folder_roots == previous.folder_roots
    assert after.incomplete_imports == previous.incomplete_imports
    assert harness.order == [previous.entries[0].entry_id]
    assert harness.selection == (previous.entries[0].entry_id,)
    assert len(harness.rows) == 1

    next_file = _file(tmp_path / "after-cancel.txt")
    assert harness.controller.start_files((next_file,))
    harness.pump_until(lambda: not harness.controller.busy)
    assert harness.reports[-1].state.value == "complete"
    assert len(collection.snapshot().entries) == 2


def test_cancel_during_incremental_final_order_restores_previous_order_and_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    collection = WorkingCollection()
    initial = collection.begin_import(ImportMode.ADD_FILES)
    middle = collection.register_path(initial, r"C:\Prior\m.txt").entry
    collection.finalize_import(initial)
    harness = _Harness(collection)
    harness.selection = (middle.entry_id,)
    monkeypatch.setattr(harness.controller, "RENDER_CHUNK", 1)
    a_path = _file(tmp_path / "a.txt")
    z_path = _file(tmp_path / "z.txt")

    assert harness.controller.start_files((z_path, a_path))
    harness.pump_until(
        lambda: harness.controller._phase == "rendering"
        and harness.controller._render_offset == 1
    )
    assert [harness.rows[entry_id].original_filename for entry_id in harness.order] == [
        "a.txt",
        "m.txt",
        "z.txt",
    ]
    assert [entry.original_filename for entry in collection.snapshot().entries] == [
        "m.txt",
        "z.txt",
        "a.txt",
    ]

    assert harness.controller.cancel()
    harness.pump_until(lambda: not harness.controller.busy)
    assert harness.reports[-1].state.value == "cancelled"
    assert tuple(entry.entry_id for entry in collection.snapshot().entries) == (
        middle.entry_id,
    )
    assert harness.order == [middle.entry_id]
    assert harness.selection == (middle.entry_id,)
    assert set(harness.rows) == {middle.entry_id}


@pytest.mark.parametrize("shutdown", (False, True))
def test_cancel_while_preparing_import_order_drains_discovery(
    tmp_path: Path, shutdown: bool
) -> None:
    harness = _Harness()
    controller = harness.controller
    assert controller.start_files((_file(tmp_path / "prior.txt"),))
    harness.pump_until(lambda: not controller.busy)
    prior = harness.collection.snapshot().entries
    harness.selection = (prior[0].entry_id,)
    shutdown_calls = []
    controller.on_shutdown = lambda: shutdown_calls.append(True)

    assert controller.start_files((_file(tmp_path / "discarded.txt"),))
    harness.pump_until(lambda: controller._phase == "preparing")
    if shutdown:
        assert not controller.request_shutdown()
    else:
        assert controller.cancel()
    harness.pump_until(lambda: not controller.busy)

    assert harness.reports[-1].state.value == "cancelled"
    assert harness.reports[-1].diagnostics == ()
    assert harness.errors == []
    assert harness.collection.snapshot().entries == prior
    assert not harness.collection.capabilities.is_importing
    assert tuple(harness.order) == harness.selection == (prior[0].entry_id,)
    assert shutdown_calls == ([True] if shutdown else [])


def test_persistent_rollback_view_failure_rebuilds_collection_and_releases_controller(
    tmp_path: Path,
) -> None:
    harness = _Harness()
    controller = harness.controller
    first = _file(tmp_path / "a.txt")
    second = _file(tmp_path / "b.txt")
    discarded = _file(tmp_path / "discarded.txt")
    assert controller.start_files((first, second))
    harness.pump_until(lambda: not controller.busy)
    prior_order = tuple(harness.order)
    harness.selection = (prior_order[1],)
    attempted = []
    rebuilt = []
    shutdown = []

    def fail_removal(entry_ids):
        attempted.append(entry_ids)
        raise RuntimeError("persistent removal failure")

    def rebuild(view_state):
        rebuilt.append(view_state)
        assert not controller.busy
        harness.rebuild(view_state)

    controller.on_remove_chunk = fail_removal
    controller.on_rollback_rebuild = rebuild
    controller.on_shutdown = lambda: shutdown.append(True)
    assert controller.start_files((discarded,))
    harness.pump_until(lambda: controller._phase == "rendering")
    assert len(harness.rows) == 3
    assert not controller.request_shutdown()
    harness.pump_until(lambda: not controller.busy)

    assert len(attempted) == len(rebuilt) == 1
    assert "persistent removal failure" in harness.errors[-1]
    assert harness.reports[-1].state.value == "cancelled"
    assert tuple(entry.entry_id for entry in harness.collection.snapshot().entries) == prior_order
    assert tuple(harness.order) == prior_order
    assert harness.selection == (prior_order[1],)
    assert set(harness.rows) == set(prior_order)
    assert not harness.collection.capabilities.is_importing
    assert shutdown == [True]


def test_incomplete_warning_survives_later_success_and_failure_recovers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    harness = _Harness()
    denied = _file(tmp_path / "denied.txt")
    original_lstat = os.lstat

    def inaccessible(path, *args, **kwargs):
        if os.fspath(path) == str(denied):
            raise PermissionError("simulated denial")
        return original_lstat(path, *args, **kwargs)

    monkeypatch.setattr(discovery_module.os, "lstat", inaccessible)
    assert harness.controller.start_files((denied,))
    harness.pump_until(lambda: not harness.controller.busy)
    assert harness.reports[-1].state.value == "incomplete"
    assert len(harness.collection.snapshot().incomplete_imports) == 1

    monkeypatch.setattr(discovery_module.os, "lstat", original_lstat)
    recovered = _file(tmp_path / "recovered.txt")
    assert harness.controller.start_files((recovered,))
    harness.pump_until(lambda: not harness.controller.busy)
    assert harness.reports[-1].state.value == "complete"
    assert len(harness.collection.snapshot().incomplete_imports) == 1

    original_walk = DiscoverySession._walk_files

    def broken_walk(_session):
        raise RuntimeError("simulated worker failure")
        yield

    monkeypatch.setattr(DiscoverySession, "_walk_files", broken_walk)
    failed_path = _file(tmp_path / "failed.txt")
    assert harness.controller.start_files((failed_path,))
    harness.pump_until(lambda: not harness.controller.busy)
    assert harness.reports[-1].state.value == "failed"
    assert {entry.source_path for entry in harness.collection.snapshot().entries} == {
        str(recovered)
    }

    monkeypatch.setattr(DiscoverySession, "_walk_files", original_walk)
    final_path = _file(tmp_path / "final.txt")
    assert harness.controller.start_files((final_path,))
    harness.pump_until(lambda: not harness.controller.busy)
    assert harness.reports[-1].state.value == "complete"
    assert len(harness.collection.snapshot().incomplete_imports) == 1


def test_failed_worker_start_retires_import_and_restores_idle_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    harness = _Harness()
    path = _file(tmp_path / "worker-start.txt")
    original_start = DiscoverySession.start

    def fail_start(_session):
        raise RuntimeError("simulated thread startup failure")

    monkeypatch.setattr(DiscoverySession, "start", fail_start)
    assert harness.controller.start_files((path,))
    harness.pump_until(lambda: not harness.controller.busy)
    assert harness.reports[-1].state.value == "failed"
    assert harness.collection.snapshot().entries == ()
    assert not harness.collection.capabilities.is_importing

    monkeypatch.setattr(DiscoverySession, "start", original_start)
    assert harness.controller.start_files((path,))
    harness.pump_until(lambda: not harness.controller.busy)
    assert harness.reports[-1].state.value == "complete"
    assert len(harness.collection.snapshot().entries) == 1
