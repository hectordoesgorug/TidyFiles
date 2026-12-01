"""Present recovery inspections and report the user's selected actions."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING
from uuid import UUID

import customtkinter as ctk

if TYPE_CHECKING:
    from tidyfiles.transactions.recovery import RecoveryInspection


class RecoveryDialog(ctk.CTkToplevel):
    def __init__(
        self,
        parent: ctk.CTk,
        inspection: RecoveryInspection | None,
        error: Exception | None,
        *,
        offer_retry: bool,
        on_selection_changed: Callable[[], None],
        on_clear: Callable[[RecoveryDialog], None],
        on_retry: Callable[[RecoveryDialog], None],
        on_open_location: Callable[[RecoveryDialog, str], None],
        on_close: Callable[[RecoveryDialog], None],
    ) -> None:
        super().__init__(parent)
        self._closed = False
        self._on_close = on_close
        self.title("Recovery requires attention")
        self.geometry("800x640")
        self.minsize(620, 420)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Destroy>", self._on_destroy, add="+")
        body = ctk.CTkFrame(self)
        body.pack(fill="both", expand=True, padx=12, pady=12)
        ctk.CTkLabel(
            body,
            text=(
                "TidyFiles found transaction recovery information. No files were restored, "
                "moved, or deleted. Review the recorded stages and paths below."
                if error is None
                else f"Recovery inspection could not complete: {error}"
            ),
            anchor="w",
            justify="left",
            wraplength=740,
        ).pack(fill="x", padx=8, pady=(8, 8))
        ctk.CTkLabel(
            body,
            text="Select recovery records (Ctrl or Shift selects multiple):",
            anchor="w",
        ).pack(fill="x", padx=8, pady=(0, 4))
        transaction_frame = ctk.CTkFrame(body, fg_color="transparent")
        transaction_frame.pack(fill="x", padx=8, pady=(0, 8))
        self._transaction_list = tk.Listbox(
            transaction_frame, height=4, selectmode="extended", exportselection=False
        )
        transaction_scrollbar = tk.Scrollbar(
            transaction_frame, command=self._transaction_list.yview
        )
        self._transaction_list.configure(
            yscrollcommand=transaction_scrollbar.set
        )
        self._transaction_list.pack(side="left", fill="both", expand=True)
        transaction_scrollbar.pack(side="left", fill="y")
        self._transaction_ids = tuple(
            transaction.transaction_id for transaction in inspection.transactions
        ) if inspection is not None else ()
        if inspection is not None:
            for transaction in inspection.transactions:
                self._transaction_list.insert(
                    "end",
                    f"{transaction.transaction_id} · {transaction.journal_status.value}",
                )
        self._transaction_list.bind(
            "<<ListboxSelect>>",
            lambda _event: on_selection_changed() if not self._closed else None,
        )
        details = ctk.CTkTextbox(body, wrap="word")
        details.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        lines, self._paths = self._inspection_details(inspection)
        details.insert("1.0", "\n".join(lines) or "No transaction details are available.")
        details.configure(state="disabled")
        path_frame = ctk.CTkFrame(body, fg_color="transparent")
        path_frame.pack(fill="x", padx=8, pady=(0, 8))
        self._path_list = tk.Listbox(path_frame, height=6, exportselection=False)
        scrollbar = tk.Scrollbar(path_frame, command=self._path_list.yview)
        self._path_list.configure(yscrollcommand=scrollbar.set)
        self._path_list.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y")
        for path in self._paths:
            self._path_list.insert("end", path)
        actions = ctk.CTkFrame(body, fg_color="transparent")
        actions.pack(fill="x", padx=8, pady=(0, 4))
        self._clear_button = ctk.CTkButton(
            actions,
            text="Clear Recovery Records",
            command=lambda: on_clear(self) if not self._closed else None,
            state="disabled",
        )
        self._clear_button.pack(side="left", padx=(0, 8))
        self._retry_button: ctk.CTkButton | None = None
        if offer_retry:
            self._retry_button = ctk.CTkButton(
                actions, text="Retry Repacker recovery", state="disabled",
                command=lambda: on_retry(self) if not self._closed else None,
            )
            self._retry_button.pack(side="left", padx=(0, 8))

        def open_location() -> None:
            if not self._closed and (selection := self._path_list.curselection()):
                on_open_location(self, self._paths[selection[0]])

        ctk.CTkButton(
            actions,
            text="Open selected location in File Explorer",
            command=open_location,
        ).pack(side="left")
        ctk.CTkButton(actions, text="Close", width=90, command=self.close).pack(
            side="right"
        )
        self.grab_set()

    @staticmethod
    def _inspection_details(
        inspection: RecoveryInspection | None,
    ) -> tuple[list[str], tuple[str, ...]]:
        lines: list[str] = []
        paths: list[str] = []
        if inspection is not None:
            for issue in inspection.storage_issues:
                lines.append(f"Recovery storage: {issue.status.value} · {issue.path}")
                paths.append(str(issue.path))
                if issue.detail:
                    lines.append(f"  {issue.detail}")
            for transaction in inspection.transactions:
                operation = (
                    transaction.operation.value
                    if transaction.operation
                    else "unknown operation"
                )
                lines.append(
                    f"Transaction {transaction.transaction_id} · "
                    f"{operation} "
                    f"· {transaction.journal_status.value}"
                )
                for location in transaction.journal_locations:
                    paths.append(str(location.path))
                    lines.append(f"  Journal: {location.status.value} · {location.path}")
                    if location.detail:
                        lines.append(f"    {location.detail}")
                for entry in transaction.entries:
                    lines.append(
                        f"  {entry.source_path} → {entry.destination_path}"
                        f" · stage {entry.recorded_stage} · {entry.recorded_outcome.value}"
                    )
                    if entry.detail:
                        lines.append(f"    {entry.detail}")
                    for observed in entry.paths:
                        paths.append(observed.path)
                        lines.append(
                            f"    {observed.role}: {observed.path} · "
                            f"{observed.current.occupancy.value}"
                        )
                        if observed.current.reason:
                            lines.append(f"      {observed.current.reason}")
        return lines, tuple(dict.fromkeys(paths))

    def selected_transaction_ids(self) -> tuple[UUID, ...]:
        if self._closed:
            return ()
        selection = self._transaction_list.curselection()
        return tuple(self._transaction_ids[index] for index in selection)

    def set_action_availability(self, *, clear: bool, retry: bool) -> None:
        if self._closed:
            return
        self._clear_button.configure(state="normal" if clear else "disabled")
        if self._retry_button is not None:
            self._retry_button.configure(state="normal" if retry else "disabled")

    def activate(self) -> bool:
        if self._closed:
            return False
        try:
            if self.winfo_exists():
                self.lift()
                return True
        except tk.TclError:
            pass
        return False

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self.winfo_exists():
                self.destroy()
        except tk.TclError:
            pass
        self._notify_closed()

    def _on_destroy(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is self:
            self._notify_closed()

    def _notify_closed(self) -> None:
        if not self._closed:
            self._closed = True
            self._on_close(self)
