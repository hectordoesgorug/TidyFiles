"""Format rename results and classify Trash transfer feedback."""

from pathlib import Path
from uuid import UUID

from tidyfiles.analysis.verification import VerificationResult, VerificationStatus
from tidyfiles.filesystem.cleanup import CleanupResult
from tidyfiles.filesystem.managed_trash import TrashOutcome, TrashResult
from tidyfiles.operations.rename_executor import RenameOutcome, RenameResult


def rename_result_summary(
    result: RenameResult,
    cleanup: CleanupResult | None,
    excluded: set[UUID],
    verified: tuple[VerificationResult, ...] = (),
) -> str:
    counts = {outcome: 0 for outcome in RenameOutcome}
    for item in result.entries:
        counts[item.outcome] += 1
    text = (
        f"Rename result: {counts[RenameOutcome.RENAMED]} renamed, "
        f"{counts[RenameOutcome.UNCHANGED]} unchanged, "
        f"{counts[RenameOutcome.FAILED_SAFE]} failed safely, "
        f"{counts[RenameOutcome.RECOVERY_REQUIRED]} need recovery, "
        f"{counts[RenameOutcome.NOT_PROCESSED] + len(excluded)} not processed."
    )
    lines = [result.detail] if result.detail else []
    if not lines:
        diagnostic = next(
            (
                item.detail
                for item in result.entries
                if item.outcome
                in {RenameOutcome.FAILED_SAFE, RenameOutcome.RECOVERY_REQUIRED}
                and item.detail
            ),
            None,
        )
        if diagnostic:
            lines.append(diagnostic)
    if excluded:
        lines.append(f"{len(excluded)} file(s) were excluded from the confirmed subset.")
    if verified:
        totals = {status: 0 for status in VerificationStatus}
        for row in verified:
            totals[row.status] += 1
        lines.append("Post-verify · " + " · ".join(
            f"{count} {status.value.lower()}" for status, count in totals.items() if count
        ))
        problems = [row for row in verified if row.status is not VerificationStatus.VERIFIED]
        lines.extend(
            f"{row.entry.original_filename} · {row.status.value} · {row.reason}"
            for row in problems[:12]
        )
        if len(problems) > 12:
            lines.append(f"{len(problems) - 12} more verification issue(s) in the log.")
    if cleanup is not None:
        if cleanup.detail:
            lines.append(f"Auto-clean: {cleanup.detail}")
        lines.extend(
            f"Auto-clean failed: {item.path} — {item.reason or 'deletion failed'}"
            for item in cleanup.failures[:12]
        )
        if not cleanup.detail and not cleanup.failures:
            lines.append(f"Auto-clean removed {len(cleanup.deleted_paths)} item(s).")
    if lines:
        text += "\n\n" + "\n".join(lines)
    return text


def classify_trash_result(
    result: TrashResult | None, error: Exception | None,
) -> tuple[list[UUID], list[tuple[UUID, str | None]], list[str]]:
    """Return moved IDs, ordered row details (None for moves), and problem messages."""
    moved: list[UUID] = []
    row_details: list[tuple[UUID, str | None]] = []
    problems: list[str] = []
    if result is not None:
        for item in result.entries:
            if item.outcome is TrashOutcome.TRASHED:
                moved.append(item.entry_id)
                detail = None
            else:
                detail = item.detail or result.detail or item.outcome.value.replace("_", " ")
                problems.append(f"{Path(item.source_path).name}: {detail}")
            row_details.append((item.entry_id, detail))
        if result.detail and not problems:
            problems.append(result.detail)
    if error is not None:
        problems.append(str(error))
    return moved, row_details, problems
