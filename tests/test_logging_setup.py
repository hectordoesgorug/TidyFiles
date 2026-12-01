import logging
import re
import subprocess
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest
from support import NO_CONSOLE

import tidyfiles.logging_setup as logging_setup
from tidyfiles.logging_setup import clear_application_logs, configure_logging, read_application_log
from tidyfiles.storage import resolve_storage_location


def _close_managed_handlers(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        if getattr(handler, "_tidyfiles_managed_handler", False):
            logger.removeHandler(handler)
            handler.close()


def test_logs_rotate_and_retain_configured_backups(tmp_path: Path) -> None:
    log_path = tmp_path / "tidyfiles.log"
    logger = configure_logging(log_path, logger_name="tidyfiles.test.rotation", max_bytes=160)
    try:
        for index in range(20):
            logger.info("operation=%s value=%s", "test", index)

        for handler in logger.handlers:
            handler.flush()
        log_files = list(tmp_path.glob("tidyfiles.log*"))

        assert log_path in log_files
        assert log_path.with_name("tidyfiles.log.1") in log_files
        assert len(log_files) <= 4
        assert all(file.stat().st_size <= 160 for file in log_files)
    finally:
        _close_managed_handlers(logger)


def test_repeated_initialization_does_not_duplicate_messages(tmp_path: Path) -> None:
    log_path = tmp_path / "tidyfiles.log"
    logger = configure_logging(log_path, logger_name="tidyfiles.test.once")
    try:
        same_logger = configure_logging(log_path, logger_name="tidyfiles.test.once")
        logger.info("one operation")
        for handler in logger.handlers:
            handler.flush()

        assert same_logger is logger
        rotating_handlers = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)]
        assert len(rotating_handlers) == 1
        assert rotating_handlers[0].maxBytes == 5 * 1024 * 1024
        assert rotating_handlers[0].backupCount == 3
        assert log_path.read_text(encoding="utf-8").count("one operation") == 1
        assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} INFO", log_path.read_text())
    finally:
        _close_managed_handlers(logger)


def test_unavailable_log_storage_does_not_raise_on_logging(tmp_path: Path) -> None:
    parent_file = tmp_path / "not-a-directory"
    parent_file.write_text("occupied", encoding="utf-8")
    logger = configure_logging(
        parent_file / "tidyfiles.log", logger_name="tidyfiles.test.unavailable"
    )
    try:
        logger.info("operation continues")
        assert len(logger.handlers) == 1
        assert isinstance(logger.handlers[0], logging.NullHandler)
    finally:
        _close_managed_handlers(logger)


@pytest.mark.parametrize("fallback", [False, True])
def test_read_logs_at_resolved_storage(tmp_path, fallback):
    portable = tmp_path / "app"
    storage = resolve_storage_location(
        app_dir=portable, local_app_data=tmp_path / "local",
        writable_probe=lambda path: not fallback or path != portable,
    )
    assert storage.used_fallback is fallback
    storage.directory.mkdir(parents=True)
    active = storage.log_path
    archive = active.with_suffix(".log.1")
    with pytest.raises(FileNotFoundError):
        read_application_log(active, active.name)
    active.write_text("", encoding="utf-8")
    archive.write_text("archived warning", encoding="utf-8")
    assert read_application_log(active, active.name) == ""
    assert read_application_log(active, archive.name) == "archived warning"
    archive.unlink()
    archive.mkdir()
    with pytest.raises(OSError, match="ordinary log file"):
        read_application_log(active, archive.name)
    with pytest.raises(ValueError, match="Unknown application log"):
        read_application_log(active, "config.json")


def test_clear_logs_waits_for_writers_and_logging_rotates_afterward(tmp_path, monkeypatch):
    active = tmp_path / "tidyfiles.log"
    logger = configure_logging(active, logger_name="tidyfiles.test.clear", max_bytes=160)
    protected = ("tidyfiles.log.4", "config.json", "recovery.json")
    for name in protected:
        (tmp_path / name).write_text(name, encoding="utf-8")
    for name in ("journals", "trash"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "tidyfiles.log").write_text(name, encoding="utf-8")
    archive_opened, write_started, write_finished = (
        threading.Event(), threading.Event(), threading.Event()
    )

    def write() -> None:
        if archive_opened.wait(5):
            write_started.set()
            logger.info("queued writer")
            write_finished.set()

    worker = threading.Thread(target=write)
    remove_file = logging_setup.remove_file

    def remove_with_writer(observer, path, observation):
        archive_opened.set()
        assert write_started.wait(5)
        assert not write_finished.is_set()
        remove_file(observer, path, observation)

    try:
        for index in range(30):
            logger.info("previous log message %d", index)
        monkeypatch.setattr(logging_setup, "remove_file", remove_with_writer)
        worker.start()
        assert clear_application_logs(logger, active) == (4, ())
        worker.join(5)
        assert write_finished.is_set()
        assert "queued writer" in active.read_text(encoding="utf-8")
        assert not list(tmp_path.glob("tidyfiles.log.[123]"))
        for index in range(20):
            logger.info("new log message %d", index)
        assert len(list(tmp_path.glob("tidyfiles.log.[123]"))) == 3
        for name in protected:
            assert (tmp_path / name).read_text(encoding="utf-8") == name
        for name in ("journals", "trash"):
            assert (tmp_path / name / "tidyfiles.log").read_text(encoding="utf-8") == name
    finally:
        archive_opened.set()
        if worker.ident is not None:
            worker.join(5)
        _close_managed_handlers(logger)


def test_clear_logs_reports_partial_failure_and_preserves_hard_link(tmp_path):
    active = tmp_path / "tidyfiles.log"
    logger = configure_logging(active, logger_name="tidyfiles.test.partial")
    try:
        logger.info("old message")
        protected = tmp_path / "original.txt"
        protected.write_text("keep this", encoding="utf-8")
        linked_archive = active.with_suffix(".log.1")
        linked_archive.hardlink_to(protected)
        archive = active.with_suffix(".log.2")
        archive.write_text("remove this", encoding="utf-8")
        cleared, failures = clear_application_logs(logger, active)
        assert cleared == 2 and len(failures) == 1
        assert linked_archive.name in failures[0] and not archive.exists()
        assert active.read_bytes() == b""
        assert protected.read_text(encoding="utf-8") == "keep this"
        assert linked_archive.samefile(protected)
        logger.info("still logging")
        assert "still logging" in read_application_log(active, active.name)
    finally:
        _close_managed_handlers(logger)


def test_clear_logs_rejects_junction_and_inaccessible_archive(tmp_path):
    active = tmp_path / "tidyfiles.log"
    logger = configure_logging(active, logger_name="tidyfiles.test.reparse")
    try:
        outside = tmp_path / "outside"
        outside.mkdir()
        target = outside / "keep.txt"
        target.write_text("protected", encoding="utf-8")
        junction = active.with_suffix(".log.1")
        subprocess.run(
            f'cmd.exe /d /c mklink /J "{junction}" "{outside}"',
            check=True, capture_output=True, creationflags=NO_CONSOLE,
        )
        locked = active.with_suffix(".log.2")
        locked.write_text("locked archive", encoding="utf-8")
        observer = logging_setup.WindowsPathObserver()
        handle = observer._open(str(locked), 0x80000000, 0, None, 3, 0, None)
        assert handle not in (None, -1, (1 << 64) - 1)
        try:
            with pytest.raises(PermissionError):
                read_application_log(active, locked.name)
            cleared, failures = clear_application_logs(logger, active)
        finally:
            observer._close(handle)
        assert cleared == 1 and len(failures) == 2
        assert junction.is_junction() and target.read_text(encoding="utf-8") == "protected"
        assert locked.read_text(encoding="utf-8") == "locked archive"
    finally:
        _close_managed_handlers(logger)
