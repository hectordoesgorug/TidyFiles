from __future__ import annotations

import customtkinter as ctk
import pytest


@pytest.fixture(scope="session", autouse=True)
def keep_withdrawn_test_dialogs_hidden():
    deiconify = ctk.CTkToplevel.deiconify

    def show(dialog: ctk.CTkToplevel) -> None:
        root = dialog._root()
        # On Windows, explicit deiconify can map a transient of a withdrawn root.
        if getattr(root, "withdrawn_for_testing", False) and root.state() == "withdrawn":
            return
        deiconify(dialog)

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(ctk.CTkToplevel, "deiconify", show)
        yield
