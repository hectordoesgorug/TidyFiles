# TidyFiles

TidyFiles is a Windows desktop application intended to organize files through
bulk renaming, duplicate review, and media repacking.

## Development status

The project is in early development. The application provides a single-instance
guard, configuration and logging foundations, and Bulk Rename, Duplicate
Finder, and Repacker tabs sharing one set of controls and one collection table.
Each tab enables the controls for its mode and keeps the unsaved filename
format and preferences available for later use. Add Files and
recursive Add Folder import selected paths progressively using read-only
filesystem metadata; incomplete scans keep their warnings, and cancellation
restores the collection state from before that import. Column visibility and
widths are customizable per mode; appearance and window placement are saved in
the existing configuration. The shared collection supports seven sorting
criteria, saved sort preferences, manual movement and row dragging, selection,
context-menu actions, Remove from List, and Clear All. These controls change only
the in-memory collection. File Type + Name sorts non-GIF images, GIFs, audio,
video, and other files in that order. It sorts names naturally and
case-insensitively within each group. Removing or clearing entries leaves
source files unchanged.
Bulk Rename provides live filename
previews, three built-in formats, saved filename profiles, token insertion, a
scrollable token reference, and an explicit refresh for physical directory-count
metadata. The active format is session-only. Expression and file-specific
errors are shown in the preview;
Process uses the live filename preview as the review interface and runs fresh
preflight before renaming. Duplicate checking includes exact exclusion and
optional perceptual review. Integrity verification and Purge are available.
The **Repacker** tab converts photo, video, and audio files beside their
sources using recoverable transactions. **Bulk Rename** also converts eligible
files when their Repacker categories are enabled.
The application is not production-ready.

Right-click a row to open or copy its path or name. Processing entries also
support movement and removal. Common
executable and script filename extensions are disabled in Open File. Other
files open through their Windows association on explicit request.

Add Files and Add Folder use the settings effective when the import starts.
Duplicate Finder always checks for exact duplicates. Bulk Rename does so
when **Duplicate Checker** is enabled, and Repacker imports skip duplicate
analysis. Duplicate checking analyzes the cumulative processing collection
in the background. The first
verified copy in collection order stays in processing. **Files Excluded**
reports the redundant copies and the number of files remaining for processing.
Choose **OK** to keep those copies on disk or **Deduplicate** to authorize a
managed Trash transfer. Progress and results
appear in the main window's status area. The **Duplicate Finder** tab lists
excluded copies with their original filenames for later review. Use
**Deduplicate** in Bulk Rename or Duplicate Finder to transfer pending exact copies. Use
**Clear All** to clear the session's collection and exclusions.

**Pre-verify** and **Post-verify** in Settings are independent and default off.
Pre-verify checks the processing collection after discovery and before duplicate
analysis. Only files with positive corruption evidence leave processing.
**Files Excluded** shows the breakdown and remaining count. **Purge** there or
in the main window authorizes managed Trash transfer of pending corruption
exclusions. **Deduplicate** authorizes transfer of exact copies. The dialog
stays open, shows the transfer result and updated pending counts, and allows
the other action when files remain eligible. While a transfer runs, all
dialog controls are disabled. **OK** closes the dialog and leaves remaining
excluded files on disk.

**Import Issues** shows unsupported, inaccessible, and incomplete Pre-verify
results alongside discovery and duplicate-check diagnostics. Files Excluded
counts confirmed corruption, and the log records the evidence for each file.

With **Perceptual Hashing** also enabled, the import checks the remaining files
for similar images and videos. If Files Excluded appears, the check starts
after **OK** closes the dialog. Process
becomes available after review and preview preparation. The **Probable
Duplicates** dialog shows groups with the largest file first. **Auto-select**
checks every file except the largest in each group. **Delete Selected**
excludes the checked files from processing and sends them to managed Trash.
Transfer failures appear in the status area and log. **Skip** keeps the files
in the processing collection.

The shared table fills in image and video resolutions and video and audio
lengths as background reads finish. Applicable values that could not be read
show as unavailable. The preview and Process can be ready while these reads
continue.

Bulk Rename labels individually valid filename results **Valid preview**; it
does not check destination collisions, source identity or execution readiness.
Refresh Preview recalculates names for the existing collection and refreshes
required directory counts without rescanning folders or changing collection
membership. If the table could not be rebuilt after a canceled or failed import,
Refresh Preview retries that rebuild before Process becomes available.

Clicking Process authorizes the displayed operation scope. For an ordinary,
conflict-free plan, background preflight proceeds directly to journaled Windows
renaming when it passes unchanged. Process supports ordinary and combined
processing with Single Folder destinations. Each import root is flattened
independently. Collision-only partial processing and changed plans
require review; filename-format errors block the full batch, and incomplete
imports require acknowledgment. Preparation runs outside Tk and can be
canceled. Active filesystem modification cannot be canceled, and normal
application closure waits until it finishes. Processing status reports completed
files and elapsed time, with an estimated remaining time after enough progress.

Post-verify checks successful outputs at their final paths before eligible
Auto-clean. The Treeview and rename summary report the outcome. A failed
check leaves the output in place. Verification loads supported images with
Pillow, inspects supported audio and video containers and streams with
FFprobe, and reads up to 512 bytes for other files. **Verified** means those
limited checks passed.
The other outcomes are **Corrupted**, **Unsupported**, **Inaccessible**, and
**Incomplete**.

Startup displays unresolved transaction recovery details without restoring,
moving, or deleting files. Clear Recovery Records requires confirmation and
removes selected recovery information without changing affected files.
Select an unresolved Repacker transaction and use **Retry Repacker recovery**
to recheck the recorded paths. Its recovery record stays protected while the
transaction is unresolved. Clear
Trash requires confirmation for the inspected files and removable directories in
recognized managed batches. Items that arrive after inspection are preserved.
Auto-clean and Auto-Clear Trash are separate,
default-off settings. Filesystem Auto-clean runs only after complete processing success from
explicit Add Folder roots; Auto-Clear Trash runs only after normal exit and
warns only if it encounters errors or leaves content behind.

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| Ctrl+O | Add Files |
| Ctrl+Shift+O | Add Folder |
| Ctrl+A | Select all rows when the file table has focus |
| Delete | Remove selected entries when the file table has focus and removal is available |
| Ctrl+L | Open Settings |
| Esc | Cancel an active scan when cancellation is available |

Text inputs keep their normal selection and deletion behavior. The shortcuts
follow the same availability rules as the controls. Esc uses the existing
cooperative scan cancellation and rollback.

## Filename profiles

In **Bulk Rename**, open **Profiles** to save the current filename expression,
Single Folder choice, and Photo, Video, and Audio Repacker enable switches,
worker counts, and output formats. You can save a profile before importing
files. Names are unique regardless of letter case.

Apply a profile in the dialog or select its name from the **Rename Format**
dropdown. Saved profiles appear alphabetically above the three built-in
formats. A built-in format fills only the expression. Typing in the editor
always edits the expression, even when the text matches a profile name.
**Update** replaces a saved definition after confirmation. **Rename** changes
its name, and **Delete** removes the saved definition after confirmation.

Appearance, sorting, columns, window geometry, duplicate analysis, verification,
Auto-clean, Counter, Trash options, media tools, storage, the collection,
transactions, and recovery stay independent of profiles. TidyFiles starts with
an empty expression and collection. The active Single Folder choice lasts for
the session. Applied Repacker choices use their normal configuration persistence.

## Rename + Repack

Enable the categories you want in **Settings → Repacker**, then use the
existing Bulk Rename format and **Process** action. The preview refreshes when
the settings change. With JPEG selected, `<Name>_<Ext>.<Ext>` previews
`Holiday.png` as `Holiday_png.jpg`. The embedded token uses the source
extension and the terminal token uses the output extension. Files in an
equivalent format and files in disabled categories follow the ordinary
rename rules.

TidyFiles prepares and verifies conversions before renaming. It checks
collisions against the final destinations and safely installs verified
outputs there. Single Folder still works within each original import root
on its own volume. An unsuccessful conversion leaves the original recoverable
and prevents dependent moves. Independent files can continue.

Optional **Post-verify** checks the final paths before **Auto-clean**. If
Auto-clean is enabled, completed entries leave the collection. Otherwise they
remain under their final paths with refreshed metadata. Failed and unresolved
entries remain listed. Use **Retry Repacker recovery** for a selected
interrupted combined transaction.

## Standalone Repacker

In **Settings → Repacker**, enable the categories you want to convert, choose
their output formats, and set their independent worker counts from 1 to 8.
All categories start off with four workers. Defaults are JPEG, MP4, and MP3.
Photo also supports PNG and TIFF, video supports MKV, and audio supports WAV.
Settings save as you change them. [Supported input extensions](docs/ARCHITECTURE.md#repacker-configuration-and-format-eligibility)

The **Repacker** tab shows eligible files from the shared collection, in the
current collection order. It previews the original stem with the target
extension. For example, `Photo.png` becomes `Photo.jpg`. Equivalent extensions
such as `.jpeg` for JPEG stay out of this view. Click **Process** to check and
process the displayed plan. A changed plan or a collision-only subset requires
review. Video and audio need the portable tools for conversion and mandatory
verification. Photos can be repacked without the portable tools.

Verified outputs install beside their sources. Successful files remain in the
shared collection under their new paths unless **Auto-clean** is enabled.
Failed and unresolved files remain listed. **Post-verify**, when enabled,
checks installed outputs before Auto-clean. Filesystem Auto-clean still requires
a complete successful batch. FFmpeg can omit secondary streams, and photo
conversions can omit metadata or additional frames.

## Settings and application logs

Settings follows the active tab. Unavailable switches show their effective
state, and saved values return when their controls become applicable again.
Single Folder is session-only. Auto-clean, conversion, verification, and
duplicate analysis preferences use the existing configuration.

**Application Storage and Logs** shows the resolved configuration and log
paths and identifies portable or Local AppData storage. **View Logs** opens
the active log and available archives in a read-only window. **Clear Logs**
asks for confirmation before clearing those logs, reports any errors, and
leaves logging available for subsequent messages.

**About**, beside Settings, shows the current development version, supported
platform, and a link that opens the GitHub repository in the default browser.

## Optional media tools

Video perceptual hashing and video and audio repacking require local
`ffmpeg.exe` and `ffprobe.exe`. Audio and video verification and their metadata
columns use `ffprobe.exe`.
The recommended Windows
x64 reference is Gyan's FFmpeg 9.1 Essentials ZIP. Other
compatible versions are accepted. [FFmpeg downloads](https://ffmpeg.org/download.html)
[Gyan Windows builds](https://www.gyan.dev/ffmpeg/builds/)
[Essentials ZIP](https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip)

Extract the ZIP and find the `bin` directory. Place the two executables beside
`TidyFiles.exe`, or use **Settings → Locate and Import** and select the
`bin` directory. For a source checkout, the portable directory is the
repository root. Locate and Import copies the executables, retains the
originals, and asks before replacing existing copies.

TidyFiles checks the local versions in the background. You can also run these
commands from the portable directory:

```powershell
.\ffmpeg.exe -version
.\ffprobe.exe -version
```

Image perceptual hashing, exact duplicate checking, and renaming work without
the media tools. TidyFiles releases exclude both executables from archives and
PyInstaller bundles.

## Run locally

Use Python 3.13 x64 on Windows 11:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m tidyfiles
```

See [Development](docs/DEVELOPMENT.md) for checks and manual review, and
[Architecture](docs/ARCHITECTURE.md), [Progress](docs/PROGRESS.md), and
[File safety](docs/FILE_SAFETY.md) for implementation details and status.
