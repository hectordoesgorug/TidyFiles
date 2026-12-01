# Development

## Requirements

- Windows 11 x64
- Python 3.13 x64
- Git

The project uses CustomTkinter and the standard-library `ttk.Treeview`. The exact
duplicate engine uses `xxhash`. Perceptual hashing uses Pillow, ImageHash, and
pillow-heif. ImageHash supplies its scientific dependencies through normal
package installation. Ruff and pytest are development dependencies.

## Create the environment and install

From the repository root in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

The editable install includes the application and its runtime dependencies, as
well as pytest and Ruff.

## Source navigation

The entry point, version, configuration, storage, logging, and instance guard
are in the `src/tidyfiles` root. The main window is in
`src/tidyfiles/ui/app.py`, and the working collection is in
`src/tidyfiles/collection/collection.py`. Import implementations from their
subpackages. The tests remain in `tests`.
[Module locations and responsibilities](ARCHITECTURE.md#package-components)

## Launch and review the GUI

```powershell
.\.venv\Scripts\python.exe -m tidyfiles
```

The window opens with an empty file table. Add Files and Add Folder populate
the shared collection. Bulk Rename supports live previews, background preflight,
and journaled execution, including Single Folder. Duplicate Checker is on by
default and uses xxHash128 with four hash workers. Duplicate settings apply
to the next import. Enable categories and choose output formats in Settings,
then use the standalone Repacker tab. In a source checkout, writable
repository storage is preferred for the log. Git ignores configuration and
log files. Close the window normally to release the single-instance guard.

For desktop acceptance, use disposable folders with equal files and same-size
files with different contents. Import across Add Files and Add Folder, check
the active counts and numbered rename previews, then exercise both Files
Excluded buttons and the flat Duplicate Finder list. Check Cancel during
analysis and retry Deduplicate with a missing keeper or changed copy. Confirm
Deduplicate keeps Files Excluded open and refreshes its counts and outcomes.
Check the layout at the supported display scales
and exercise Clear Trash and normal-exit Auto-Clear Trash only against
disposable batches.

For probable duplicates, use two differently encoded copies of a test image.
Enable both duplicate settings and check the review after an import with and
without exact exclusions. Exercise Skip and the four selection or transfer
controls. Check largest-first ordering, thumbnails, and dialog resizing under
light and dark themes. With a clone, verify that Select All can transfer an
entire group and that a path changed during review is excluded from processing
and reported as a failed transfer. Switch tabs after review and verify the
shared rows and filename preview. Compare media columns with and without
FFprobe and confirm Process becomes available independently of those reads.

For verification acceptance, import a disposable folder containing a valid
photo, a truncated photo, an unsupported media file, and a pair of exact
copies. Check that Pre-verify works with Duplicate Checker disabled. With
both enabled, test Purge and Deduplicate in either order before pressing OK.
Check that controls lock during a transfer and that perceptual hashing starts
after OK when enabled. Verify that a file replaced during review remains
outside processing and is reported when Purge runs. Exercise
Post-verify with Auto-clean and check the completion summary and resulting
files after a verification issue.

## Shared controls, Settings, and logs

Manual desktop acceptance is pending. Use disposable inputs and the
[isolated app copy](REPACKER_TESTING.md#prepare-and-reset-the-fixtures) for
all filesystem changes. With that copy closed, seed distinct test text in
`tidyfiles.log` and `tidyfiles.log.1` inside the copy to exercise archive selection.

1. Check that the same controls and mode-specific columns are visible in all
   three modes, including at the minimum main-window size.
2. Check the unavailable format controls in Duplicate Finder and Repacker,
   unavailable Process in Duplicate Finder, and unavailable Deduplicate in
   Repacker. Check the readiness of Remove, Clear All, Purge, and Process
   with and without eligible rows.
3. Enter an unsaved filename expression, visit both other modes, and verify it
   is restored in Bulk Rename.
4. Enable verification and Photo in Bulk Rename. Confirm those switches are
   off in Duplicate Finder and restored in Bulk Rename and Repacker. Confirm
   Duplicate Checker is forced on in Duplicate Finder and off in Repacker.
5. Verify Settings follows the active tab and includes Processing, Repacker,
   Trash, Appearance, Media Tools, and Application Storage and Logs.
6. Resize Settings, scroll to the end, and verify Done remains accessible.
7. Toggle Single Folder and Auto-clean from both windows and confirm the
   values agree. Reopen Settings and confirm the values are retained.
8. Change System, Light, and Dark and inspect the main window, Settings, and
   the log viewer.
9. Hover over normal, disabled, and deferred controls. Verify the tooltip
   delay, the explanation, and dismissal on pointer exit and window close.
10. Open View Logs, check both scrollbars, select the active and archived
    logs, and exercise Refresh and Open Log Folder.
11. Cancel Clear Logs and verify the isolated log contents are unchanged.
12. Confirm Clear Logs in the isolated copy. Check its report and verify the
    open viewer refreshes and the archive disappears.
13. Perform another operation in the isolated app and verify logging
    continues in the active log.
14. Run an ordinary Bulk Rename batch and verify the final paths.
15. In Duplicate Finder, import identical disposable files and verify
    deterministic keeper selection, Deduplicate, and managed Trash.
16. Run standalone Repacker with verification enabled and confirm that only
    eligible outputs are converted at their reviewed paths.
17. Run combined Rename + Repack and compare installed paths with the preview.
18. Switch modes during discovery and confirm the collection and original
    analysis options are preserved. Check that a modifying operation locks the
    other relevant actions until it finishes.

## Filename profile acceptance

Manual acceptance is pending. Use an isolated app copy and disposable source
files for processing. [Isolated app setup](REPACKER_TESTING.md#prepare-and-reset-the-fixtures)

1. Open Profiles with no saved definitions and check the empty state.
2. Enter a valid expression and save a profile with an empty collection.
3. Save more profiles and check alphabetical order in the dialog and dropdown.
4. Select a saved profile in the dialog and click Apply.
5. Apply a different profile by selecting it from the Rename Format dropdown.
6. Select each of the three built-in formats and check that only the expression changes.
7. Apply a profile and verify Single Folder and all three Repacker categories,
   including each enable switch, worker count, and output format.
8. Compare unrelated settings before and after applying a profile.
9. Edit the applied expression and verify the saved definition stays intact.
10. Use Update and confirm replacement of the selected definition.
11. Enter a new name and use Rename. Verify the saved contents and active
    expression are retained.
12. Cancel Delete and verify the definition remains. Confirm Delete and verify
    the active expression and operation options are retained.
13. Try an empty name, a case-only duplicate, a built-in label, and an invalid
    expression. Check that validation leaves the configuration intact.
14. With disposable files imported, apply a profile and compare the refreshed
    filenames with the expected results. Check that the source files remain intact.
15. Switch through all three modes. Verify Profiles is available in Bulk Rename
    and the expression and collection are preserved.
16. Restart the app. Check the saved profile list and verify that the active
    expression and collection start empty and Single Folder starts off.
17. Check Light and Dark appearance, resizing, long-name scrolling, expression
    scrolling, and opening the dialog twice.
18. Process an ordinary rename and a combined Rename + Repack using disposable
    fixtures. Compare installed paths with the reviewed destinations.

## Keyboard shortcuts and About acceptance

Manual acceptance for the shared desktop controls, filename profiles, keyboard
shortcuts, and About is deferred to the consolidated M6-E desktop review.
Use disposable files and folders for scan, removal, and processing checks.

1. Press Ctrl+O and verify the Add Files dialog opens once.
2. Press Ctrl+Shift+O and verify the Add Folder dialog opens once.
3. Focus the file table and press Ctrl+A to select all displayed rows.
4. Press Ctrl+A in Rename Format, a profile name field, and the log viewer.
   Verify selection stays within the focused text control.
5. Focus the table and press Delete. Verify selected entries leave the list
   and their files stay on disk.
6. Press Delete in an editable text field and verify ordinary text deletion.
7. Press Ctrl+L and verify Settings opens.
8. Start a folder scan and press Esc. Check rollback and preservation of
   earlier imports.
9. During an active modifying operation, press Esc and check that it continues.
10. Switch modes and start blocking operations. Verify shortcuts follow the
    availability of their controls.
11. Check that shortcuts leave the underlying window inactive while a modal
    dialog has input. Check its own Esc behavior where applicable.
12. Hover over Add Files, Add Folder, Remove, Settings, and scan Cancel.
    Check the shortcut labels.
13. Open About and verify the name, development version, tagline, description,
    and supported platform.
14. Click the repository link and verify the default browser opens it.
15. Check About under System, Light, and Dark at the supported display scales.
16. Open About twice. Close it with Close and with the window control, and
    verify it can be reopened without duplicate or orphaned windows.

## Local checks

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m compileall -q src tests
.\.venv\Scripts\python.exe -m pip check
git diff --check
```

The current GitHub Actions workflow runs on Windows with Python 3.13 and runs
Ruff and pytest after installing `.[dev]`. Local compile checks and manual GUI
review remain separate from those CI results.

Nonvisual Tk tests withdraw the application window before processing events.
The test fixture also keeps its dialogs hidden when a workflow explicitly
reopens them. Test subprocesses use the Windows no-console flag and retain
their existing output capture. Real media tests use the same no-console media
runner as the application.

The following cases still require a mapped window:

- `test_app.py` maps the main-window integration test for the screen-boundary
  check, the movement-button test for measured widget geometry, the Settings
  appearance test for visibility and reopening, and the recovery clearing
  test for Tk listbox selection event delivery.
- `test_desktop_controls.py` maps the shared-controls test for on-screen layout
  at minimum width and the tooltip and log-viewer test for Tk hover events
  and tooltip visibility.
- `test_desktop_shortcuts.py` maps the keyboard and scan-cancellation cases
  for native focus, key event delivery, and modal grabs.
- `collection_controls_worker.py` maps the two movement and drag tests, the
  busy-controls and keyboard/context-menu tests, the native column-resizing
  test, and the Columns dialog test. These use real Treeview row or header
  hit-testing, native focus, or pointer event delivery. The separate restart
  subprocesses read persisted state with withdrawn windows.

The default suite runs without portable media executables. With a local pair
installed as described in the [README](../README.md#optional-media-tools), run
the opt-in integration tests against disposable media:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/media_integration_worker.py
```

The tested pair reported `9.1-essentials_build-www.gyan.dev` for both tools.
The test suite leaves the supplied executables intact and tests copying only
into a disposable application directory.

Use the [Repacker manual testing checklist](REPACKER_TESTING.md) to generate
fresh desktop fixtures, run an isolated app copy, and check the workflows.

## Documentation boundaries

Tracked application documentation lives in `/docs`. The local `/legacy/` and
`/planning/` directories are Git-ignored references and are not part of the
tracked documentation set. Keep them read-only; do not copy their archives into
the repository.
