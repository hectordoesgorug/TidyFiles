from dataclasses import replace
from uuid import uuid4

import pytest

from tidyfiles.analysis.verification import VerificationResult, VerificationStatus
from tidyfiles.collection.collection import CollectionEntry
from tidyfiles.filesystem.cleanup import CleanupItem, CleanupResult, CleanupStatus
from tidyfiles.filesystem.managed_trash import (
    TrashEntryResult,
    TrashOutcome,
    TrashResult,
    TrashState,
)
from tidyfiles.operations.rename_executor import (
    RenameEntryResult,
    RenameOutcome,
    RenameResult,
    RenameState,
)
from tidyfiles.ui.result_feedback import classify_trash_result, rename_result_summary


def test_rename_summary_counts_success_and_cleaned_items() -> None:
    entries = (
        RenameEntryResult(uuid4(), RenameOutcome.RENAMED),
        RenameEntryResult(uuid4(), RenameOutcome.UNCHANGED),
    )
    result = RenameResult(RenameState.SUCCEEDED, uuid4(), entries)
    cleanup = CleanupResult((CleanupItem("empty", CleanupStatus.DELETED),))

    assert rename_result_summary(result, cleanup, set()) == (
        "Rename result: 1 renamed, 1 unchanged, 0 failed safely, 0 need recovery, "
        "0 not processed.\n\nAuto-clean removed 1 item(s)."
    )


def test_rename_summary_counts_partial_outcomes_and_uses_first_available_failure() -> None:
    entries = (
        RenameEntryResult(uuid4(), RenameOutcome.RENAMED),
        RenameEntryResult(uuid4(), RenameOutcome.FAILED_SAFE),
        RenameEntryResult(uuid4(), RenameOutcome.RECOVERY_REQUIRED, detail="Recovery retained"),
        RenameEntryResult(uuid4(), RenameOutcome.FAILED_SAFE, detail="Later failure"),
        RenameEntryResult(uuid4(), RenameOutcome.NOT_PROCESSED, detail="Not attempted"),
    )
    result = RenameResult(RenameState.RECOVERY_REQUIRED, uuid4(), entries)

    assert rename_result_summary(result, None, {uuid4(), uuid4()}) == (
        "Rename result: 1 renamed, 0 unchanged, 2 failed safely, 1 need recovery, "
        "3 not processed.\n\nRecovery retained\n"
        "2 file(s) were excluded from the confirmed subset."
    )


def test_rename_summary_preserves_verification_order_and_detail_limits() -> None:
    entry = CollectionEntry(
        entry_id=uuid4(), source_path="original.txt", normalized_path_key="original.txt",
        original_filename="original.txt", source_extension=".txt", import_root_path=None,
        import_root_name=None, parent_path=None, parent_name=None, parent_identity=None,
        metadata=None, filesystem_identity=None, import_session_id=uuid4(), is_finalized=True,
    )
    statuses = (VerificationStatus.UNSUPPORTED, VerificationStatus.INACCESSIBLE) * 7
    verified = (
        *(
            VerificationResult(
                replace(entry, entry_id=uuid4(), original_filename=f"file-{index}.txt"),
                status,
                "Probe failed",
            )
            for index, status in enumerate(statuses)
        ),
        VerificationResult(entry, VerificationStatus.VERIFIED, "Valid"),
    )
    cleanup = CleanupResult(
        tuple(CleanupItem(f"empty-{index}", CleanupStatus.FAILED) for index in range(13)),
        "Some locations could not be cleaned",
    )
    result = RenameResult(
        RenameState.SUCCEEDED, uuid4(), (RenameEntryResult(entry.entry_id, RenameOutcome.RENAMED),),
    )

    assert rename_result_summary(result, cleanup, set(), verified).splitlines() == [
        "Rename result: 1 renamed, 0 unchanged, 0 failed safely, 0 need recovery, "
        "0 not processed.",
        "",
        "Post-verify · 1 verified · 7 unsupported · 7 inaccessible",
        *(
            f"file-{index}.txt · {status.value} · Probe failed"
            for index, status in enumerate(statuses[:12])
        ),
        "2 more verification issue(s) in the log.",
        "Auto-clean: Some locations could not be cleaned",
        *(f"Auto-clean failed: empty-{index} — deletion failed" for index in range(12)),
    ]


def test_classify_trash_result_preserves_moves_and_row_order() -> None:
    first, failed, second, pending = (uuid4() for _ in range(4))
    result = TrashResult(
        TrashState.RECOVERY_REQUIRED,
        uuid4(),
        (
            TrashEntryResult(first, "first.txt", TrashOutcome.TRASHED, detail="Ignored"),
            TrashEntryResult(
                failed, "nested/failed.txt", TrashOutcome.FAILED_SAFE, detail="Locked",
            ),
            TrashEntryResult(second, "second.txt", TrashOutcome.TRASHED),
            TrashEntryResult(pending, "pending.txt", TrashOutcome.NOT_PROCESSED),
        ),
    )

    assert classify_trash_result(result, OSError("Worker interrupted")) == (
        [first, second],
        [(first, None), (failed, "Locked"), (second, None), (pending, "not processed")],
        ["failed.txt: Locked", "pending.txt: not processed", "Worker interrupted"],
    )


def test_classify_trash_result_uses_batch_fallback_once_per_failed_row() -> None:
    first, second = uuid4(), uuid4()
    result = TrashResult(
        TrashState.FAILED_SAFE,
        uuid4(),
        (
            TrashEntryResult(first, "first.txt", TrashOutcome.FAILED_SAFE),
            TrashEntryResult(
                second, "second.txt", TrashOutcome.NOT_PROCESSED, detail="Path changed",
            ),
        ),
        "Batch interrupted",
    )

    assert classify_trash_result(result, None) == (
        [],
        [(first, "Batch interrupted"), (second, "Path changed")],
        ["first.txt: Batch interrupted", "second.txt: Path changed"],
    )


def test_classify_trash_result_preserves_batch_notice_after_success() -> None:
    entry_id = uuid4()
    result = TrashResult(
        TrashState.SUCCEEDED, uuid4(),
        (TrashEntryResult(entry_id, "moved.txt", TrashOutcome.TRASHED),),
        "Batch notice",
    )

    assert classify_trash_result(result, RuntimeError("Worker error")) == (
        [entry_id], [(entry_id, None)], ["Batch notice", "Worker error"],
    )


@pytest.mark.parametrize("error", [None, OSError("Worker failed")])
def test_classify_trash_result_without_result(error: OSError | None) -> None:
    assert classify_trash_result(None, error) == (
        [], [], [] if error is None else ["Worker failed"],
    )
