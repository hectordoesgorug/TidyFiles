"""Tooltips and application information windows."""

from __future__ import annotations

import os
import tkinter as tk
import webbrowser
from collections.abc import Callable
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from tidyfiles import __version__
from tidyfiles.logging_setup import application_log_paths, read_application_log

_REPOSITORY_URL = "https://github.com/hectordoesgorug/TidyFiles"


def add_tooltip(
    widget: ctk.CTkBaseClass, description: str | Callable[[], str]
) -> None:
    pending: str | None = None
    tip: tk.Toplevel | None = None

    def hide(_event: tk.Event | None = None) -> None:
        nonlocal pending, tip
        if pending is not None:
            widget.after_cancel(pending)
            pending = None
        if tip is not None:
            if tip.winfo_exists():
                tip.destroy()
            tip = None

    def show() -> None:
        nonlocal pending, tip
        pending = None
        if not widget.winfo_viewable():
            return
        tip = tk.Toplevel(widget, takefocus=False)
        tip.withdraw()
        tip.overrideredirect(True)
        text = description() if callable(description) else description
        dark = ctk.get_appearance_mode() == "Dark"
        tk.Label(
            tip, text=text, justify="left", wraplength=330,
            background="#383838" if dark else "#EDEDED",
            foreground="#F2F2F2" if dark else "#202020",
            padx=7, pady=4,
        ).pack()
        tip.update_idletasks()
        x, y = widget.winfo_pointerxy()
        right = widget.winfo_vrootx() + widget.winfo_vrootwidth()
        bottom = widget.winfo_vrooty() + widget.winfo_vrootheight()
        x = min(x + 12, right - tip.winfo_reqwidth())
        y = y + 19 if y + 19 + tip.winfo_reqheight() <= bottom else y - tip.winfo_reqheight() - 8
        tip.geometry(f"{x:+d}{y:+d}")
        tip.deiconify()

    def enter(_event: tk.Event) -> None:
        nonlocal pending
        hide()
        pending = widget.after(550, show)

    widget.bind("<Enter>", enter, add="+")
    widget.bind("<Leave>", hide, add="+")
    widget.bind("<ButtonPress-1>", hide, add="+")
    tk.Misc.bind(widget, "<Unmap>", hide, add="+")
    tk.Misc.bind(widget, "<Destroy>", hide, add="+")


class AboutDialog(ctk.CTkToplevel):
    def __init__(self, parent: ctk.CTk) -> None:
        super().__init__(parent)
        self.title("About TidyFiles")
        self.transient(parent)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=18, pady=16)
        ctk.CTkLabel(
            content, text="TidyFiles", font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(content, text=f"Version {__version__} · In development").pack(anchor="w")
        ctk.CTkLabel(
            content, text="Simple bulk file renamer and duplicate remover.",
            wraplength=405, justify="left", anchor="w",
        ).pack(fill="x", pady=(9, 2))
        ctk.CTkLabel(
            content, text=(
                "Rename files in bulk, detect duplicate files, and convert photo, video, "
                "and audio formats."
            ),
            wraplength=405, justify="left", anchor="w",
        ).pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(content, text="Supported platform: Windows 11 x64").pack(anchor="w")
        repository = ctk.CTkButton(content, text=_REPOSITORY_URL, command=self._open_repository)
        repository.pack(anchor="w", pady=(10, 4))
        add_tooltip(repository, "Open the TidyFiles repository in your default browser.")
        ctk.CTkButton(content, text="Close", width=78, command=self.destroy).pack(anchor="e")

        self.update_idletasks()
        width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        left, top = parent.winfo_vrootx(), parent.winfo_vrooty()
        right = left + parent.winfo_vrootwidth()
        bottom = top + parent.winfo_vrootheight()
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        self.geometry(f"+{max(left, min(x, right - width))}+{max(top, min(y, bottom - height))}")

    def _open_repository(self) -> None:
        try:
            if webbrowser.open(_REPOSITORY_URL):
                return
        except (OSError, webbrowser.Error):
            pass
        messagebox.showerror(
            "Could not open GitHub", "The browser could not be opened.", parent=self,
        )


class LogViewer(ctk.CTkToplevel):
    def __init__(self, parent: ctk.CTkToplevel, active_path: Path) -> None:
        super().__init__(parent)
        self.active_path = active_path
        self.title("Application Logs")
        self.geometry("860x535")
        self.minsize(555, 290)
        self.transient(parent)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        ctk.CTkLabel(toolbar, text="Log file").pack(side="left", padx=(0, 8))
        self.selection = ctk.CTkOptionMenu(toolbar, command=self.refresh, width=156)
        self.selection.pack(side="left", padx=(0, 7))
        self.selection.set(active_path.name)
        ctk.CTkButton(toolbar, text="Refresh", width=75, command=self.refresh).pack(side="left")
        ctk.CTkButton(
            toolbar, text="Open Log Folder", width=115, command=self._open_folder
        ).pack(side="left", padx=7)
        self.text = ctk.CTkTextbox(self, wrap="none", state="disabled")
        self.text.grid(row=1, column=0, sticky="nsew", padx=12, pady=5)
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=12, pady=(2, 10))
        self.status = ctk.CTkLabel(footer, anchor="w", justify="left", wraplength=430)
        self.status.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(footer, text="Close", width=76, command=self.destroy).pack(side="right")
        self.refresh()

    def refresh(self, _value: str | None = None) -> None:
        paths = application_log_paths(self.active_path)
        choices = [self.active_path.name]
        for path in paths[1:]:
            try:
                path.lstat()
            except FileNotFoundError:
                continue
            except OSError:
                pass
            choices.append(path.name)

        selected = self.selection.get()
        self.selection.configure(values=choices)
        removed = selected not in choices
        if removed:
            selected = self.active_path.name
            self.selection.set(selected)
        status = ""
        try:
            content = read_application_log(self.active_path, selected)
            if not content:
                status = "This log is empty."
            elif removed:
                status = "The selected archive is no longer available. Showing the active log."
        except FileNotFoundError:
            content, status = "", "This log is no longer available."
        except OSError as error:
            content, status = "", f"Could not read the log: {error}"
        self.status.configure(text=status)
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.configure(state="disabled")

    def _open_folder(self) -> None:
        try:
            os.startfile(str(self.active_path.parent))
        except OSError as error:
            messagebox.showerror("Open Log Folder", str(error), parent=self)
