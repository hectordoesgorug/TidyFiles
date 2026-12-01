"""Filename profile management and explicit format dropdown selection."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import font, ttk
from typing import Any

import customtkinter as ctk

from tidyfiles.ui.desktop_utilities import add_tooltip


class FilenameFormatComboBox(ctk.CTkComboBox):
    def _dropdown_callback(self, value: str) -> None:
        # A profile label must never be written to the traced filename expression.
        if self._state != "disabled" and self._command is not None:
            self._command(value)


class ProfilesDialog(ctk.CTkToplevel):
    def __init__(
        self, parent: ctk.CTk,
        on_action: Callable[[str, str | None, str], None],
    ) -> None:
        super().__init__(parent)
        self.title("Filename Profiles")
        self.geometry("560x450")
        self.minsize(465, 365)
        self.transient(parent)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(self, text="Saved profiles", anchor="w").grid(
            row=0, column=0, sticky="ew", padx=14, pady=(10, 2),
        )
        listing = ctk.CTkFrame(self, fg_color="transparent")
        listing.grid(row=1, column=0, sticky="nsew", padx=14)
        listing.grid_columnconfigure(0, weight=1)
        listing.grid_rowconfigure(0, weight=1)
        self.listing = ttk.Treeview(
            listing, style="TidyFiles.Treeview", height=4, show="tree", selectmode="browse",
        )
        self.listing.grid(row=0, column=0, sticky="nsew")
        self.listing.column("#0", stretch=False)
        vertical = ctk.CTkScrollbar(listing, command=self.listing.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal = ctk.CTkScrollbar(
            listing, orientation="horizontal", command=self.listing.xview,
        )
        horizontal.grid(row=1, column=0, sticky="ew")
        self.listing.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self._list_font = font.Font(root=self, font=("Segoe UI", 10))
        self.listing.bind("<<TreeviewSelect>>", self._show_selection)

        ctk.CTkLabel(self, text="Saved filename expression", anchor="w").grid(
            row=2, column=0, sticky="ew", padx=14, pady=(5, 2),
        )
        self.expression = ctk.CTkTextbox(self, height=62, wrap="char", state="disabled")
        self.expression.grid(row=3, column=0, sticky="ew", padx=14)

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=4, column=0, sticky="ew", padx=14, pady=(8, 4))
        self.actions: dict[str, ctk.CTkButton] = {}
        for label, description in (
            ("Apply", "Load this profile's filename expression and operation settings."),
            ("Rename", "Rename the selected profile to the name entered below."),
            ("Update", "Replace the selected profile with the current Bulk Rename settings."),
            ("Delete", "Delete the selected saved definition after confirmation."),
        ):
            button = ctk.CTkButton(
                actions, text=label, width=79,
                command=lambda label=label: on_action(label, self.selected_name, self.name.get()),
            )
            button.pack(side="left", padx=(0, 6))
            add_tooltip(button, description)
            self.actions[label] = button

        create = ctk.CTkFrame(self, fg_color="transparent")
        create.grid(row=5, column=0, sticky="ew", padx=14, pady=4)
        ctk.CTkLabel(create, text="Profile name").pack(side="left", padx=(0, 7))
        self.name = ctk.CTkEntry(create)
        self.name.pack(side="left", expand=True, fill="x", padx=(0, 6))
        self.save_button = ctk.CTkButton(
            create, text="Save Profile", width=100,
            command=lambda: on_action("Save", None, self.name.get()),
        )
        self.save_button.pack(side="right")
        add_tooltip(self.name, "Enter a new name to save or rename a profile.")
        add_tooltip(self.save_button, "Save the current Bulk Rename settings as a new profile.")

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=6, column=0, sticky="ew", padx=14, pady=(3, 10))
        self.status = ctk.CTkLabel(footer, text="", anchor="w", justify="left", wraplength=320)
        self.status.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(footer, text="Close", width=78, command=self.destroy).pack(side="right")
        self._expressions: dict[str, str] = {}
        self._available = True

    @property
    def selected_name(self) -> str | None:
        selection = self.listing.selection()
        return str(self.listing.item(selection[0], "text")) if selection else None

    def show_profiles(self, profiles: dict[str, Any], selected: str | None = None) -> None:
        children = self.listing.get_children()
        if children:
            self.listing.delete(*children)
        self._expressions = {
            name: profiles[name]["format"] for name in sorted(profiles, key=str.casefold)
        }
        self.listing.column(
            "#0", width=max((150, *(self._list_font.measure(name) + 30 for name in profiles))),
        )
        for name in self._expressions:
            item = self.listing.insert("", "end", text=name)
            if name == selected:
                self.listing.selection_set(item)
                self.listing.focus(item)
                self.listing.see(item)
        self._show_selection()

    def set_available(self, available: bool) -> None:
        if self._available == available:
            return
        self._available = available
        self.save_button.configure(state="normal" if available else "disabled")
        self.name.configure(state="normal" if available else "disabled")
        self._update_action_states(self.selected_name)

    def _update_action_states(self, name: str | None) -> None:
        state = "normal" if self._available and name in self._expressions else "disabled"
        for button in self.actions.values():
            button.configure(state=state)

    def _show_selection(self, _event: tk.Event[Any] | None = None) -> None:
        name = self.selected_name
        text = self._expressions.get(name) if name is not None else None
        self.expression.configure(state="normal")
        self.expression.delete("1.0", "end")
        self.expression.insert(
            "1.0", text or ("Select a profile." if self._expressions else "No profiles saved."),
        )
        self.expression.configure(state="disabled")
        self._update_action_states(name)
