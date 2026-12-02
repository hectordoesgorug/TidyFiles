# Architecture

TidyFiles currently consists of a small Python package with a Windows desktop
shell and foundational startup, configuration, storage, logging, and
single-instance modules. The pure filename engine evaluates finalized ordered
collection snapshots, and Bulk Rename displays its read-only previews through
the existing GUI. The shared in-memory collection supports import finalization
or rollback, sorting, manual ordering, selection, removal, and clearing. File
discovery and filename evaluation run in background services while all Tk
updates stay on the main thread. Separate read-only services plan destinations
and revalidate reviewed plans. Bulk Rename invokes the Windows rename executor
after preflight passes. The executor runs journaled ordinary rename and Single
Folder operations outside Tk.

## Startup and shutdown

```mermaid
flowchart TD
    A[python -m tidyfiles] --> B[__main__.py]
    B --> C[startup.main]
    C --> D[Acquire SingleInstanceGuard]
    D -->|Already running| E[Show message and exit]
    D -->|Acquired| F[Resolve writable storage]
    F --> G[Configure rotating logger]
    G --> H[Load config.json]
    H --> I[Create CustomTkinter window]
    I --> J[Run main loop]
    J --> K[Close mutex guard]
    H -->|Startup error| L[Log and display error]
    I -->|Startup error| L
    L --> K
```

The second-instance path ends before storage selection, logging, configuration
loading, or GUI import. The guard remains held through the GUI event loop and is
released on orderly shutdown. Bringing an existing window to the foreground is
not implemented.

## Package components

The package root owns the entry point, version, and startup foundations.
The desktop code in `ui` composes the collection, filename, analysis, and
operation services. Collection snapshots connect discovery and sorting with
filename evaluation and read-only analysis. Media support provides probing and
conversion, and the operation executors use the transaction and filesystem
services for journaled changes. Each subpackage initializer contains only a
docstring. Import implementation modules directly from the paths below.

| Module | Current responsibility |
| --- | --- |
| `src/tidyfiles/__init__.py` | Package version. |
| `src/tidyfiles/__main__.py` | `python -m tidyfiles` entry point. |
| `src/tidyfiles/startup.py` | Mutex-first startup, storage/config/log initialization, error reporting, GUI launch, and orderly guard cleanup. |
| `src/tidyfiles/instance.py` | Windows named-mutex acquisition, active-owner rejection, abandoned-mutex recovery, and handle cleanup. |
| `src/tidyfiles/storage.py` | Writable application-directory selection and `%LOCALAPPDATA%\TidyFiles` fallback for ordinary application data. |
| `src/tidyfiles/config.py` | Schema-v1 defaults, validation, loading, and atomic saving, including independent, default-off Auto-clean and Auto-Clear Trash settings. Invalid sort values use defaults without rewriting the file during load; other invalid configuration remains an error. |
| `src/tidyfiles/logging_setup.py` | Rotating log setup with a 5 MB active file, three backups, and a no-op fallback when file logging cannot be opened. |
| `src/tidyfiles/ui/desktop_utilities.py` | Delayed desktop tooltips, About dialog, and read-only application log viewer. |
| `src/tidyfiles/ui/profile_dialog.py` | Filename profile list, actions, and explicit format dropdown selection. |
| `src/tidyfiles/ui/columns_dialog.py` | Mode-specific column checklist, Restore Defaults control, and dialog lifecycle. |
| `src/tidyfiles/ui/recovery_dialog.py` | Recovery inspection details, transaction and path selection, action controls, and modal lifecycle. |
| `src/tidyfiles/ui/settings_dialog.py` | Settings sections, control values and availability, typed action callbacks, and window lifecycle. |
| `src/tidyfiles/ui/result_feedback.py` | Rename result summaries and shared Trash outcome classification. |
| `src/tidyfiles/ui/app.py` | CustomTkinter main window, shared controls and collection-backed Treeview, mode-aware Settings, debounced filename previews and diagnostics, column customization, appearance, and window geometry preferences. |
| `src/tidyfiles/collection/import_controller.py` | One active discovery session, Tk-thread result consumption, bounded incremental rendering, asynchronous final-order preparation, cancellation rollback, and shutdown coordination. |
| `src/tidyfiles/ui/ui_preferences.py` | Per-mode Treeview column defaults and safe preference recovery, plus window-geometry parsing and virtual-screen clamping. |
| `src/tidyfiles/collection/collection.py` | GUI-independent working collection with one authoritative ordered ID sequence, indexed membership, import lifecycle, management operations, ordering mode, and immutable snapshots. |
| `src/tidyfiles/collection/discovery.py` | Read-only file and recursive folder discovery, exclusions, metadata snapshots, one bounded background producer, batched collection updates, cooperative cancellation, and complete/incomplete/failed outcomes. |
| `src/tidyfiles/collection/sorting.py` | Pure sort criteria, directions, natural comparison keys, legacy file categories, and deterministic ordering without filesystem access. |
| `src/tidyfiles/filename/filename_format.py` | Pure parser producing immutable, source-ordered literal spans and token occurrences; structured parse errors retain the exact input expression, offset, and optional offending token. |
| `src/tidyfiles/filename/filename_evaluator.py` | Pure per-file and ordered-batch evaluation of parsed tokens and extensions; returns raw values, resolved candidates, validated names, and file-specific diagnostics. |
| `src/tidyfiles/filename/directory_metadata.py` | Read-only directory observations, diagnostics, and bounded directory-count caching. |
| `src/tidyfiles/filename/filename_integration.py` | Collection-snapshot adapter, structured evaluation results, request-currency checks, cooperative cancellation, progress, and one bounded background worker. |
| `src/tidyfiles/ui/format_reference.py` | Categorized parser-valid token insertion examples and the read-only filename-format reference text. |
| `src/tidyfiles/filename/filename_validation.py` | Pure legacy-character substitution and validation of one Windows filename component, including reserved device names, Unicode safety, and UTF-16 component length. |
| `src/tidyfiles/operations/destination_planning.py` | Read-only batch planning from a finalized snapshot and current filename evaluation, collision and dependency classification, and collision-only subset replanning. |
| `src/tidyfiles/operations/destination_observation.py` | Literal local Windows path, ancestor, volume, directory case, and occupancy observations. |
| `src/tidyfiles/operations/execution_preflight.py` | Review-time identity capture, full-batch refresh, and read-only identity, destination and exact-set revalidation. |
| `src/tidyfiles/operations/preflight_service.py` | A bounded preflight worker with replacement, cancellation, progress, and current-result tracking. |
| `src/tidyfiles/analysis/duplicate_analysis.py` | Read-only exact duplicate analysis of finalized collection snapshots, with bounded hashing, byte confirmation, ordered results, progress, and session-scoped evidence. |
| `src/tidyfiles/analysis/perceptual_analysis.py` | Read-only 64-bit image and sampled video perceptual hashing, session-scoped evidence, and deterministic probable-duplicate grouping. |
| `src/tidyfiles/analysis/verification.py` | Bounded read-only integrity checks for Pre-verify and Post-verify, including classification and corruption evidence. |
| `src/tidyfiles/media/media_metadata.py` | Background media cell values and review thumbnail preparation, with source observation checks. |
| `src/tidyfiles/ui/probable_dialog.py` | Modal group review, checkbox controls, and routing of the user's choice. |
| `src/tidyfiles/media/media_tools.py` | Portable FFmpeg and FFprobe resolution, bounded subprocesses, and explicitly authorized import. |
| `src/tidyfiles/media/repacker.py` | Repacker preferences and pure per-file format eligibility and output naming. |
| `src/tidyfiles/media/photo_conversion.py` | Single-file Pillow encoding to an exclusive temporary output, with per-attempt cleanup. |
| `src/tidyfiles/media/media_conversion.py` | Single-file FFmpeg video and audio conversion to reserved temporary outputs. |
| `src/tidyfiles/operations/repack_executor.py` | Standalone destination planning and combined execution of reviewed plans, mandatory output verification, journaled installation and source retirement, and recovery. |
| `src/tidyfiles/media/image_support.py` | Shared on-demand HEIF decoder registration for image consumers. |
| `src/tidyfiles/transactions/transaction_record.py` | Versioned transaction records, Windows identity encoding, and finalization evidence validation. |
| `src/tidyfiles/transactions/transaction_journal.py` | Pinned journal sessions, atomic persistence, the independent recovery locator, read-only discovery, and explicitly authorized recovery-record dismissal. |
| `src/tidyfiles/transactions/recovery.py` | Read-only current recovery observations and path/identity overlap protection for modifying services. |
| `src/tidyfiles/filesystem/cleanup.py` | Snapshot-scoped Auto-clean, temporary artifact cleanup, and guarded managed Trash clearing. |
| `src/tidyfiles/filesystem/windows_cleanup.py` | No-reparse directory enumeration and identity-bound deletion of files or verified empty directories. |
| `src/tidyfiles/operations/modifying_jobs.py` | Exclusive job reservation and preparation, modification, cancellation, and closure state. |
| `src/tidyfiles/operations/rename_executor.py` | Authorized scope binding, sequential dependency execution, journal checkpoints, and verified results. |
| `src/tidyfiles/filesystem/windows_rename.py` | Handle-relative, non-overwriting Windows rename and creation-time preservation. |
| `src/tidyfiles/filesystem/managed_trash.py` | Explicit Trash scope, centralized batch naming, transfer sequencing, and verified results. |
| `src/tidyfiles/filesystem/windows_trash.py` | Handle-relative batch creation, exclusive cross-volume copy, metadata and content checks, and guarded source removal. |
| `src/tidyfiles/filesystem/filesystem_paths.py` | Shared Windows system path and clutter-name exclusions. |

The GUI imports selected files and recursively selected folders by reading
metadata, without opening file contents. Import updates the shared collection
and table progressively. After the import is finalized, Bulk Rename can evaluate
the complete ordered processing collection without reading file contents.
Duplicate Finder uses the same table for the session's flat exclusion list.
`collection.py` stores the selected path spelling and a separate
case-insensitive, normalized Windows path key without resolving paths or
accessing the filesystem. Filesystem object identity is optional metadata and
does not merge distinct paths. Add Folder entries retain that folder as their
first import root, while Add Files entries use each file's immediate parent;
separate Add Folder root records carry cleanup authorization. Import sessions
append provisional entries, then finalize them or remove only their own new
entries and roots on cancellation. Effective order changes do not change entry
IDs, and downstream consumers receive immutable ordered snapshots. The model
does not modify source files. `discovery.py` uses one background producer with
a 128-record queue and a default batch size of 64; only the consumer registers
results in the collection. It reports progress counters without a percentage,
and does not materialize a folder's candidate paths before traversal. Discovery
excludes the three named clutter files case-insensitively, `$RECYCLE.BIN`,
`System Volume Information`, nonregular entries, and observed reparse points.
Discovery and native planning exclude the application directory's managed
Trash. Callers supply additional managed locations through the
`managed_paths` argument. Ordinary hidden and dot-prefixed files remain
eligible. Metadata includes size, timestamps, attributes, and
filesystem identity when available; Windows directory-entry identity is
re-read without following links when the initial entry data lacks a file ID.
Coverage errors produce an incomplete import while retaining discovered
entries; exclusions do not. Cancellation drains queued work, rejects later
results, and rolls back the current import after the producer stops. The
collection retains earlier incomplete-import records. Discovery order is
provisional until all results are consumed and the import is finalized. The
collection then either sorts all retained entries in automatic mode or keeps
existing order and appends the new entries sorted in manual mode. The default
sort is File Type + Name, ascending. The categories are images excluding GIF,
GIF, audio, video, and other files. Filenames sort naturally and
case-insensitively within each category. Name, extension, size, creation date,
modified date, and path are also supported. Descending reverses the complete
known compound key, including category order. Missing metadata sorts after
known values in both directions. Known zero values remain ordinary sortable
values. The legacy HEIC suffix is
an image sort category only; this does not add conversion support.

Natural comparison case-folds text and compares decimal runs by numeric value
without converting long runs to integers. Numerically equivalent padded names
use a deterministic case-sensitive filename and then natural full-path,
normalized-path, and original-path tie-breakers. For example, `Image 001.png`,
`Image 01.png`, and `Image 1.png` sort in that order. Sorting keys use only
stored collection values and never read the filesystem. Persistent criterion
and direction live in
`global_settings.sort_criterion` and `global_settings.sort_direction`; missing
or invalid values use File Type + Name, ascending. Manual mode is collection
state and is not saved as a preference.

The collection exposes Move Up, Move Down, Move to Top, Move to Bottom, and
complete ordered-ID replacement. Multi-selection is treated as a set while
selected order comes from the collection; relative order is preserved for both
selected and unaffected entries. Unknown selection IDs are ignored, while an
invalid complete permutation is rejected. Remove from List changes only
in-memory membership and retains import-root records and incomplete warnings.
Clear All removes collection entries, import records, roots, and diagnostics,
resets automatic mode, and retains sort preferences. Both actions leave source
files untouched. Management capabilities disable sort, reorder, removal, and
clear while an import is active. No final processing-readiness gate is exposed.

Each immutable snapshot carries a monotonic revision. `is_current(snapshot)`
checks collection identity and revision so membership or effective-order
changes, including canceled imports, invalidate downstream results without
reusing a prior revision. No-op reorder and removal operations do not advance
the revision. M2-E2 presents this collection progressively through one shared
Treeview. M2-E3 connects collection management to the same model rather than
maintaining feature-specific order or membership state.
The scan is a metadata snapshot and does not replace M3 execution-time
revalidation. The pure
`filename_evaluator.py` module consumes an existing parsed
expression and immutable per-file metadata. It evaluates literal text, original
stems, text extraction and manipulation, stored directory names, supplied
physical counts, collection sequences, and source/output extension context.
Manipulations update a separate working stem in source order and emit each
resulting stem at that token's position. Batch evaluation derives zero-based
indexes from its ordered snapshot, normalizes Windows parent identities without
filesystem access, and reports per-file failures. Numeric widths are at least
two digits; repeated numeric occurrences share width, with `<IncNrDir>` widths
calculated separately for each parent group. `<Ext>` emits the source extension
except for terminal `.<Ext>`, which emits the intended output extension.
Extension assembly recognizes only terminal literal suffixes matching the
source or intended output extension. Each batch result retains raw evaluated
text, its extension-resolved candidate, and (when valid) the sanitized filename
separately. The nine legacy invalid characters are substituted after evaluation;
emitted text is not parsed again. Other Unicode code points and their
normalization form are preserved. Validation rejects empty or whitespace-only
names, empty generated stems, `.`/`..`, trailing ASCII spaces or periods,
controls, invalid Unicode, overlong components, and reserved DOS device
basenames (`CON`, `PRN`, `AUX`, `NUL`, `CONIN$`, `CONOUT$`, `COM1`–`COM9`,
`LPT1`–`LPT9`, and COM/LPT superscript `¹`, `²`, and `³` forms), including
device basenames followed by extensions or multiple dotted suffixes. Component
length counts the final extension and separator in UTF-16 code units, with a
default limit of 255. Batch validity fails if any evaluation, extension, or
filename validation error occurs, and an empty format cannot authorize a rename
batch. Validated candidates are still not an executable filesystem plan. The
validator does not inspect target volumes, enforce full-path limits, check
collisions, or access the filesystem.
Source and target extensions may be supplied with or without a leading dot;
their supplied spelling is preserved in candidates. An empty extension means
the source or intended output has no suffix, while `None` means metadata is
unavailable.
The parser preserves commas in final `RepS`, `RepM`, and `Ins` arguments, and
evaluation uses them verbatim.

## Main window and shared collection

The main window creates one `WorkingCollection` at application startup using the saved
sort criterion and direction. It always opens on Bulk Rename with an empty
collection. All three tabs share the same controls and Treeview. Switching
modes updates control availability and the Treeview's columns and displayed
entries. It preserves the current expression and saved preferences.
Rows use the stable collection entry ID as the Treeview item ID. The shared
collection is available through `root.application.collection` (also exposed as
`root.working_collection`), and `root.application.refresh_collection()` renders
its immutable snapshot for infrequent complete refreshes.

`ui_preferences.py` keeps independent visibility and width preferences for
each mode, restores required columns, ignores unknown saved identifiers, and
falls back safely from invalid widths. Width changes, column visibility,
appearance, and window geometry use the existing atomic configuration file.
Filename columns do not stretch automatically, so manually resized widths stay
fixed while the window changes size; the horizontal scrollbar exposes columns
outside the viewport. Widths save on divider release and before a mode switch.
The Columns dialog displays the active mode's checklist and reports visibility
and restore requests through callbacks. The main window owns the preferences,
applies them to the Treeview, and saves them through the existing configuration
path. Reopening raises the existing window. A mode change or application
shutdown closes it, and closing it clears the main window's reference.
Window geometry is clamped to Tk's current virtual-screen bounds and rechecked
after window configuration changes. The Settings dialog owns its controls and
receives effective values and availability from the main window. The main
window owns configuration, persistence and rollback, mode restrictions,
profile application, and the media and logging workflows. Media workers
continue when Settings closes, and status updates target the current dialog.
Settings and the main window show the same Single Folder and Auto-clean
values when available. Single Folder is session-only. Import settings and
Deduplicate eligibility are captured when discovery starts and stay in effect
through its review.

Startup supplies the resolved portable or fallback storage location to the
desktop. The log viewer reads up to 5 MiB from the selected application log.
Confirmed clearing truncates the verified active stream under the handler's
write lock and removes only recognized archives through identity-checked
Windows deletion. It reports individual failures and leaves the same handler
available for later writes and rotation.

## Collection controls and change notifications

The shared toolbar exposes seven explicit sort criteria and an ascending or
descending direction. Preferences are saved in the existing atomic config file
and are shared across all tabs. Sorting uses captured entry metadata only;
missing values remain last in either direction. An explicit sort restores
automatic ordering. Manual movement buttons and row dragging change only the
collection's effective order; an effective change enters temporary manual mode.
Future imports keep the existing order and append their new entries sorted by
the saved preference. No-op movement does not change the mode or revision.

The Treeview uses entry UUIDs for row identities and selection. Sorting,
movement, and dragging preserve selected IDs. Dragging moves the selected rows
as an ordered group and highlights its before/after target. Releasing without a
valid target cancels the drag, and a changed collection revision rejects a stale
drop. The handler snapshots selection before the native Treeview press binding
runs, then restores it after motion crosses the drag threshold; dragging an
unselected row moves only that row. Drag auto-scroll is not implemented.
Ctrl+A and Delete are bound to the Treeview. The rename-format field has its own
Ctrl+A text-selection binding. Other text controls use native selection and
editing bindings. The main window binds Ctrl+O, Ctrl+Shift+O, Ctrl+L, and Esc
to the existing controls. A modal grab or pending close suppresses the
main-window shortcuts. Esc invokes Cancel only during a cancellable import.
The About dialog reads the version from `tidyfiles.__version__` and opens the
repository on explicit request.
Row context actions open a file
or containing folder, copy selected names or paths in effective order, remove
entries, or move the selection. Open File and Open Containing Folder require
exactly one selected entry; copying supports multiple selected entries.
Right-click on a selected row
preserves a multi-selection; an unselected row becomes the selection. Header
customization remains a separate action. Open File uses Windows' native file
association and disables a known set of executable and script extensions;
extension checks cannot identify every potentially launchable file.

Remove from List deletes only selected collection entries and retains folder
root records and incomplete-import warnings, so those paths can be imported
again. Clear All clears entries, import records, folder roots, diagnostics, and
manual mode while preserving sort preferences, column settings, window
appearance and geometry, and other global settings. Both controls, sorting,
movement, and dragging are unavailable during import or another collection
operation. Open and copy actions require a valid selection; copying can remain
available during discovery.

Downstream code can observe `root.application.collection` and its immutable
snapshots. After effective order or membership changes and import completion or
rollback, the application updates `root.collection_revision` and emits
`<<TidyFilesCollectionChanged>>`. Selection and column changes do not emit this
event. The Bulk Rename preview integration subscribes to the event, inspects a
current snapshot, and requests filename evaluation only after collection work is
finalized. It invalidates current previews as soon as import activity begins;
selection and column changes do not trigger evaluation.

M2-E2 enables Add Files and Add Folder while idle. During discovery, both import
buttons, remove, clear, sorting, movement, and processing controls are disabled;
tab switching, column customization, and Cancel remain available. Results are
consumed on the Tk thread in batches of at most 32 records per callback, with
an 8 ms queue-consumption budget. Rows first appear in provisional discovery
order. After traversal and queue consumption finish, final order is prepared
from an immutable snapshot on a worker and committed only if the collection
revision still matches. Treeview final-order updates use chunks of 96 rows.
Cancellation restores only the active import's entries and folder-root record,
preserving earlier entries, order, selection, and incomplete-import warnings.
Incomplete and failed import diagnostics remain available in a consolidated
details view after later successful imports. Closing during discovery or
import-order preparation requests cooperative cancellation and leaves the event
loop active until rollback finishes. An operating-system filesystem call that
has not returned can delay closure.

Add Files uses the native multi-file picker with an All Files option; Add Folder
uses the native folder picker and always scans recursively. The existing
discovery service retains exclusions, metadata capture, bounded queue capacity
128, default result batch size 64, and a single discovery worker. No selected
file contents are read. Import does not imply filename validation or processing
readiness.

Live filename previews, saved filename profiles, token insertion, and format
help are available. Collection removal, clearing, sorting, and manual movement
are available while idle and disabled during conflicting work. The Columns
dialog is functional. The rename field is session-only. Auto-clean is off by
default and can run after a complete successful rename. Counter is a session-only
switch, off by default, with no execution behavior. Resolution and length cells
show “— (not probed)” for filename extensions that identify applicable media
types and stay blank otherwise; no media probing is performed. The File type
column is inferred from the filename extension using Python's MIME database;
contents are not checked. Duplicate groups, proposed names, and operation
results are not fabricated.

## Filename profile configuration

The schema-1 `profiles` object maps each profile name to a definition. New and
updated definitions have a `format` string, a `single_folder` boolean, and a
`repacker` object. Repacker settings reuse the global key names for each
category. For example:

```json
{
  "Photo names": {
    "format": "<Name> <IncNr>",
    "single_folder": false,
    "repacker": {
      "photo_enabled": true, "photo_parallel": 4, "photo_format": "JPEG",
      "video_enabled": false, "video_parallel": 4, "video_format": "MP4",
      "audio_enabled": false, "audio_parallel": 4, "audio_format": "MP3"
    }
  }
}
```

Existing schema-1 definitions containing only `format` remain readable and use
the default Single Folder and Repacker values when applied. Invalid profile
fields surface a configuration error and preserve the existing file. Names
are checked case-insensitively and the three built-in labels are reserved.
Filename syntax is validated separately from collection-specific evaluation.

The Bulk Rename dialog and dropdown use the same apply path. Profile edits
write through the atomic configuration writer. Applying a profile writes
changed Repacker choices before changing the active expression or Single Folder
value. The expression trace then invalidates the preview once. The collection,
other preferences, and existing preflight and execution gates remain independent.
The active expression and Single Folder choice still start empty and off.

## Collection filename evaluation

`filename_integration.py` accepts one immutable `CollectionSnapshot`, parses
the expression before metadata acquisition, creates one engine context per
entry, and calls `evaluate_batch` once in effective collection order. Each
result row retains the original `CollectionEntry`, so stable entry ID, source
path and import context remain associated even after sorting or reordering.
`<DirName>` uses the first-established import-root name; `<SubDirName>` uses the
actual immediate parent name. Per-directory numbering uses the stored
normalized parent-path identity. The engine remains filesystem-independent.

`<NumFiles>` and `<NumDirs>` trigger one nonrecursive enumeration per distinct
parent directory in that evaluation. The provider counts regular physical
files and directories, including ordinary excluded clutter files. It skips
symlinks, junctions and other reparse entries, as well as special entries;
hard-link names are counted as separate directory entries. A failed or partial
listing leaves both counts unavailable and produces per-entry diagnostics.
`<NumItems>` remains the batch size. Expressions without physical count tokens
do not enumerate directories.

The background service has one worker and retains at most one replaceable
pending request. It reports parsing, metadata, context-building and batch
progress from the worker thread; a GUI consumer must marshal updates onto the
UI thread. Cancellation is cooperative and cannot interrupt a blocked
operating-system filesystem call. Evaluation never mutates the collection.
Batch errors remain visible per entry, while any parser, token, metadata or
filename-validation error makes the entire rename batch invalid.

The read-only provider in `directory_metadata.py` defaults to a bounded
256-entry LRU keyed by lexically normalized absolute directory path and
available filesystem object identity. The evaluation service owns one cache
for its lifetime and supplies it to each request. Standalone collection
evaluation creates a cache when its caller supplies none. Execution preflight
uses standalone evaluation with forced metadata refresh. Successful and
failed enumerations can be reused while the identity is unchanged.
Filesystems without a usable identity are not cached across requests.
Consumers can invalidate cached metadata or submit a forced refresh, which
invalidates prior evaluation currency. A cache hit and an
identity check do not prove that directory contents stayed unchanged. The
result request ID, collection ID/revision, expression and settings must all
match current inputs. `current_result()` checks a supplied snapshot and
optional expression and settings. The GUI uses the service's revision-based
currency check with `WorkingCollection.revision`, avoiding a full snapshot copy
for row rendering and control-state updates; M2 has no adjustable evaluation
settings. A candidate comparison reports raw candidate changes separately from
validated filename changes, so an invalid name is never promoted to a valid
preview candidate.

The Bulk Rename controls use saved profiles, three built-in formats, and a
categorized menu of parser-valid insertion examples for all 20 tokens.
The editable expression starts empty and stays session-only unless an explicit
profile save or update captures it. A
300 ms debounce feeds the existing single-worker service and its replaceable
pending request. Progress passes through a bounded thread-safe queue and is
coalesced on the Tk thread. Results are checked against request ID, expression,
collection identity and revision before being rendered in 96-row chunks. The
renderer checks currency again before each chunk and applies results by stable
entry ID. Evaluation currency and table presentation have separate checks.
The displayed request is recorded only after its current repaint completes.
Starting a repaint or rebuilding the table clears that record. A missing row
or failed widget update blocks processing and leaves Refresh Preview available
to rebuild the table. Active imports invalidate prior results and defer
evaluation until finalization. Leaving Bulk Rename clears its preview values
from the shared table. Returning to Bulk Rename repaints the cached result if
it is still current. Duplicate Finder and Repacker do not receive fabricated
analysis or output results.

The preview status column distinguishes Pending, Evaluating, Valid preview,
Unchanged, Invalid format, Invalid filename, Metadata unavailable, and Stale.
Unchanged uses exact filename equality, including case. Parser errors highlight
the format field, show one inline diagnostic, and mark all rows Invalid format
with neutral backgrounds. File-specific token, metadata, and validation errors
highlight only affected rows and are available through the row Details action.
Any error invalidates the complete rename batch; valid rows may remain visible
for review. The reference dialog is read-only and single-instance. Refresh
Preview invalidates cached directory observations and forces fresh acquisition
for count tokens. Its help text explains that it recalculates the existing
collection without rescanning folders. No filesystem watcher is used.

Collection presentation keeps a position index by stable entry ID and updates
only changed row-number, preview, status, and tag cells. Preview filename and
problem-row IDs avoid repeated full-row reads when clearing results. Identical
selection restoration and already-applied preview clearing are skipped.

The common status and progress area reports evaluation and processing stages.
In Bulk Rename, Process is enabled only for the current valid evaluation. It opens
background destination planning and fresh preflight, then runs the journaled
rename executor when a conflict-free plan passes unchanged. Exceptional plans
require review. Standalone Repacker uses its own eligibility-based preview.

An evaluation marked valid establishes that the filename expression was
evaluated and each filename component passed validation. Destination planning,
incomplete-import acknowledgment, duplicate analysis, preflight, and user
authorization are separate checks.

Directory observations are path-based snapshots. An external process can
replace a path between no-follow component checks and enumeration, and
metadata can change after observation. M3 must independently check sources,
filesystem metadata, destination availability, volume constraints and
collisions immediately before any proposed filesystem operation.

## Read-only destination planning

`plan_destinations()` consumes a finalized ordered collection snapshot, the
matching filename evaluation, the caller's current evaluation request ID, and
immutable destination options. It checks result currency, row coverage and
ordering, and complete filename validity before observing paths. It retains
evaluation diagnostics and blocks snapshots with incomplete imports. A plan
records the collection ID and revision, evaluation request,
expression and settings, options, and ordered rows keyed by stable collection
entry IDs.

Bulk Rename uses the current source parent. Single Folder uses the entry's
first-established import root independently of other roots. Add Files already
records the immediate parent as its root. Both modes use the engine's validated
filename verbatim, including sanitization and the evaluated extension. A
combined operation uses the same planner and preflight with the per-file
Repacker extension already applied to the candidate.

The planner indexes source and destination keys and tracks edges from each
operation to an occupant that must move. All rows targeting one path conflict,
including an unchanged row. A queue propagates blocked destinations backwards
through dependent moves. Valid chains list the vacating operation first. Swaps
and longer cycles are represented as groups that require staging. A case-only
rename also carries a staging requirement. The row sequence follows the input
collection regardless of dependency order. The service has a synchronous
callable interface with an injectable observer and uses no worker or queue.
A future GUI caller must schedule observation outside the Tk thread.

`replan_collision_subset()` checks the current revision, request ID, and options
against the reviewed plan and observes its proposed collision-only subset
again. It keeps the original candidate filenames and destination paths, and
reports IDs excluded from the original review. Safety and observation failures,
incomplete imports, and format failures prevent collision-only replanning.
The resulting plan describes the observations in that call. Processing still
requires explicit Process authorization, fresh preflight, and transaction
safeguards; a collision-only subset also requires confirmation.

## Execution preflight

`capture_review_plan()` runs the planner with handle-based identity capture
before a plan is used for preflight or exceptional review. `PreflightRequest`
binds that full plan and its evaluation to a current snapshot, evaluation ID,
expression, settings, destination options, and ordered intended IDs. The
intended set is either the full valid batch or the exact collision-only proposal
from the review. The
request carries the reviewed context and authorized scope. Clicking Process
authorizes an ordinary conflict-free scope. Collision-only subsets and plans
changed by preflight require renewed review and confirmation.

`run_preflight()` first checks input consistency by replaying the planner
against recorded observations. It checks source continuity against the import
and review baselines, then calls the existing evaluator for the full ordered
collection with forced metadata refresh. The new evaluation uses the preflight
request ID. Required directory counts refresh without rescanning the collection.
The result reports changed validated filenames and destination paths for review.
A format failure in any row blocks the batch, including a collision-only subset.

A second filesystem pass rechecks sources, parent identities and occupancy,
and rebuilds the full collision analysis. The planner then reclassifies the
exact intended subset with the same second-pass observations. Excluded source
names still occupy their paths and an excluded conflict clearing leaves the
intended set unchanged. A newly blocked row stops the set. Failures carry a
structured reason, request ID, and row or path where available. The result
retains the reviewed plan and available fresh evaluation and plan evidence.

`PreflightService` runs one request at a time with one replaceable pending
request. The worker reports correlated stage progress, batching item counts
where available. A new request supersedes the previous result. Callers use
`current_result()` alongside the current collection and evaluation context.
Cancellation is cooperative, including across a blocking native call once it
returns. Worker callbacks must be marshalled to the Tk thread by any future GUI
caller.

## Transaction infrastructure

A version-1 journal records the operation, transaction ID and UTC timestamps,
ordered entry IDs and paths, stage and outcome, native object and parent
observations, and any failure or verification evidence. Volume serials and
128-bit file IDs are fixed-width hexadecimal strings. Rename records can be
built from the exact intended set in a passing preflight. Persisted records
carry enough context for inspection without the working collection.

The journal store places new records in `journals/` beside the executable,
with `%LOCALAPPDATA%\TidyFiles\journals` as the preparation-time fallback.
The versioned `%LOCALAPPDATA%\TidyFiles\recovery_index.json` always maps
transaction IDs to absolute journal paths independently of configuration,
logs, and the selected journal directory. Preparation publishes the journal
before registering its path. Successful registration returns a writer pinned
to that path. Required checkpoints publish one complete record, and callers
can checkpoint several rows together. Identical checkpoints skip replacement.

Routine in-progress checkpoints reuse the validated JSON representation of
unchanged entries from the last successful publication. The session keeps the
representations private. Changed entries use the same codec as full records,
and every checkpoint verifies record-wide invariants. Preparation, state
transitions, finalization, and loading from disk validate every entry.
Checkpoint publication retries Windows access-denied and sharing-violation
errors up to two times after the initial attempt, verifying the prior durable
record before each retry. Persistent errors still fail the session closed.

`ModifyingJobCoordinator` reserves one slot per application. Preparation
can be cancelled. Entering modification requires a registered journal and
persists the in-progress boundary. The modifying phase disables cancellation
and normal application closure. The caller releases the slot after workers
have stopped and terminal evidence or failure has been recorded. The Windows
named mutex still owns process-level exclusivity. Journal writes and job
transitions that persist data belong off the Tk thread.

Recovery discovery inspects the current portable directory, fallback
directory, and locator paths. It groups locations by transaction ID and
reports unresolved, cleanup-pending, missing, inaccessible, and damaged
evidence. `JournalStore.inspect_recovery()` adds recorded source, destination,
staging, temporary, and verified Trash-copy paths with current no-follow
observations. Cross-volume Trash copies are compared with their recorded copy
identity, not the original source identity. Inspection never restores or removes
files.

`RecoveryGuard` compares proposed operation paths and observed identities with
unresolved transaction dependencies. Rename and Trash call it before preparing
and again after entering the modifying phase. Incomplete recovery discovery
blocks modification when independence cannot be established; unrelated paths
remain available when the evidence is complete.

## Standalone rename execution

`RenameExecutor` accepts an explicitly authorized `RenameScope` and
the caller's current passing preflight result. It matches the intended IDs,
excluded IDs, source and destination paths, revision, and options to the
reviewed scope. It reobserves the selected plan before preparing the
transaction and checks result currency again before the first move.
The caller owns the current-result check and keeps that context stable
through execution. Conversion-specific input is rejected.

The executor reserves the modifying-job slot, registers the journal, and
persists the in-progress transition. Independent renames and Single Folder
moves are direct same-volume operations. Chains follow the planner's
vacating order. For a swap or cycle, the executor stages one pivot in its
source parent, moves the remaining entries in reverse dependency order, and
installs the pivot. A case-only rename uses the same two-hop staging.
Exactly unchanged paths are verified in place.

Each move holds the source entry and parent handles across its before-move
checkpoint, rechecks the paths and vacancy, and issues a non-replacing move.
A fresh observer verifies the resulting entry and vacated path before its
after-move checkpoint. The executor stops on the first failure. Independent
final observations establish completed and untouched entries and staging
vacancies. Only fully verified outcomes retire the record. Results include
per-entry outcomes, observed locations, and the transaction ID.

The standalone service returns results without changing the working collection.
It reports correlated progress without calling Tk. The M3-G GUI supplies
destination review, scheduling, and collection completion updates. The M3-F
recovery guard protects paths and identities needed by unresolved transactions.

## Standalone managed Trash

`TrashExecutor` accepts an explicitly authorized `TrashScope` containing
ordered entry IDs, exact source paths, and current Windows observations.
Callers determine eligibility. The service rechecks sources, reserves the
shared job slot, prepares the batch and its destinations, and persists a
registered `OperationType.TRASH` journal before touching any source.

The application directory contains the sole Trash root. It uses the
executable directory when frozen and the checkout root in development.
Each batch uses a UTC timestamp and unique identifier. Allocation preserves
original basenames when available and generates names for collisions or
path-length limits. Native creation and rename reject occupied destinations.

Same-volume transfers reuse the bound Windows rename. Cross-volume
transfers copy through guarded handles and compare the streams byte for
byte in bounded chunks. The journal records the verified destination
identity and SHA-256 before handle-bound source removal. It records the
verified result afterward. Copy evidence uses an operation-specific
extension to the version 1 record. Rename evidence continues to require
the original object identity.

The service stops at the first failure and returns per-entry paths,
outcomes, and the transaction ID. Journals retire only after verification
of the complete scope. Recovery inspection distinguishes retained cross-volume
copy identity from source identity. Trash clearing applies to recognized
batches under the dedicated managed Trash directory. These batches require no
per-file ownership records. The desktop workflow connects confirmed manual
clearing and normal-exit Auto-Clear Trash to the service. Deduplicate and Purge authorize their
respective captured exclusion scopes.

## Recovery and cleanup services

`RecoveryInspector` combines journal discovery with current no-follow
observations while preserving recorded expectations. The service is read-only;
the GUI displays unresolved transactions and relevant paths at startup and can
open a selected location in File Explorer without resolving the transaction.
Users can explicitly clear selected journal records and their locator entries
after confirmation. This discards recovery information only; it does not touch
recorded source, destination, or staging paths. Clearing is disabled during
active processing, and the next inspection refreshes the displayed warnings.
`RecoveryGuard` protects
unresolved source, destination, staging, temporary, Trash-copy, and filesystem
identity dependencies at the rename and Trash boundaries.

`TemporaryArtifactCleaner` accepts only a successful entry's journal-recorded
temporary path plus its creation-time identity observation from the active
modifying job. It excludes source identities, checks other recovery
dependencies and protected system paths, and removes a single file or verified
empty directory through a handle. It never recursively removes directories. A
cleanup failure is reported separately. Journal finalization independently
verifies that every recorded staging or temporary path is vacant; it never
deletes those paths. Staged rename originals remain protected and are moved,
not deleted.

`AutoCleanService` requires an enabled setting, complete successful primary
processing, a finalized collection snapshot, no partial or unresolved entries,
complete import discovery, and explicit Add Folder roots. It deletes only
case-insensitive exact matches for `Thumbs.db`, `.DS_Store`, and `desktop.ini`,
then attempts empty descendant directories deepest first. It preserves each
imported root, managed/system paths, links, other contents, and recovery
dependencies. Callers must provide successful operation output paths, which are
preserved even when their names match the allowlist. Identity and parent
relationships are rechecked before native, nonrecursive deletion. The service
can run inside its owning job; independent requests reserve the cleanup job
slot.

`TrashClearService` clears files inside recognized batches under the dedicated
managed Trash directory. It accepts M3-E timestamp-and-UUID batches and legacy
timestamp batches; entries inside them need no separate ownership records.
Files are deleted individually and directories are removed only after they are
empty, deepest first. Unresolved recovery paths, links, failed or unverifiable
entries, and unrecognized content directly under Trash are preserved. Manual
clearing requires explicit authorization. The GUI requests confirmation before
manual clearing. Auto-Clear Trash remains a separate, default-off setting and
runs only on normal exit while the coordinator is idle. Missing or empty Trash
and successful clearing are silent; errors or preserved and undeleted entries
produce a warning. Exit clearing does not create the Trash directory. No
ownership manifest was added.

## GUI rename integration

The Process control consumes the current filename evaluation and collection
snapshot after the preview is fully applied to the table. The direct Bulk
Rename action checks the same presentation gate. The live filename preview
shows ordinary operation names for review. Clicking Process authorizes that
scope. A valid, conflict-free destination plan proceeds
directly to fresh preflight, then to execution if preflight passes unchanged. A
collision-only subset is offered only when independent operations remain valid;
confirming it preserves the original reviewed candidate names. Fresh preflight
changes return to destination review. Incomplete import sessions require
explicit acknowledgment. Filename-format errors block the complete batch.

Preflight and the journaled Windows rename executor run outside Tk. Preparation
can be canceled; active modification cannot. Conflicting collection and
destination controls are disabled during processing, and normal close waits
until filesystem changes finish. In rename-only batches, successfully renamed
and unchanged entries leave the working collection. Failed and excluded entries
remain, with verified paths and diagnostics refreshed where available. Auto-clean receives the
original snapshot and successful output paths and runs only after complete
success. During modification, the status area reports completed files and
elapsed time, then estimates remaining time from measured progress. Failure
dialogs show the aggregate result and error instead of listing every unprocessed
path.

The result feedback module formats rename summaries and classifies Trash
transfers for Purge and Deduplicate. It takes executor results and returns
summary text or the moved entry IDs and ordered diagnostics. The main window
displays results, writes operation logs, and applies collection and operation
state changes.

The GUI also connects read-only startup recovery inspection, confirmed manual
recovery-record dismissal, manual Trash clearing, and the independent
Auto-Clear Trash setting for normal exit. The recovery dialog presents the
inspection and reports selected transaction IDs and paths. The main window
determines action availability, protects unresolved Repacker records, and
rechecks availability and dialog identity after a clear confirmation. Journal
clearing and Repacker retry continue through the existing services.

Settings windows are raised and
deiconified when opened or reused. A delayed visibility restore handles the
temporary withdrawal used by CustomTkinter's Windows titlebar update.
Standalone Repacker shares these processing and recovery controls.

## Exact duplicate analysis

`DuplicateAnalyzer.analyze()` accepts a finalized `CollectionSnapshot` and
reports its collection ID and revision, exact groups, analyzed entry IDs, and
file-specific failures. The caller owns one analyzer per session and runs calls
serially off the UI thread. Progress callbacks report inspection, hashing,
comparison, and revalidation on the calling thread. Cancellation publishes no
partial result or new cache evidence. A blocked filesystem call may finish
before cancellation is observed.

The engine verifies that files are readable and match their discovery identities
and available metadata. Only shared-size files enter content hashing, including
zero-byte files. The default is xxHash128, with xxHash64 also supported. Hashing
uses 1 MiB reads with at most one outstanding task per configured worker. Each
equal-size, equal-hash bucket is partitioned by bounded byte comparisons, and
the first current collection member in each confirmed group is the keeper.
Groups and redundant members follow effective collection order.

Read-only, no-reparse handles are bound to observed objects and checked before
and after content reads. A fresh metadata pass excludes failures and changes
observed before completion. Cache reuse requires a matching entry, Windows
path and object observation including change time, collection, and hash algorithm.
It preserves valid hashes and known content partitions across cumulative
imports and reorderings. Removed entries leave the cache on the next completed
analysis. Distinct hard-link paths remain distinct collection entries.

During import preparation, the controller runs analysis over a projected final
order and holds the result until the collection commits that import revision.
The working collection keeps redundant entries in its path index and session
exclusion list. Processing snapshots contain only active entries. Canceled
imports preserve the preceding processing and exclusion state. An excluded
entry can follow its keeper when a later import confirms that keeper is
redundant to a new retained file.

The Duplicate Finder tab displays the excluded entry and its keeper's filename.
Files Excluded and the Finder's Deduplicate action authorize a revision-bound
snapshot for managed Trash. The executor checks discovery identity, confirms
current bytes, and holds read handles through transfer. It checks the keeper
again at the journaled move or source-removal boundary. Verified transfers
leave the exclusion list. Failures retain their exclusions and any required
recovery evidence. Files Excluded stays open for the transfer and refreshes
its revision-bound snapshot, pending counts, and results afterward. Both
entry points report progress and results in the main window, with per-file
failure details in the log. Windows path and metadata support follows the
native observer.

## Tests and CI

Tests are in `tests/` and use pytest. Configuration, storage, logging, package
startup, and Windows mutex behavior have focused coverage. Windows-specific
mutex tests use independent subprocesses and temporary directories; startup
tests use isolated temporary paths and fakes so they do not require a visible
desktop.

`.github/workflows/ci.yml` runs on `windows-latest`, sets up Python 3.13,
installs `.[dev]`, then runs Ruff and pytest. It does not run `compileall`.

## Perceptual analysis and portable media tools

`PerceptualAnalyzer.analyze()` accepts the remaining finalized processing
snapshot, duplicate preferences, and optional validated media tools. It
requires Duplicate Checker and Perceptual Hashing to be enabled. It returns
revision-scoped files, problems, sample positions, and probable groups.
Configured workers hash in bounded batches. Evidence is reused only for
matching source observations and, for video, matching tool observations.
Cancellation discards incomplete results. The caller owns one analyzer per
session and validates the returned revision before displaying results.

Pillow and ImageHash produce 64-bit pHashes. FFprobe reads the video stream
duration, with container duration as a fallback. FFmpeg extracts frames at
10%, 30%, 50%, 70%, and 90% through a pipe. An incomplete sample set stays in
the result for diagnosis and cannot enter a group. Hamming similarities are
averaged by corresponding video position. Each group compares candidates to
its first reference in collection order. Review order is largest first,
with collection order breaking equal-size ties.

Settings checks both executables in the portable application directory
outside Tk. Locate and Import validates the selected pair, stages the copies,
checks the approved destination observations, and validates the installed
copies. If installation fails, it restores the prior pair where possible and
reports any retained backups. The implementation uses the portable directory
for all tools, independent of the working directory and PATH. Import and
metadata use the same portable resolver. Video hashing needs a validated pair,
while table metadata needs only FFprobe.

**Add Files** and **Add Folder** capture duplicate preferences for the import.
When both checks are enabled, the application schedules perceptual analysis
after finalizing exact exclusions and closing any **Files Excluded** review
with **OK**. Process stays disabled through probable review and any
authorized Trash transfer. Canceling perceptual analysis keeps the finalized
collection and any already completed exact transfers. Probable selections are
tracked as session exclusions before Trash starts. Failed paths stay reserved
until the collection is cleared. The application checks the collection revision
before presenting results or accepting a selection.

The metadata worker reads image dimensions with Pillow and video or audio
stream data with FFprobe. It caches successful observations and streams
revision- and tool-scoped results into the corresponding Treeview cells.
Preview readiness is independent of these display values. Before preparing a
rename or transferring files to Trash, the operation gives a canceled metadata
worker up to three seconds to release its handles. If the worker is still
active, the attempt ends safely. Metadata probing can resume after the canceled
worker exits.

## Integrity verification and Purge

Pre-verify runs in the existing import preparation worker after discovery.
The controller projects finalized entries for verification, filters positive
corruption results out of the exact-analysis snapshot, and commits both
exclusion categories with the prepared order. A canceled preparation rolls
back the import before either category is published. Files Excluded supports
separate Purge and Deduplicate transfers in either order. Its controls unlock
after the current transfer finishes. Only OK closes the dialog and continues
the import. Corruption exclusions retain their source observations and
reserve their paths for the session.

Pre-verify routes confirmed corruption to Files Excluded and the
per-file log. The Import Issues count and details include Unsupported,
Inaccessible, and Incomplete verification outcomes alongside existing
discovery and duplicate-check diagnostics. The button appears when at least
one reportable issue remains.

Post-verify uses the same verifier with the successfully processed paths and
final observations from the rename executor. It runs before eligible Auto-clean
and records its outcomes in the Treeview, rename summary, and log. Completed
rows leave the collection when the rename summary closes. Cleanup eligibility
uses the rename result and protects its output paths.

Both settings default off. The verifier uses bounded worker batches and reads
through identity-checked handles. Pillow loads supported image data. FFprobe
checks supported audio and video containers and streams without full decoding.
Other files get a read of up to 512 bytes. The outcomes are Verified, Corrupted,
Unsupported, Inaccessible, and Incomplete. Only a recognized structural
defect, recognized decoding damage, or missing mandatory data in a known
format can produce Purge evidence.

## Repacker configuration and format eligibility

Schema-v1 `global_settings` stores `photo_enabled`, `photo_parallel`, and
`photo_format`, and the corresponding `video_*` and `audio_*` keys. Each
category defaults to disabled with four workers and accepts integer worker
counts from 1 through 8. The table gives the accepted output setting values
and canonical extensions, with each category's default listed first. Existing
configs missing any of these keys use the same defaults. Configuration loading
and saving retain the existing validation and atomic persistence.

| Category | Candidate input extensions | Output formats and extensions |
| --- | --- | --- |
| Photo | `.jpg`, `.jpeg`, `.png`, `.bmp`, `.tif`, `.tiff`, `.webp`, `.raw`, `.heic` | JPEG `.jpg`, PNG `.png`, TIFF `.tiff` |
| Video | `.mp4`, `.avi`, `.mov`, `.wmv`, `.flv`, `.webm`, `.mkv`, `.m4v`, `.3gp`, `.mpg`, `.mpeg`, `.ogv`, `.ts` | MP4 `.mp4`, MKV `.mkv` |
| Audio | `.mp3`, `.wav`, `.flac`, `.aac`, `.ogg`, `.wma`, `.m4a`, `.opus`, `.ape`, `.alac` | MP3 `.mp3`, WAV `.wav` |

Filtering, previews, and execution share the same extension-based eligibility
rules. A candidate requires conversion when its category is enabled and its
extension differs from the selected format. Matching is
case-insensitive. JPG and JPEG are equivalent, as are TIF and TIFF. MPG and
MPEG require conversion to MP4. GIF is outside the matrix. Equivalent files
retain their original extension spelling. Converted names use the canonical
target extension.

`evaluate_repacking()` returns the original stem, source and intended output
extensions, and whether conversion is required. For standalone Repacker it
provides a filename candidate with the original stem and no rename expression.
For combined Rename + Repack, the per-file values fit the existing filename
evaluator. Terminal `.<Ext>` uses the intended output extension and embedded
`<Ext>` uses the source extension. Files that keep their format follow the
existing rename extension rules. The Bulk Rename preview
binds the Repacker preferences to the evaluation request. Changing those
preferences refreshes the preview. The standalone table uses the eligibility
result directly.

Eligibility depends only on the filename and preferences. HEIC decoding
depends on pillow-heif support, and `.raw` is a legacy candidate with
decoder-dependent coverage. Video and audio conversion use portable tool
resolution and bounded execution. Users supply FFmpeg and FFprobe in the
development application directory or beside `TidyFiles.exe` in
a frozen installation. No tools are searched on PATH, downloaded, installed,
bundled, or redistributed. The resolver checks tool availability without
requiring a specific build version. Unrelated features remain available when
tools are missing, and missing tools provide no evidence of corruption.

### Photo conversion

`convert_photo()` uses the photo format matrix and the selected photo Repacker
settings. It reads one source and returns a converted, skipped, or failed
result. JPEG uses quality 95, keeps opaque RGB or grayscale modes, composites
detected transparency onto white, and converts other modes to RGB. PNG uses
optimization and TIFF uses LZW compression. Both use Pillow's supported modes
and transparency handling. The converter uses the decoder's dimensions and
orientation with no additional image transformations. Only the opened image
frame is written. Metadata and additional frames can be omitted.

HEIC uses the same on-demand HEIF plugin registration as verification, media
metadata, and perceptual hashing. RAW remains dependent on Pillow decoding.
The caller provides an existing application-owned staging directory. The
converter pins the staging parent, creates one exclusively named temporary
file with the canonical suffix, and writes through the created handle. A
failed write requests removal through that same handle. The result includes
cleanup errors and the artifact path when cleanup cannot be confirmed.
Conversion success means the temporary file was written and closed. The
standalone Repacker executor verifies the output before installing it.

### Video and audio conversion

`convert_video()` uses portable FFprobe to inspect the first reported codec
name for each of video and audio. Missing audio is allowed. The compatibility
lists come from the legacy converter.

| Output | Video copy codecs | Audio copy codecs |
| --- | --- | --- |
| MP4 | `h264`, `h265`, `hevc`, `mpeg4`, `mpeg2video` | `aac`, `mp3`, `ac3` |
| MKV | `h264`, `h265`, `hevc`, `vp8`, `vp9`, `av1`, `mpeg4`, `mpeg2video`, `theora` | `aac`, `mp3`, `ac3`, `dts`, `flac`, `vorbis`, `opus`, `pcm_s16le` |

When both are compatible, FFmpeg uses stream copy with `+genpts+igndts` and
`-avoid_negative_ts make_zero`. Otherwise it copies each compatible stream
type and encodes incompatible video with `libx264`, `medium`, and CRF 23,
or incompatible audio with AAC at 128 kbps. Selective re-encoding also uses
`-avoid_negative_ts make_zero`. A failed command is reported without an
automatic re-encoding retry. FFmpeg selects streams automatically, so
additional audio tracks, subtitles, attachments, and other auxiliary streams
may be omitted. Codec inspection and FFmpeg's automatic selection can refer
to different streams in a multi-stream input.

`convert_audio()` uses portable FFmpeg and works independently of photo and
video settings. MP3 uses `libmp3lame` with VBR quality 0, input metadata
mapping and ID3v2.3. WAV uses signed 16-bit little-endian PCM at 44.1 kHz,
which can reduce the fidelity of higher-resolution sources. Other properties
use FFmpeg's defaults.

Both functions take a caller-owned staging directory and use the same result
type as the photo converter. They use the existing portable tool validator
and process runner. The runner launches without a shell or console window
and stops and reaps the process on interruption or timeout. Codec inspection
is bounded to 30 seconds and encoding to six hours. Before launching FFmpeg,
the converter exclusively
creates and pins the output file while permitting writes to that file. A
successful conversion result means FFmpeg exited successfully and wrote
nonempty output. The batch executor performs output verification and
installation. [File safety](FILE_SAFETY.md#temporary-media-conversion)

### Standalone Repacker execution

`RepackExecutor.execute()` accepts a finalized collection snapshot and the
existing Repacker preferences. It derives each same-directory destination
from the original stem and the canonical target extension. It rejects occupied,
aliased, unverifiable, and shared destinations before processing. For eligible rows,
the executor checks discovery identities, registers the planned staging
paths in the existing journal, and starts a single modifying job. A supplied
reader barrier must release background handles before processing starts.
Preparation can be canceled before the journal enters the modifying phase.

Photo, video, and audio run in that order. Each category uses its configured
worker count for bounded conversion and verification groups. Source reads
deny concurrent writes and deletion. Installation and journal updates run
serially. Results retain collection order with per-file outcomes, intended
destinations, successful output paths, and retained artifacts. Progress
reports completed files by category and overall. Independent failures allow
other files to proceed while the journal remains healthy.

Mandatory verification requires the converter's owned identity and a nonempty
output. Pillow checks the actual image format and loads the image. FFprobe
checks the container and expected media streams. The verifier distinguishes
MP4 from QuickTime and other closely related containers by its file-type
brand and Matroska from WebM by its EBML document type. Audio also requires
FFprobe at the installation boundary. Optional source and final-output
verification settings are independent of this check.

The transaction journal records the verified temporary output identity before
the first original move. The executor moves the original to a unique sibling staging
path and installs the verified output with guarded non-replacing renames.
It checks and pins the installed output while retiring the protected original.
Recovery reobserves recorded paths and identities. It restores a protected
original when the source path is vacant and installation failed, or reverifies
an installed output before completing a pending retirement. Uncertain paths
and damaged or unrecorded artifacts remain available for inspection.
Desktop startup displays recovery information. The existing recovery dialog
can retry a selected unresolved Repacker journal through the service and
prevents clearing that record while it remains unresolved.

### Standalone Repacker desktop workflow

Settings persist the three category switches, worker counts and output
formats immediately. Closing Settings leaves applied values in place. A
failed save restores the prior choices. The Repacker tab filters the existing
shared collection using extension-based eligibility and displays the original
stem and canonical suffix. Sorting applies to the full collection. Manual movement
changes the order of visible entries within their existing slots. The filter
does not affect import, duplicate analysis, or metadata collection.

Repack uses the displayed scope after import and duplicate review complete.
Its planning and recheck use the same backend observations as execution.
An unchanged conflict-free plan goes straight to processing. Changed plans
and collision-only subsets use the existing review dialog. The processing
queue reports category progress and final per-file results on the Tk thread.
Cancellation is available during preparation. Normal close and competing
modifying operations are blocked during critical work.

Installed paths update the shared entries and refresh file identities, sizes,
and media metadata. Optional Post-verify uses those final paths before
Auto-clean. With Auto-clean enabled, the list clears only installed entries.
The filesystem cleanup service still requires a complete successful batch
and explicit folder roots. Failed and unresolved entries remain in the
collection.

### Combined Rename + Repack

Bulk Rename uses the same reviewed destination plan for conversion and ordinary
renames. The preflight retains the original observations, final filenames,
destination observations, and dependency groups. Each Single Folder root is
planned independently. The destination rules allow same-volume placement.

Repacker processes photo, video, and audio preparation in order with the
existing worker limits. It verifies and journals owned temporary outputs before
the installation phase. The reviewed dependency order determines which
sources must move first. In a swap or cycle, original directory entries are
staged before the group installs its final files. Rename-only entries keep the
original file identity. Converted outputs move from temporary staging directly
to the final path. Independent groups can finish after a conversion fails.

One modifying job holds the transaction journal across conversion, rename and
installation. Mixed journals carry an optional combined marker and record both
original and converted identities as applicable. The same recovery retry
rechecks actual paths and identities. Post-verify and Auto-clean use the final
paths from verified results. Collection reconciliation keeps stable entry IDs
and invalidates media cells for paths and identities that changed.

## Package organization review

The source relocation preserved module responsibilities, dependency direction,
and deferred imports. The static dependency graph has no eager import cycles.
The desktop application remains in one module under `ui`.

The root `storage.py` still resolves the portable application directory.
Portable and Local AppData locations, media tool lookup, and the transaction
and recovery record formats use the same rules as before the relocation.
[Verification record](PROGRESS.md#m61--targeted-maintainability-review)

## Deferred public documentation and repository audit

The final documentation and repository audit (M6.2) follows M6.1 and precedes
M7. It is required before the first stable v1.0.0 release and covers technical
accuracy, navigation, and repository organization. [Milestone scope](PROGRESS.md#m62--final-documentation-and-repository-audit)
