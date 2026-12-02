import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from support import NO_CONSOLE

import tidyfiles


def test_package_imports_from_source_layout() -> None:
    package_path = Path(tidyfiles.__file__).resolve()
    assert package_path.parent.name == "tidyfiles"
    assert package_path.parent.parent.name == "src"


def test_package_version_matches_distribution_metadata() -> None:
    assert tidyfiles.__version__ == version("tidyfiles")


def test_directory_metadata_import_does_not_load_integration_or_gui() -> None:
    script = """
import sys
from tidyfiles.filename.directory_metadata import DirectoryCountCache

assert DirectoryCountCache().max_entries == 256
assert "tidyfiles.filename.filename_integration" not in sys.modules
assert not any(name.startswith("tidyfiles.ui.") for name in sys.modules)
assert "tkinter" not in sys.modules and "customtkinter" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        creationflags=NO_CONSOLE,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stdout + result.stderr
