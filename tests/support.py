"""Window setup and subprocess flags shared by the test suite."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

if TYPE_CHECKING:
    from tidyfiles.storage import StorageLocation
    from tidyfiles.ui.app import _ApplicationRoot

NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def create_test_window(
    config: dict[str, Any],
    config_path: Path | None = None,
    *,
    mapped: bool = False,
    storage: StorageLocation | None = None,
) -> _ApplicationRoot:
    from tidyfiles.ui import app

    if mapped:
        return app.create_main_window(config, config_path, storage=storage)

    class WithdrawnRoot(app._ApplicationRoot):
        withdrawn_for_testing = True

        def __init__(self) -> None:
            super().__init__()
            # Withdraw before the application first processes Tk events.
            self.withdraw()

    with patch.object(app, "_ApplicationRoot", WithdrawnRoot):
        return app.create_main_window(config, config_path, storage=storage)
