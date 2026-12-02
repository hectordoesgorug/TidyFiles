# Project Progress

## Current status

M0 through M5 are complete. The desktop application starts with an empty
collection and supports progressive import, sorting, read-only filename
previews, journaled Bulk Rename, and managed Trash. Exact and perceptual
duplicate analysis and optional integrity verification integrate with import.
The Repacker supports standalone and combined photo, video, and audio
processing with verified installation and recovery. Manual Repacker
acceptance passed on December 1, 2026. [Filename engine audit](FILENAME_ENGINE_COVERAGE.md)

| Milestone | Status | Scope |
| --- | --- | --- |
| M0-A | Complete | Baseline repository and legacy-reference inspection. |
| M0-B | Complete | Python project foundation, tests, portable storage, configuration, rotating logging, single-instance protection, and Windows CI. |
| M0-C | Complete | Minimal CustomTkinter shell with three tabs and an empty shared Treeview. |
| M1 | Complete | Pure parser and evaluator, extension resolution, and filename validation. Parse diagnostics retain the full expression. |
| M2 | Complete | Collection, discovery, management, filename integration, and GUI previews. |
| M2-D | Complete | Collection-backed filename evaluation, physical directory counts, bounded metadata cache, structured diagnostics, request currency, background progress and cancellation. |
| M2-E | Complete | Shared collection, import, management, and preview GUI. |
| M2-E1 | Complete | Main-window layout, shared empty collection presentation, context-specific columns, and persisted appearance and geometry preferences. |
| M2-E2 | Complete | Native import controls, progressive discovery, cancellation, ordering, and incomplete-import reporting. |
| M2-E3 | Complete | Shared sorting controls and preference persistence, manual ordering and drag-and-drop, selection shortcuts, row context actions, non-destructive removal and clearing, and collection-change notifications. |
| M2-E4 | Complete | Session-only live filename-format controls, token insertion and reference, background ordered previews, structured diagnostics, metadata refresh, and stale-result protection. |
| M2-E5 | Complete | Large-table performance, preview guidance, and lifecycle coverage. The manual test report records 21/21 passing checks. |
| M3 | Complete | Destination planning, preflight, journals, rename and Trash services, recovery inspection, overlap protection, cleanup, and Bulk Rename GUI integration. Manual Trash acceptance is deferred to M4. |
| M3-A | Complete | Standalone destination planning, collision and dependency classification, and read-only collision-only subset replanning. |
| M3-B | Complete | Review-time identity capture and cancellable read-only execution preflight. |
| M3-C | Complete | Durable journals, persistent recovery locator, recovery discovery, and modifying-job coordination. |
| M3-D | Complete | Standalone, journaled, handle-relative rename and same-volume Single Folder execution. |
| M3-E | Complete | Standalone recoverable deletion, guarded cross-volume copying, and managed Trash discovery exclusions. |
| M3-F | Complete | Read-only recovery observations, overlap guards, temporary artifact cleanup, Auto-clean, and guarded managed Trash clearing. |
| M3-G | Complete | Confirmed Bulk Rename execution, startup recovery notice, Auto-clean, manual Trash clearing, and normal-exit Auto-Clear Trash. |
| M4 | Complete | Duplicate analysis and verification. The manual test report and Windows CI recorded passing results. |
| M4-A | Implemented | Read-only exact duplicate detection, deterministic keepers, and session-scoped evidence. |
| M4-B | Implemented | Import-time exact duplicate exclusion, flat review, and explicit managed Trash transfer. |
| M4-C | Implemented | Perceptual hashing, probable grouping, and portable media dependencies. |
| M4-D | Implemented | Import-integrated probable duplicate review, authorized managed Trash transfers, and progressive media metadata. |
| M4-E | Implemented | Pre-verify, corruption exclusions, explicit Purge, and Post-verify for successful rename outputs. |
| M4-E1 | Implemented | Persistent Files Excluded review with independent Purge and Deduplicate transfers. |
| M4-F | Implemented | Audio integrity verification, file-type sorting, and test type narrowing. |
| M4-F1 | Implemented | Confirmed Pre-verify corruption appears in Files Excluded and the log. |
| M5 | Complete | Media repacking and portable media tools. Manual acceptance passed. |
| M5-A | Implemented | Schema-v1 Repacker preferences, format eligibility, and per-file extension selection. |
| M5-B | Implemented | Pillow photo conversion to application-owned temporary outputs. |
| M5-C | Implemented | Portable FFmpeg and FFprobe video and audio conversion to reserved temporary outputs. |
| M5-D | Implemented | Standalone Repacker batch execution, mandatory output verification, guarded installation and retirement, and recovery. |
| M5-E | Implemented | Standalone Repacker settings, filtering, previews, destination review, background execution, collection refresh, and recovery retry. |
| M5-F | Implemented | Combined Bulk Rename preview, final destination review, verified repacking and renaming under one journal, final-path Post-verify, and Auto-clean. |
| M5-G | Complete | Repacker integration audit, regression verification, and disposable test fixtures. |
| M6 | In progress | Complete desktop workflows. |
| M6-A | Implemented | Shared controls, mode-aware Settings, tooltips, and application log management. Manual acceptance deferred to M6-E. |
| M6-B | Implemented | Filename profile management, atomic persistence, and Bulk Rename dropdown integration. Manual acceptance deferred to M6-E. |
| M6-C | Implemented | Keyboard shortcuts and About. Manual acceptance deferred to M6-E. |
| M6.1 | In progress | Source relocation and completed extractions passed local and hosted Windows verification. The preview lifecycle assessment is complete. Hosted verification of the readiness correction is pending. |
| M6.2 | Planned | Final documentation and repository audit after M6.1 and before M7. Required before the first stable v1.0.0 release. |
| M7 | Planned | End-to-end integration, packaging, release readiness, and coverage closure. |

The sections below record the implementation and verification available at
each milestone.

## M2-E1 — Main window and shared collection presentation

The main window uses a vertical, responsive layout with a compact Settings
header, prominent Bulk Rename / Duplicate Finder / Repacker tabs, compact
mode-specific panels, a common collection toolbar, a full-width Treeview with
horizontal and vertical scrollbars, movement controls, a collection summary,
and a shared progress/status/action area. The table receives the expandable
window space. Fresh startup selects Bulk Rename and constructs one empty
`WorkingCollection` from saved sort preferences. All tabs use that collection
and the same Treeview; row IDs are stable collection entry IDs. Temporary
collection membership, selection, manual order, and unsaved format edits are
not saved.

The main-window behavior is summarized below.

| Area | Behavior |
| --- | --- |
| Window layout | A responsive grid gives the Treeview the full window width. |
| Customizable columns | Each mode has default columns in a fixed order. Required columns stay visible. Users can show optional columns, resize them, and restore defaults through the header context menu. Widths persist. |
| Shared collection toolbar | Add Files, Add Folder, sorting, manual movement, Remove from List, and Clear All apply to the shared collection. |
| Bulk Rename format controls | The editable field provides three built-in presets, Insert Token, Format Reference, and live evaluation. Profiles remain planned. Unsaved edits are session-only. |
| Optional post-processing Counter | The switch defaults off. The algorithm remains planned. |
| Operation switches | Single Folder changes destination planning. Auto-clean defaults off. Counter remains a UI-only CustomTkinter switch. |
| Filename diagnostics | Live evaluation provides row diagnostics, expression-wide invalidation, and preview clearing. |

The default visible columns are:

| Mode | Default visible columns, in order |
| --- | --- |
| Bulk Rename | Row, Original filename, New filename, Size, Status |
| Duplicate Finder | Row, Filename, Size, Group, Status |
| Repacker | Row, Original filename, New filename, Size, Resolution, Length, Status |

Initial widths in logical pixels are Row 50; Original filename 280; New
filename 280; Filename 320; Status 130; Size 100; Group 90; Resolution 120;
Length 100; Extension 85; File type 100; Date created and Date modified 160
each; Parent directory and Import root 200 each; Full path 400. These are
resizable starting values, and per-mode adjusted widths (including hidden
columns) persist independently.

Bulk Rename, Duplicate Finder, and Repacker have separate default column
layouts. Optional columns include Resolution, Length, Extension, File type, Date
created, Date modified, Parent directory, Import root, and Full path; Row and
Size may be hidden. Filename, New filename where applicable, and Status cannot
be hidden. Width preferences, including hidden columns, are independent per
mode. Missing, invalid, and unknown saved preferences fall back safely without
altering unrelated settings. “— (not probed)” identifies applicable media
metadata that is not available yet; blank cells indicate non-applicability.
Resolution and length probing, duplicate group data, proposed names, and
processing statuses are not fabricated. File type is inferred from the
filename extension using Python's MIME database; file contents are not checked.

The header Settings dialog exposes System, Light, and Dark appearance modes.
System is the default and updates the Treeview styling with the detected system
appearance. Window size and position are saved in the existing configuration
and clamped to the current Tk virtual-screen bounds. Physical multi-monitor and
DPI-change verification remains outstanding.

Counter's deferred contract is read-only validation after a completed rename,
deduplication, or repacking operation and applicable cleanup. It will validate
resulting directories independently, inspect actual resulting filenames,
infer varying numerical sequence components across files while ignoring
constant numbers, and compare the inferred values with the contiguous range
from 1 through the relevant file count. It will identify missing, repeated, and
out-of-range values; report ambiguous or undetectable sequences as inconclusive;
never guess between equally plausible components; never modify files; never
block, reverse, or invalidate completed processing; and include findings in
the operation summary. Mixed numbered/unnumbered files, partial operation
outcomes, and unrelated files already in result directories remain open until
Counter implementation is specified.

The preview requirements call for expression-wide syntax errors to highlight
the format field, show one diagnostic, clear stale filename previews, and mark
affected rows Invalid format while keeping row backgrounds neutral. File-specific
errors highlight only affected rows subtly, retain textual status, and expose
detailed diagnostics through a row context menu. Normal rows stay neutral;
text supplements color; contrast and selection remain clear in Light and Dark
modes; stale previews are not shown as current; any evaluation error invalidates
the rename batch; and destination-collision checks remain assigned to M3.

At M2-E1 completion, all unconnected controls were disabled and no automatic
import, evaluation, cleanup, or file operation occurred. M2-E2 now starts
discovery only after an explicit Add Files or Add Folder request; it does not
automatically evaluate or change files. The main window exposes the shared
collection as `root.application.collection` and retains
`root.application.refresh_collection()` for infrequent complete refreshes.

## M2-E2 — Import controls and progressive discovery

Native Add Files and recursive Add Folder dialogs delegate directly to the
existing discovery service. Accepted entries appear progressively in the
shared Treeview with stable collection-entry UUIDs and stored metadata only.
The filename-evaluation service remains unconnected; no contents are opened,
media is probed, or filenames are proposed. Existing path recognition prevents
duplicate entries, and first-established import contexts and explicit folder
roots remain collection-owned.

`ImportController` owns one active discovery session. Its Tk-thread poller
consumes at most 32 results per tick, in batches of at most 16, with an 8 ms
queue-consumption budget. The producer retains the existing one-worker,
128-record queue and result batch size of 64. Summary size accounting is
incremental. Final order is prepared from an immutable collection snapshot on a
worker and checked against the session and collection revision before commit.
The Treeview applies order with one native child-order update and refreshes row
values in chunks of 96. Automatic mode sorts all retained entries; manual mode
preserves prior order and appends the newly sorted entries. Manual movement
controls remain disabled.

The shared footer shows indeterminate progress and separate live discovery
counters. Cancel remains visible across tabs when applicable. Cancellation
waits for the producer to stop, removes only the current import's entries and
roots, restores prior order and selection, and retains earlier incomplete
warnings. Import issues opens one consolidated diagnostics view; later
successful imports do not clear older warnings. Closing during discovery
requests cancellation and waits asynchronously for retirement. A blocked
operating-system filesystem call can delay cancellation or close.

Automated GUI/controller, collection, and discovery tests cover dialog
delegation, progressive delivery, control and tab lifecycle, ordering,
cancellation/rollback, persistent warnings, worker failures, and source-file
preservation. Visual manual GUI review could not be performed because the
computer-use native pipe was unavailable after retry; scripted headful Tk
measurements below are not a substitute for visual review.

Headful Tk import measurements used isolated synthetic files, Windows 11 build
26300, Python 3.13.17, and an Intel Core i5-10300H. Values are local
observations, not CI thresholds. Discovery duration includes producer
wall time includes filesystem enumeration/metadata work and time blocked by the
bounded result queue. Queue-drain time runs from producer completion until the
consumer has consumed the final result. Order-preparation time measures the
asynchronous immutable-snapshot sort. Treeview apply/commit time runs from the
first final-order callback until the session becomes idle. Total time is from
import start until all rows are updated and the collection is finalized.

| New files | Rows after import | First visible row | Producer wall time | Queue drain | Order preparation | Treeview apply/commit | Total to finalized | Peak queue / capacity | Largest Tk heartbeat delay |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 1,000 | 0.055 s | 0.987 s | 0.137 s | 0.047 s | 0.363 s | 1.533 s | 128 / 128 | 28 ms |
| 10,000 additional | 11,000 | 0.018 s | 9.688 s | 0.115 s | 0.275 s | 3.947 s | 14.024 s | 128 / 128 | 264 ms |

Both runs used one discovery worker, queue capacity 128, and result batches of
64. The 10,000-file run ended with 11,000 cumulative rows. The Tk heartbeat
remained active, with a largest measured delay of 264 ms. A separate controlled
cancellation after 100 rows appeared returned the application to idle in
0.123 s (producer cancellation latency 0.030 s) and rolled back all temporary
rows. The earlier pre-optimization run exceeded four minutes without
completing and was stopped; repeated per-row Treeview moves were replaced by
the native child-order update before collecting the results above.

At the M2-E2 checkpoint, manual acceptance for cancellation and rollback, a
subsequent import after cancellation, and application closure during discovery
remained outstanding. M2-E5 adds automated lifecycle coverage for those paths.
M2-E3 completes the collection-management controls. They use stable entry IDs
and the existing collection APIs, preserve prior incomplete-import warnings
until Clear All, and remain unavailable during conflicting work. M2-E3 does not
enable processing or infer preview validity.

## M2-E3 — Collection management and ordering

M2-E3 connects the shared collection toolbar and Treeview to `WorkingCollection`.
The seven sort criteria and direction control remain available for an empty
collection, persist through the existing atomic config save, and apply across
all three tabs. Sorting uses captured metadata, runs preparation off the Tk
thread, rejects stale collection revisions, and updates row values in chunks of
96 after one Treeview child-order update. Natural sorting, missing-metadata
placement, deterministic tie-breakers, and compound-key behavior come from the
existing sorting module. A successful explicit sort restores automatic mode;
saved preferences determine ordering of later imports.

The four movement controls delegate to collection operations and preserve the
relative order of selected and unselected entries. Dragging moves a selected
group in one complete ordering update, indicates a before/after row target, and
rejects stale revisions. Invalid or outside drops cancel safely. Drag
auto-scrolling is not implemented. Effective manual reorder enters manual mode;
no-op movement does not. The summary shows total files, selected count, known
size or unavailable-size count, and a Manual order indicator when applicable.

Remove from List removes selected IDs from memory, preserves retained order,
folder-root records and prior incomplete-import warnings, and permits paths to
be imported again. Clear All removes entries, import sessions, roots and
collection diagnostics, resets manual mode, and retains sorting and other saved
preferences. Neither operation changes the filesystem. Ctrl+A and Delete are
scoped to the Treeview; Ctrl+A in the rename-format field selects that field's
text and Delete keeps its text-editing behavior. The row context menu opens
files or containing folders, copies selected filenames or full paths in
effective order, removes entries, and moves the selection. Right-clicking a
selected member preserves multi-selection; clicking an unselected row selects
it. Open File and Open Containing Folder require one selected row; copy actions
support multiple rows. Common executable and script extensions are disabled for
Open File; this suffix check cannot identify
every potentially launchable format. Header customization remains separate.

The GUI exposes `root.application.collection` for immutable snapshots and emits
`<<TidyFilesCollectionChanged>>` after effective order or membership changes and
import completion or rollback. `root.collection_revision` carries the revision
associated with the notification. Selection and column changes do not emit
collection-change events. M2-E4 observes this interface and requests current
filename evaluation only after collection work is finalized.

### GUI interaction corrections

The row-drag defect came from the native Treeview press binding collapsing an
existing multi-selection before drag motion read it. The widget now saves the
ordered selection on press and restores it when movement crosses the drag
threshold. An unselected row becomes a one-row drag; release without a valid
target still leaves collection order unchanged. The filename-width defect came
from automatic column stretching overriding deliberate widths during layout.
Filename columns now retain explicit widths, which are saved on divider release
and before a tab change. The Columns window is a single instance, raises when
reopened, closes on a mode change, clears its reference on destruction, and is
disposed of during application shutdown.

These corrections do not change explicit sorting: choosing a sort criterion or
direction returns the collection to automatic order. Imports continue to
preserve an existing manual order.

Automated M2-E3 checks use isolated synthetic files and mock external opening.
They cover sorting criteria and directions, preference restoration in a fresh
process, manual movement, drag group and stale-drop behavior, busy and stale
sort handling, worker and Treeview error recovery, closing during a pending
sort, removal and reimport, warning retention, Clear All preference
preservation, keyboard and context actions, source-file preservation, and
collection-change notifications. Corrective regressions drive native Tk press,
motion and release events for multi-selection drag and column-divider resizing,
and cover width persistence across refresh, import, tabs, and application
restart, plus the Columns window's close and mode-switch lifecycle. Manual
Windows GUI acceptance remains outstanding because the Computer Use native pipe
could not connect; generated Tk events do not replace visual review with a
physical mouse.

On Windows 11 build 26300 with Python 3.13.17, the focused application,
collection-management, sorting, configuration, and discovery-integration run
passed 64 tests; the isolated collection-controls worker suite passed 5 tests.
The complete repository suite passed 412 tests with no skips. Ruff,
`compileall -q src tests`, and `git diff --check` passed. No CI run is claimed
for this working-tree implementation.

The corrective GUI follow-up was checked on 2026-11-25 with the application and
collection-controls entry points (2 passed), the isolated collection-controls
worker suite (8 passed), and the complete repository suite (412 passed). Ruff,
`compileall -q src tests`, and `git diff --check` passed. Windows Computer Use
could not connect, so hands-on visual acceptance remains outstanding; no CI run
is claimed for these local changes.

Synthetic GUI performance runs used Windows 11 build 26300, Python 3.13.17, and
an Intel Core i5-10300H. Collections used synthetic paths and stored metadata;
no source files were created for the sort, move, reorder, or clear measurements.
Sort preparation was timed in the worker; GUI time includes polling and Treeview
updates. Other GUI time includes the synchronous action and any bounded row
updates. Times are seconds converted to milliseconds, rounded to 0.01 ms.

| Operation | 1,000 domain ms | 1,000 GUI ms | 1,000 total ms | 10,000 domain ms | 10,000 GUI ms | 10,000 total ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Natural filename sort | 10.22 | 316.79 | 327.01 | 138.38 | 1,695.36 | 1,833.75 |
| File Type + Name sort | 16.58 | 312.66 | 329.23 | 173.26 | 1,770.61 | 1,943.87 |
| Size sort | 8.87 | 290.37 | 299.24 | 90.26 | 1,790.09 | 1,880.35 |
| Move middle 10% to top | 0.48 | 314.10 | 314.58 | 4.54 | 1,720.62 | 1,725.16 |
| Complete manual reorder | 0.43 | 253.00 | 253.43 | 5.87 | 1,627.98 | 1,633.85 |
| Remove half the entries | 0.62 | 226.73 | 227.35 | 7.60 | 883.48 | 891.08 |
| Clear All | 0.04 | 56.64 | 56.68 | 0.49 | 71.45 | 71.94 |

Clear All was measured against a complete collection at each size; removal
selected half the entries. A 10 ms Tk heartbeat continued during the GUI
measurements. The largest observed heartbeat gap was 80.52 ms at 1,000 entries
and 165.45 ms at 10,000 entries. At 10,000 rows, sorting and full reorder took
about 1.6–1.9 seconds overall, with Treeview synchronization as the main cost.
These runs did not simulate a person clicking during the operation, so they
show event-loop servicing, not complete interactive responsiveness. M2-E2's
10,000-file import observed a 264 ms maximum heartbeat delay; the different
workloads do not establish a direct performance improvement. These measurements
are local observations, not CI thresholds or production-volume guarantees.

## M2-E4 — Live filename previews and format controls

Bulk Rename has an editable, empty-at-startup format field, three
built-in presets, a categorized Insert Token menu for all 20 supported token
types, and a scrollable read-only Format Reference. Edits, preset choices, and
token insertion share a 300 ms debounced preview path. The expression remains
session-only and is not written to configuration. Profiles remain disabled.

The preview integration reuses the existing single-worker evaluation service,
its replaceable pending request, immutable ordered collection snapshot, and
directory-count cache. It listens for finalized collection changes, rejects
stale request or snapshot results, and renders by stable entry ID in chunks of
96. Active imports invalidate prior previews and defer evaluation until
finalization. Progress is passed through a bounded queue and coalesced on the Tk
thread. Selection changes do not request evaluation. Switching away from Bulk
Rename clears its proposal cells in the shared table; a current result is
restored on return without reevaluation. Physical count tokens use the existing
nonrecursive metadata provider, and Refresh Preview forces a new observation.

Parser errors show one inline format diagnostic and leave all rows neutral with
Invalid format status. File-specific token, metadata, and validation failures
highlight only affected rows and expose read-only Details. Any such failure
invalidates the complete rename batch, even when other rows have valid previews.
Exact case-sensitive filename equality determines Unchanged. Process,
Deduplicate, and Repack remain disabled. Preview evaluation reads no file
contents and performs no filesystem mutation.

Automated GUI-worker coverage exercises format controls and parser-valid token
templates, the reference text and representative engine examples, finalized
imports, rapid typing and request debouncing, selection-only and column changes,
numbering and effective-order changes, cumulative imports and removal,
tab restoration, parser/token/validation/metadata failures and recovery,
explicit forced metadata refresh, external count changes, source-content
preservation, and shutdown while a metadata call is stalled. The isolated Tk
worker runs inside the repository verification process; it is not a manual
visual acceptance test.

Synthetic preview measurements used Windows 11 build 26300, Python 3.13.17,
and an Intel Core i5-10300H. The app window was withdrawn while the Tk event
loop and Treeview were measured. Collection paths were synthetic; ten real
temporary parent directories each contained one marker file for physical-count
workloads. The first-row measurement records when a current filename was
written to the Treeview; it is not an on-screen paint measurement. Values are
seconds converted to milliseconds. The 10,000-entry count-token run reused ten
cached directory observations from the preceding 1,000-entry workload.

| Entries | Expression | Edit to submit | Service | Edit to first row | Render | Total | Enumerations / cache hits | Largest heartbeat gap |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | `<Name>` | 367.52 | 32.09 | 405.50 | 54.27 | 459.77 | 0 / 0 | 33.95 |
| 1,000 | `<Name>_<IncNr>` | 368.45 | 61.63 | 434.59 | 53.89 | 488.48 | 0 / 0 | 44.24 |
| 1,000 | `<SubDirName>_<IncNrDir>` | 361.11 | 44.51 | 411.85 | 55.00 | 466.85 | 0 / 0 | 47.30 |
| 1,000 | `<NumFiles>_<NumDirs>_<Name>` | 363.83 | 47.74 | 416.13 | 53.67 | 469.80 | 10 / 0 | 33.59 |
| 10,000 | `<Name>` | 868.93 | 328.38 | 1,205.93 | 819.25 | 2,025.18 | 0 / 0 | 216.41 |
| 10,000 | `<Name>_<IncNr>` | 888.32 | 380.75 | 1,278.23 | 825.80 | 2,104.03 | 0 / 0 | 287.35 |
| 10,000 | `<SubDirName>_<IncNrDir>` | 971.42 | 431.97 | 1,414.60 | 872.50 | 2,287.11 | 0 / 0 | 208.84 |
| 10,000 | `<NumFiles>_<NumDirs>_<Name>` | 919.50 | 451.96 | 1,380.96 | 1,076.51 | 2,457.47 | 0 / 10 | 107.75 |

The long 10,000-row clear and render passes showed that large Treeview updates
can delay the event loop; the largest measured heartbeat gap was 287.35 ms.
These hidden-window measurements do not establish visual latency or interactive
responsiveness. They prompted the M2-E5 optimization recorded below. No
larger-than-10,000 workload was measured.

The earlier automated review could not include interactive Windows testing
because desktop inspection was unavailable. A separate test report records
17/17 passing M2-E4 manual checks. The local automated run did not repeat
those checks or verify the M2-E5 changes visually.

## M2-E5 — GUI Acceptance, Performance Optimization and M2 Readiness Review

M2-E5 is complete. The optimization retains one shared
collection and stable Treeview row IDs. A collection-position index avoids
scanning all rows for selection order and movement state. Revision-based preview
currency checks avoid copying a full collection snapshot for routine GUI checks.
Sorting, import finalization, preview rendering and invalidation update only
affected Treeview cells; repeated preview clears and unchanged selection
restoration are skipped. Discovery queue and worker settings were not changed.

Bulk Rename uses **Valid preview** for an individually valid filename result.
This label does not establish destination availability, collision safety,
current source identity, or execution readiness. The Refresh Preview help text
explains that it recalculates filenames and required directory counts for the
existing collection without rescanning folders or changing membership. Forced
refresh continues to bypass the directory-count cache.

### Performance environment and measurements

Measurements ran on Windows 11 Home build 26300, Python 3.13.17 x64, an Intel
Core i5-10300H, and 15.87 GiB installed RAM (about 4.89 GiB available before
the runs). The synthetic discovery fixture was on C:, a fixed NTFS volume. GUI
measurements ran with the Tk window withdrawn, the Bulk Rename mode active, and
synthetic in-memory collection paths. Although the application requests a
1000×680 initial window, the automated runner reported a 200×200 geometry after
virtual-screen clamping. These results describe Treeview operations and event
loop callbacks, not visible paint time or normal-sized on-screen interaction.

The 10,000-entry preview workload is comparable to the earlier M2-E4 run. Times
are milliseconds; the 300 ms debounce is included in Edit to submit. Service
time is measured separately. The count-token expression reused ten cached
physical-directory observations in the earlier and current runs.

| Expression | Edit to submit, before → after | Edit to first row, before → after | Render, before → after | Total, before → after | Max heartbeat, before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| `<Name>` | 868.93 → 576.97 | 1,205.93 → 925.23 | 819.25 → 262.46 | 2,025.18 → 1,187.68 | 216.41 → 198.89 |
| `<Name>_<IncNr>` | 888.32 → 582.77 | 1,278.23 → 970.09 | 825.80 → 294.58 | 2,104.03 → 1,264.67 | 287.35 → 211.11 |
| `<SubDirName>_<IncNrDir>` | 971.42 → 593.78 | 1,414.60 → 1,004.73 | 872.50 → 260.23 | 2,287.11 → 1,264.95 | 208.84 → 288.69 |
| `<NumFiles>_<NumDirs>_<Name>` | 919.50 → 582.74 | 1,380.96 → 996.50 | 1,076.51 → 254.90 | 2,457.47 → 1,251.40 | 107.75 → 103.45 |

Total preview time fell in these runs, but the maximum heartbeat gap did not
improve for every expression; the SubDirName/IncNrDir run observed 288.69 ms.
Large-list stalls remain and these measurements are not visual or CI thresholds.

A separate 50,000-entry in-memory collection run used a current `<Name>`
preview before sort, movement and removal. Earlier M2-E5 baseline values and
the final local run were:

| Operation | Before ms / max heartbeat ms | After ms / max heartbeat ms |
| --- | ---: | ---: |
| Sort 50,000 entries | 3,829 / 411 | 2,614 / 243 |
| Move 10 rows to top | 3,142 / 267 | 1,771 / 205 |
| Remove 10% of rows | 2,867 / 221 | 1,643 / 249 |
| Clear 45,000 rows | 123 / 122 | 111 / 111 |

The earlier and final collection runs used the same collection scale and action
sizes, but preview state varied; treat these operation deltas as directional.

The final run did not uniformly improve event-loop gaps: removing 10% of rows
was about 43% faster overall but its maximum heartbeat gap rose to 249 ms. A
separate selection-summary update for ten selected rows measured 22 ms. At
50,000 rows, an uninstrumented process used about 197.30 MiB working set and
peak working set, versus a 40.59 MiB empty-window working set. The earlier
baseline was about 193.45 MiB working set and 196.4 MiB peak; the added indexes
therefore cost roughly 4 MiB at this size. No 100,000-row run was performed.

### Progressive import and cancellation

The import benchmark used 12,000 empty `.txt` files in ten immediate
subdirectories of an isolated Windows temporary directory. Add Folder and the
read-only benchmark preserved the fixture contents.

On the final import run, all 12,000 entries were accepted. The first 32 rows
were visible after 74 ms while traversal was still active. The producer used
one worker, a 128-record queue with peak occupancy 128, and result batches of
64; the Tk consumer processes at most 32 results per tick within its existing
approximately 8 ms budget. Measured producer traversal was 17.81 s, queue drain
to order preparation 0.18 s, immutable-order preparation 0.30 s, and final
Treeview application about 3.89 s. Total controller time was 22.23 s. The
heartbeat median was 16.24 ms and maximum 335.50 ms. Queue backpressure remains
intentional; full queue occupancy did not prompt extra workers.

A focused cancel-and-retry run canceled after 64 new entries were accepted and
65 rows were visible including the earlier sentinel. Rollback returned to one
row and restored its selection; cancel-to-idle was 169.56 ms, including
rollback. The discovery session measured 47.77 ms of cancellation latency.
A later one-file import completed successfully in 167.38 ms. Synthetic source contents
were unchanged. The automated controller suite also covers incomplete-warning
persistence, rollback order and selection, and a subsequent import. A GUI worker
test closes the application during active discovery and checks that rollback
finishes before shutdown without Tk callback errors. A separate preview worker
test closes while metadata evaluation is stalled. These controlled checks do
not establish immediate cancellation during a blocked operating-system call.

### GUI, safety and readiness review

Automated tests cover the prior M2-E3 regressions for multi-row drag, resized
filename columns across refresh/tab/restart, and one Columns dialog; they also
cover selection, failed/canceled drops, sorting and preference persistence,
geometry clamping, preview invalidation, forced metadata refresh, stale result
rejection, and session-only filename expressions. Geometry and preference tests
are scripted checks. Physical multi-monitor and DPI checks, minimum-size
usability, visible scrolling, and visual Light/Dark comparison were not
performed. Interactive Windows testing was unavailable in the recorded
environment. Single-instance tests cover orderly release and reacquisition and
independent competing processes; a second GUI launch after shutdown was not
manually exercised.

The safety review found no M2 processing operation enabled. Import, cancellation,
collection ordering/removal, preview evaluation and directory-count refresh
remain non-destructive; synthetic source content was preserved. Open File
remains an explicit action guarded by a filename-extension denylist, which
cannot identify every executable or launchable file type. That limitation
requires review before any future launch-related workflow.

M2 exposes ordered collection snapshots, stable entry IDs, original/current
source paths, per-file import-root context, filesystem identity observations,
folder-root records, incomplete-import diagnostics, revision tracking, current
evaluation results, structured file diagnostics, forced count refresh,
candidate comparison, and collection-change notifications. These are inputs to
M3 destination planning and preflight. Counter remains deferred.

### M2-E5 verification

On Windows 11 Home build 26300 with Python 3.13.17, the focused application,
collection, discovery, import, filename, instance, and preference suites passed
398 tests. The isolated filename-preview worker passed 5 tests and the isolated
collection-controls worker passed 9 tests. The full repository suite passed
413 tests with no skips. Ruff, `compileall -q src tests`, and `git diff --check`
passed locally during M2-E5 development.

The November 25, 2026 test report records 21/21 passing manual checks and
successful Windows CI after publication of
`22c3f96512cfa6251f872e94c5f5d4c6032ae302`. These results are specific to M2-E5.
Physical multi-monitor and DPI-change verification remains outstanding.

## M3-A — Read-only destination planning

The standalone planner consumes finalized snapshots and current filename
evaluations. It uses the immediate source parent for Bulk Rename and the
first-established import root for Single Folder. Immutable plans retain
evaluation identity, options, observations, diagnostics, and dependency
groups. The service recognizes no-ops, case-only renames, competing targets,
unrelated occupants, chains, swaps, and cycles. Collision-only subset
replanning propagates dependency exclusions and observes the remaining
destinations again with the original reviewed names.

This planner established the contract used by execution preflight. At M3-A,
user confirmation, incomplete-import acknowledgment, execution-time checks,
and transaction and recovery safeguards were still planned. The GUI displayed
filename previews with Process, Deduplicate, and Repack disabled.
[Architecture](ARCHITECTURE.md#read-only-destination-planning)
[File safety](FILE_SAFETY.md#destination-planning-observations)

The M3-A commit `e1b651302f1037e07472120a13fca5445dda5f50` was pushed and
passed Windows CI, as recorded at the M3-B checkpoint. M3-A's historical
local repository suite passed 447 tests.

The planning benchmark used Windows 11 build 26300, Python 3.13.17 x64, and
an Intel Core i5-10300H. It planned independent renames to vacant names in one
temporary directory from precomputed collection and evaluation results.
Timings exclude fixture setup and filename evaluation.

| Entries | Simulated observations | Native observations | Endpoint observations per run | Native literal lookups |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.085 s | 0.337 s | 2,000 | 2,006 |
| 10,000 | 0.870 s | 3.316 s | 20,000 | 20,006 |
| 50,000 | 4.463 s | 17.279 s | 100,000 | 100,006 |

The six extra literal lookups checked shared ancestors. The native runs used
volume and directory-case metadata queries and performed no directory
enumerations or content reads. The timings describe this fixture and machine.

On the same Windows environment, the focused planner suite passed 34 tests
and the full repository suite passed 447 tests, both with zero skips.
Standalone GUI workers passed 5 filename-preview tests and 9
collection-controls tests. Ruff and compileall passed. Native planner
fixtures covered hard links, junctions, case-only naming, distinct directory
spellings, and unchanged file contents, identities, and directory membership.
Permission failures and constrained component limits used fault injection.

## M3-B — Execution preflight

Preflight independently checks a reviewed plan, including a collision-only
subset, against source and parent identity baselines, refreshed filenames,
and current destinations and dependencies. A new candidate or destination
requires review. A newly blocked intended row blocks the whole intended set.
The full finalized collection is retained for filename evaluation and import
restrictions. The standalone worker supports cancellation and supersession
during read-only preparation.

At M3-B, durable journaling, the modifying-job boundary, user confirmation,
incomplete-import acknowledgment, and execution were still planned. The GUI
showed filename previews with the modifying controls disabled.
[Architecture](ARCHITECTURE.md#execution-preflight)
[File safety](FILE_SAFETY.md#preflight-identity-and-safety)

The native benchmark ran on Windows 11 build 26300 and Python 3.13.17 x64.
It used independent renames with `<Name>_<NumFiles>` in one temporary
directory. Timings start after review capture and include the forced count
refresh and both source observation passes.

| Entries | Total | Evaluation and refresh | Source observations | Directory observations | Destination observations | Enumerations |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.939 s | 0.038 s | 2,000 | 14 | 1,000 | 1 |
| 10,000 | 9.328 s | 0.392 s | 20,000 | 14 | 10,000 | 1 |
| 50,000 | 61.543 s | 2.340 s | 100,000 | 14 | 50,000 | 1 |

The directory count includes shared ancestors queried in both passes.
Cancellation requested at the 128-source progress checkpoint returned in
0.051 ms, 0.384 ms, and 6.536 ms, respectively. That measures a cooperative
checkpoint after a query returned.

The focused preflight suite passed 43 tests and related planning, evaluation,
discovery, and collection suites passed 141. The final repository run passed
490 tests with zero failures or skips. Standalone checks passed the GUI smoke
test and 9 collection-controls and 5 filename-preview worker tests. Two
earlier full runs each failed one GUI test because a discovery fixture
released itself before a shutdown assertion. The fixtures now wait for their
explicit release events. Ruff, compileall, and both Git whitespace checks
passed.

The M3-B commit `897c3f7dd12823cda9b9056868a6f689a09ed237` was pushed and
passed Windows CI, as recorded at the M3-C checkpoint.

## M3-C — Transaction infrastructure

Versioned journals persist the exact intended scope, native Windows identity
observations, entry stages, outcomes, and verified finalization evidence.
The journal store uses portable journals with a LocalAppData fallback and
an independent LocalAppData recovery locator. A failed required write stops
the pinned journal session. Read-only recovery discovery preserves and reports
interrupted, damaged, unavailable, and cleanup-pending records.

The application-level coordinator provides one job slot, cancelable
preparation, and a non-cancelable modifying phase gated by a registered
journal and an in-progress checkpoint. The named mutex continues to guard
the process. M3-D added operation-specific checkpoints and verification.
Startup notification, staging inspection, overlap protection, and changes to
the disabled GUI controls were outside M3-C.

On Windows with Python 3.13.17, the focused transaction suite passed 28
tests and the full suite passed 518, with zero failures and skips. Fault
injection covered initial writes, publication, registration, checkpoint
failures, and cleanup. Native fixtures covered journal publication and
retirement, relocation, a redirected journal directory, and identity
round-tripping from preflight. Ruff, compileall, and both Git whitespace
checks passed.

The M3-C commit `04dbb1fde3d8e62c54d06eafa9a71d8190de05d2` was pushed and
passed Windows CI, as recorded at the M3-D checkpoint.

## M3-D — Safe rename executor

The standalone executor runs an authorized, current rename scope against
its reviewed destinations. It reuses planner order, preflight observations,
the modifying-job slot, and the pinned journal. Same-volume moves use
source and destination-directory handles and Windows no-replace semantics.
Chains run in vacating order. Case-only changes, swaps, and cycles use a
single journaled sibling stage per dependency group.

Each move is checked and recorded before and after the filesystem action.
The executor preserves verified completed moves and leaves staged originals
and their journals available for inspection after failure. It verifies
every outcome and stage vacancy before retiring records. The executor
restores the original creation time if NTFS name tunneling changes it.

This checkpoint covered standalone rename execution. Repacker execution,
recovery workflows, overlap protection, and desktop integration were still
planned. [Architecture](ARCHITECTURE.md#standalone-rename-execution)
[File safety](FILE_SAFETY.md#rename-execution-safety)

Native Windows fixtures verified independent roots on two physical volumes.
The 100-file independent-rename run took 4.475 seconds. A separate 250-file
run took 15.291 seconds and measured pre-move journal records of
407,012–407,759 bytes. Both measurements exclude preflight and include
journal preparation, before- and after-move checkpoints, and final
verification. Each required checkpoint still publishes the entire record,
which adds persistence cost as the batch grows.

On Windows with Python 3.13.17, 37 executor tests, 105 related regression
tests, and the full 555-test suite passed with zero failures and skips.
Ruff, compileall, and both Git whitespace checks passed. The first executor
run exposed NTFS creation-time changes in a chain and a cycle. The native
tests passed after creation-time preservation was added.

The M3-D commit `c0129f2d1a2579c51d09c152ceb94c9fd53e69e8` was pushed to
`main`. [Windows CI run #30](https://github.com/hectordoesgorug/TidyFiles/actions/runs/45608078017)
passed lint and tests for that commit.

## M3-D1 and M3-D2 — Journal performance

The M3-D1 profile found that building, validating, and encoding journal
records took 158.89 of 190.46 seconds at 1,000 files. A routine checkpoint
usually updated one entry, but the codec rebuilt and validated every entry.

Routine in-progress checkpoints now reuse unchanged entries' validated JSON
representations from the last successful publication. The session preserves
the ordered scope, and the shared codec validates changed entries and
record-wide constraints. State transitions and disk reads use full
validation. Each move still requires durable before- and after-move
checkpoints. The optimization preserves the version 1 format, portable-first
placement, recovery locator, exact-byte journal checks, synchronized atomic
publication, and failure and retirement behavior.

Both measurements used three instrumented independent-rename runs per batch
size on Windows 11 with Python 3.13.17 x64. Source files, journals, and locator
fixtures used the same local NTFS NVMe volume. Execution timings exclude
preflight and fixture setup.

| Files | D1 execution median | D2 median (range) | D2 files/s | Execution time saved | Record building, validation, and encoding (D1 to D2) |
|---:|---:|---:|---:|---:|---:|
| 100 | 3.62 s | 2.56 s (2.54–2.58) | 39.12 | 29.5% | 1.57 s to 0.33 s |
| 500 | 52.63 s | 19.13 s (18.75–20.64) | 26.14 | 63.7% | 38.65 s to 6.71 s |
| 1,000 | 190.46 s | 59.32 s (58.23–59.69) | 16.86 | 68.9% | 158.89 s to 28.03 s |

At 1,000 files, full JSON encoding took 26.10 seconds and journal and locator
reads and durable writes took 16.00 seconds. Each 1,000-file run performed
2,004 journal reads totaling 3.264 GB and 2,003 journal writes totaling
3.261 GB. Counts and logical byte totals matched D1 at each size. Whole
snapshots still grow with batch size, so cumulative encoding and I/O grow
faster than the number of files.

The D2 benchmarks verified exact destination names, contents, identities,
creation and last-write timestamps, the expected checkpoint, synchronization
and publication counts, and successful journal retirement. The focused
journal and executor tests passed all 78 cases. The full suite passed 568
tests with zero failures and skips. Ruff, compileall, and both Git whitespace
checks passed. The timing results cover independent local renames and do not
measure power-loss behavior or other storage layouts.

The M3-D2 commit `040b7b4fb8e454051713ac6bc104690a2f5dc580` was pushed to
`main`. [Windows CI run #31](https://github.com/hectordoesgorug/TidyFiles/actions/runs/45722683231)
passed for that commit.

## M3-E — Managed Trash

The standalone Trash service accepts an explicitly authorized set of
sources with current Windows identity evidence. It allocates unique
timestamped batches under the sole portable Trash root and preserves
original basenames when possible. Discovery and native processing exclude
that managed path.

Same-volume transfers preserve the original object through guarded native
rename. Cross-volume transfers check capacity, exclusively create and
synchronize the copy, then verify contents and required metadata. A
registered `TRASH` journal records the copy identity and digest before
handle-bound source removal. The first failure stops the batch. Recovery
discovery preserves unresolved copy evidence, and terminal journals retire
only after the complete scope is verified.

Explorer provides manual retrieval. Startup recovery and Trash cleanup,
desktop activation, and duplicate and Purge eligibility remained outside
the transfer service.

Local Windows verification used Python 3.13.17 and two distinct NTFS
volumes for native cross-volume tests. The 24 Trash cases and the combined
135-case Trash, journal, rename, and discovery run passed. The full suite
passed 592 tests with zero failures and skips. Ruff, compileall, and both
Git whitespace checks passed. Fault injection covered space, copy, source
removal, and journal publication failures. Physical power-loss behavior
and other filesystem types remain unverified.

The M3-E implementation is commit
`587c03a6340fba5db561d94c39cafcad7f0fa93b`, pushed to `main`. Windows CI
run #32 passed for that checkpoint.

## M3-F — Recovery and cleanup

`JournalStore.inspect_recovery()` reports current no-follow observations
alongside recorded transaction expectations. Cross-volume Trash copies are
matched to their recorded copy identity rather than the original source.
`RecoveryGuard` is used by rename and Trash preparation and execution; it blocks
overlapping unresolved paths or identities while allowing unrelated paths when
recovery discovery is complete.

Temporary artifact cleanup accepts only a successful, journal-recorded
temporary path with its creation-time identity retained by the active job.
The native remover deletes one file or a verified empty directory by handle,
without recursion. Journal finalization now checks that every recorded staging
or temporary artifact path is actually absent before it retires the journal.
It does not delete staged originals.

Auto-clean requires the independent setting to be enabled, complete successful
primary processing, no partial or unresolved entries, complete folder
discovery, and explicit Add Folder roots from the active snapshot. It removes
only case-insensitive exact matches for `Thumbs.db`, `.DS_Store`, and
`desktop.ini`, plus empty descendant directories. It preserves roots, unrelated
files, managed and protected system paths, links, and unresolved recovery
dependencies. Callers must pass completed operation output paths; those paths
remain protected even when they match the allowlist. Manual and automatic
Trash clearing share an inspection service. Deletion is limited to eligible
items in recognized batches under the managed Trash directory. Files are
deleted individually and empty directories deepest first. Unrecognized
content, unresolved recovery dependencies, links, and failed entries remain.

The two cleanup settings remain independent and default off. Cleanup errors
are returned separately from primary-operation results. Manual Clear Trash
requires explicit authorization, while Auto-Clear Trash requires a normal exit
and an idle coordinator. At the M3-F checkpoint, GUI confirmation, startup
recovery dialog, Explorer action, and normal-exit invocation remained for
M3-G.

M3-G passes successful output paths with the pre-operation snapshot when it
invokes Auto-clean. This protects a renamed output whose name matches an
allowlisted clutter name.

Focused M3-F verification on the Windows Python 3.13.17 environment ran
`pytest tests/test_recovery.py tests/test_cleanup.py tests/test_config.py
tests/test_transaction_journal.py tests/test_rename_executor.py
tests/test_managed_trash.py -q`: 162 passed, zero skipped. The final complete
suite reported 627 passed, zero skipped. One preceding full run had a transient
timeout in the existing isolated Tk preview test (626 passed, 1 failed); that
test passed when rerun alone, and the complete rerun passed. No assertions were
changed. `ruff check .`, `compileall -q src tests`, `git diff --check`, and
`git diff --cached --check` also passed. The virtual-environment launcher
initially received an access-denied error from its configured base
interpreter. The checks ran in the same Python 3.13.17 environment once the
interpreter was accessible. M3-G GUI integration and Trash deletion through
the desktop interface were outside these checks.

### M3-F1 ? Managed Trash batch clearing

Clear scopes deletion to recognized batches under the dedicated application
Trash directory. It accepts timestamp-and-UUID batches and legacy timestamp batches. It deletes
eligible files through identity-bound handles and removes empty directories
deepest first. Unknown root entries, unresolved recovery dependencies, links,
and failed or unverifiable items remain. The service reserves the existing
cleanup job slot, requires explicit manual authorization, and gates automatic
clearing on normal exit, the independent default-off setting, and an idle
coordinator. GUI confirmation and normal-exit wiring remain M3-G work.

Verification used Windows Python 3.13.17. The focused cleanup, recovery,
managed Trash, rename executor, transaction journal, and configuration tests
passed: 164 passed, zero skipped. The full suite passed 629 tests, zero skipped.
Ruff, `compileall -q src tests`, `git diff --check`, and
`git diff --cached --check` passed. The tests used isolated temporary fixtures;
no real Trash contents were cleared. This records verification at the M3-F1
checkpoint before M3-G GUI confirmation and normal-exit integration.

### M3-G — GUI execution integration

Bulk Rename Process now consumes the current filename evaluation and finalized
collection snapshot. The live filename preview is the review interface for an
ordinary conflict-free operation: clicking Process authorizes the displayed
scope, and an unchanged passing preflight proceeds directly to journaled
execution. Collision-only subsets and changed plans require review. A confirmed
collision-only subset keeps the reviewed candidates and retains excluded or
failed entries with diagnostics. Incomplete imports require explicit
acknowledgment. Processing runs outside Tk; preparation can be canceled, active
modification cannot, and normal close waits for filesystem changes to finish.

Startup displays read-only unresolved-transaction details and recorded paths,
stages, and Explorer access. Auto-clean runs only after complete success with
the original collection snapshot and successful output paths. Manual Clear
Trash requires confirmation; Auto-Clear Trash runs only on enabled normal exit.
Deduplicate and Repack remain disabled.

The M3-F1 publication record lists commit
`fc9393934bd0462c6bddfbb45823a87ea16e1e5d` on `main` and a passing Windows CI
run #34.

Verification used Windows Python 3.13.17. The focused GUI, collection,
destination-planning, preflight, and rename-executor run passed 150 tests. The
complete suite passed 640 tests with zero skips. `ruff check .`,
`compileall -q src tests`, `git diff --check`, and `git diff --cached --check`
passed. Two earlier full-suite attempts timed out in the existing physical
directory-count preview worker; its isolated rerun passed, and the final full
suite passed. GUI tests used temporary source, journal, and configuration
fixtures; no production Trash was cleared. Visible hardware and DPI acceptance
was not repeated.

### M3-G1 — Simplify processing workflow

An ordinary conflict-free plan proceeds from Process to background preflight
and directly to execution when the reviewed scope remains unchanged. Collision
subsets and changes detected by preflight still require review; incomplete
imports still require acknowledgment.

Verification on Windows Python 3.13.17: the focused GUI workflow run passed 7
tests, and the complete suite passed 640 tests with zero skips. Ruff, compileall,
and both Git whitespace checks passed. The full suite took 199.32 seconds.

### M3-G2 ? Desktop controls and journal retry

The collection movement controls retain fixed grid columns during progressive
updates. The Process button now uses theme-aware enabled and disabled colors,
and its existing eligibility rules are unchanged. Processing status reports
completed files and elapsed time, then estimates remaining time after enough
measured progress. Failure dialogs report aggregate counts and the operation
error without listing all unprocessed paths. Missing or empty managed Trash
shows an empty-state message without creating the Trash directory. Settings
continues to open after switching themes in the automated GUI regression test.

Journal checkpoint publication retries Windows access-denied and sharing-
violation errors up to twice, checking the previous durable journal between
attempts. Persistent failures still stop modification and retain the last
durable checkpoint. A synthetic 1,200-file Windows run injected one access-
denied error after 142 successful entries and completed on retry.

The retained interrupted-run journal was inspected read-only and left
unchanged. It records 142 installed entries and 1,058 prepared entries without
a persisted error detail. The corresponding temporary source directory was
reported deleted after the test. The precise filesystem operation that
returned the historical access-denied error remains unknown.
Automated verification does not replace visible Light/Dark mode review or
physical layout and DPI acceptance.

### M3-G3 — Recovery record dismissal and Settings visibility

The recovery interface allows explicit selection and confirmation before
removing journal records and their locator entries. It preserves recorded file
paths and refreshes recovery inspection after clearing. Recovery clearing is
unavailable while processing is active. Settings windows are explicitly
deiconified, raised, and focused when opened or reused. A delayed visibility
restore handles CustomTkinter's temporary Windows titlebar withdrawal.

Verification on Windows Python 3.13.17: the focused recovery and Settings run
passed 7 tests; the complete suite passed 656 tests with zero skips. Ruff,
compileall, and both Git whitespace checks passed. The retained journal's size,
timestamp, and SHA-256 matched their pre-test values.

### M3-G4 — Settings widget lifecycle and Auto-Clear exit behavior

Settings widget references are cleared when their dialog is destroyed, and
processing controls update the Auto-Clear switch only while it exists. Auto-
Clear Trash silently handles a missing or empty Trash directory and successful
clearing; it warns when an error occurs or protected, skipped, or failed content
remains. Normal exit does not create a Trash directory. Manual Clear Trash
continues to show its empty-state message. On Windows Python 3.13.17, the
focused Settings, exit-cleanup, and manual empty-Trash regressions passed 4
tests; the full suite passed 657 tests with zero skips. Ruff, compileall, and
both Git whitespace checks passed. Tests used isolated temporary fixtures.

### M3-G5 — Preview completion status race

The intermittent timeout was caused by a late queued progress update replacing
the completed preview status after its current result and rows had already been
rendered. Metadata refresh and evaluation had completed; the request was not
stuck. The GUI now ignores progress updates for a request once its result is
rendering or rendered. A regression injects a late update and verifies that the
completed status remains visible. On Windows Python 3.13.17, the isolated Tk
preview worker passed three separate runs and the full suite passed 657 tests
with zero skips. Ruff, compileall, and both Git whitespace checks passed.

## Pre-M4 audit and corrections

The pre-M4 audit found that manual Trash clear could expand the confirmed scope,
could not clear recognized empty batches, and that an import rollback rendering
failure could leave the controller busy. Four GUI tests also relied on a
transient preflight field. Corrections restricted clearing to the confirmed
scope, covered empty batches, recovered from rendering failures, and updated
the tests. On Windows with Python 3.13.17, the full suite passed 668 tests
with zero failures or skips.
The focused suite passed 28 tests, and the four revised GUI tests each passed
two additional isolated runs. Ruff, compileall, and both Git whitespace checks
passed. The publication record lists successful Windows CI for
[`01f8fd372e34aa3095586c0aa300143bb78b3a07`](https://github.com/hectordoesgorug/TidyFiles/commit/01f8fd372e34aa3095586c0aa300143bb78b3a07)
on `main`. Manual Trash testing was deferred until Deduplicate and Purge
became operational in M4.

PRE-M4-C corrected the native error helper's return type, accumulated Trash sizes
after establishing metadata availability, and clarified import worker and
preflight types. It removed redundant state, shared sort preference
validation, updated current-state documentation, and corrected cancellation
reporting during import-order preparation. Sorting reuses each entry's natural
filename and path keys within the sort. The Pylance logs
confirmed the workspace's Python 3.13.17 virtual environment. The live VS Code
Problems panel was unavailable, so editor diagnostics remain unverified.
Local Windows verification on Python 3.13.17 passed 187 focused tests and all
671 tests in the full suite, with zero failures or skips. Ruff, compileall, and
both Git whitespace checks passed.

PRE-M4-D corrected source-level typing issues based on a saved VS Code
Problems inventory. The GUI factory exposes the application's CTk attributes
through a concrete root type. Filename evaluation, filesystem inspection,
native Trash, journal decoding, and test fixtures now establish required values
before use. The workspace still uses Basic type checking with the Python
3.13.17 virtual environment. The live Problems panel was unavailable. The
reported subtotal of 137 occurrences across 19 files remains the baseline
for editor verification, which is pending.
Local Windows verification passed 456 focused tests and all 671 tests in the
full suite, with zero failures or skips. The 1,200-file test was selected in
the full suite. A follow-up run of all 47 journal tests passed after the final
test-only assertions. Ruff, compileall, and both Git whitespace checks passed.

Recovery inspection per cleanup candidate and large Tk review and
completion updates remain deferred. Any cleanup optimization must preserve
the current recovery checks. Profile the Tk paths before changing rendering.

## M4-A — Exact duplicate detection engine

The read-only engine analyzes the complete finalized collection snapshot and
reports confirmed groups, analyzed entries, file failures, cancellation, and
progress without changing the collection or source files. Size filtering,
xxHash64 and xxHash128, bounded byte comparison, and session-scoped evidence
support cumulative imports and keeper selection in current effective order.
At M4-A, Duplicate Finder and Deduplicate integration still needed
current-result checks and independent validation before transfer. Hard-linked
paths remained distinct, with transfer eligibility still undecided.

The focused suite covers both algorithms, forced hash collisions, worker and
collection ordering, cache invalidation, removals, inaccessible and changing
sources, zero-byte files, cancellation, bounded reads, and file preservation.
On November 27, 2026, Python 3.13.17 on Windows passed 26 engine tests, 120
collection, sorting, discovery, import, and preflight regression tests, and all
697 tests in the full suite. There were no failures, skips, or deselections.
Ruff, compileall, and Git whitespace checks passed.

In an instrumented local run with 12 shared-size files and 24 unique-size files,
only 12 files were hashed. Four workers returned the same groups and keepers
as one worker, with at most four outstanding tasks. Four-worker cold runs took
0.241 s for 12 MiB of hash input and 0.306 s for 96 MiB, with traced Python
allocation peaks of 5.31 and 8.19 MiB. Reordering took 0.120 s with no content
reads. Adding four matching files took 0.219 s and hashed only those four new
files. Cancellation after the first content read submitted four of 16 possible
hash tasks and returned no groups. These measurements are local observations.

## M4-B — Exact duplicate exclusions and Deduplicate

The revised workflow supersedes earlier exact-group review plans. The import
controller runs Duplicate Checker against the cumulative processing collection
before finalizing an enabled import. Redundant entries remain in the session's
path index and appear in the flat Duplicate Finder view. They are excluded
from processing, numbering, and active totals as soon as the import commits.
OK closes Files Excluded and leaves the files on disk. Deduplicate authorizes
the managed Trash transfer without a second confirmation.

Exact duplicate analysis treats distinct hard-linked paths as ordinary duplicates.
Deduplicate checks both paths and confirms their bytes again. Existing Trash
execution provides collision protection, verified cross-volume transfer,
journaling, and recovery. Failed transfers retain their exclusion records.
An exclusion remains visible after its keeper leaves the collection, and its
transfer is blocked. A later import can update an exclusion's keeper when its
existing keeper is confirmed as redundant. Changes to Duplicate Checker
settings apply on the next import, and Clear All ends the exclusion list.

Local verification on Windows with Python 3.13.17 passed all 716 tests with
zero failures or skips. Focused coverage included cancellation, numbering,
hash collisions, and native same-volume and cross-volume Trash transfers.
Ruff, compileall, and Git whitespace checks passed.

The November 27, 2026 manual test report records 19 of 20 passing checks.
All functional checks passed, including deferred manual Trash testing.
The remaining finding was the extra OK click after Deduplicate. Verification,
Purge, perceptual similarity, and repacking were planned for later milestones.

### M4-B1 — Deduplicate completion

Deduplicate closes Files Excluded on authorization and reports progress and
results in the main window. The same status and log reporting applies to
the Duplicate Finder action. Failed transfers remain visible in the
exclusion list, with available failure details in the status area and log.

Six filename evaluator diagnostics reproduced in the live VS Code editor and
cleared after restarting Pylance. The existing dataclass constructors and
`dataclasses.replace` passed runtime inspection. The evaluator and integration
source declarations remain unchanged. Six test files now narrow optional
fixtures and the validation-error subtype explicitly. The live Problems panel
showed zero diagnostics with the affected files open under Basic checking.

Local verification on Windows with Python 3.13.17 passed all 717 tests with
zero failures or skips. The GUI regression covers progress, operation locks,
successful and failed transfers, partial success, and the return to the
Treeview without a completion popup. Ruff, compileall, and Git whitespace
checks passed. Manual testing of the revised interaction was pending at M4-B1.

## M4-C — Perceptual analysis and portable media tools

Perceptual analysis samples five positions relative to video duration.
FFmpeg and FFprobe resolve from the portable application directory. Settings exposes
import staging directories are ignored by Git and excluded from future
distribution.

In one disposable batch of 16 images and four MPEG-4 clips, four hash workers
took 0.958 seconds on the first analysis and 0.012 seconds when reusing current
evidence. All 20 files were analyzed on both runs. The real-media tests used
Gyan's 9.1 Essentials versions of FFmpeg and FFprobe, including a one-frame
clip and videos up to 12 seconds. Subprocess simulation covers invalid
duration data and missing frames. Real codec coverage is limited to those
fixtures, and image cancellation is cooperative around the decoder call.

Local Windows checks on Python 3.13.17 passed all 757 default tests. The
focused runs passed 39 media and perceptual tests, eight opt-in real-media
tests, 103 existing regressions, and the Settings GUI case. The full rerun
passed the import cancellation regression after redundant control redraws
were removed. Ruff, compileall, and Git whitespace checks passed.

## M4-D — Probable duplicate review and media metadata

When both duplicate settings are enabled, import analyzes eligible images and
videos after exact exclusions are settled. Process stays disabled while a
required stage or manual review is active. Probable review starts with no
selections and offers Auto-select, Select All, Select None, Delete Selected,
and Skip. A selected path leaves processing even if the managed Trash transfer
fails. Image resolution and FFprobe-derived video resolution and media length
appear as background observations arrive.

In a disposable copy of the test dataset, 71 media candidates reached
perceptual analysis. Three exact exclusions affected other files. Three damaged
images and one broken video could not be hashed. The configured 70%, 80%, 90%,
and 100% thresholds produced 15, 9, 5, and 4 groups respectively. The four
edited-photo fixtures each had a 100% perceptual match with a different
source image and appeared at every threshold. Their mutual scores ranged
from 46.875% to 65.625%. The reference CSV was unavailable, so expected pairings
could not be confirmed independently.

On Windows with Python 3.13.17, all 770 default tests, 10 focused GUI scenarios,
and nine opt-in tests with Gyan's FFmpeg and FFprobe 9.1 Essentials passed.
Ruff, compileall, pip check, and Git whitespace checks passed. Visual desktop
acceptance across themes and display scales remains pending.

## M4-E — Integrity verification and Purge

Pre-verify and Post-verify persist independently and default off. Pre-verify
runs after discovery and excludes only files with positive corruption
evidence before exact and perceptual analysis. Files Excluded offers distinct
Purge and Deduplicate actions. Purge authorizes the transfer directly,
revalidates its candidates, and uses managed Trash.
Post-verify checks successful rename outputs before eligible Auto-clean.
The Treeview and the existing rename summary show verification outcomes.

A disposable copy of the test dataset produced 96 Verified and four Corrupted
results. Pillow reported truncation in `damaged_photo.jpg` and
`damaged_picture.png`. `empty_capture.webp` lacked mandatory WebP data, and
FFprobe identified the missing ISO media `moov` atom in `broken_clip.mp4`.
The integrated import excluded those four and three exact copies, leaving
93 processing entries. The 80% perceptual stage checked 67 remaining media
entries and found nine groups. Verification alone took 1.45 seconds for
100 files, and discovery through Files Excluded took 2.19 seconds in a separate
run on the same Windows PC. Both tests read from local temporary clones.

Local Windows verification with Python 3.13.17 passed all 793 default tests.
The focused verification and native regression run passed 179 tests. The
1,200-file rename regression ran in the full suite. All ten opt-in real-media
tests passed with Gyan's FFmpeg and FFprobe 9.1 Essentials. Ruff, compileall,
pip check, and Git whitespace checks passed.

## M4-E1 — Persistent Files Excluded review

Files Excluded stays open so both transfers are available in one review.
This replaces the earlier automatic dismissal on transfer.
controls during each transfer, refreshes the pending counts and transfer
outcome afterward, and continues the import when the user clicks OK.
Successful transfers remove pending exclusions. Failed transfers keep their
exclusion evidence, and neither outcome changes the active processing rows.

Local Windows verification on Python 3.13.17 passed all 796 default tests,
27 focused GUI scenarios, 80 service regressions, and ten opt-in real-media
tests. Ruff, compileall, pip check, and Git whitespace checks passed.

The Windows CI run for M4-E at `5cf4808` reported 791 passing tests and two
GUI timeouts. The metadata fixture waited for perceptual analysis while
Deduplicate waited for the fixture to stop. The updated tests start with
metadata probing active, let cancellation release the fixture, and invoke OK
before waiting for perceptual analysis. A stalled metadata reader now causes
a bounded, fail-safe transfer attempt. Pending exclusions stay available for
retry after the reader exits.

Amendment verification passed all 797 tests in the final local Windows run,
28 focused GUI cases, 80 service regressions, and ten opt-in real-media tests.
Both CI cases passed three final isolated repetitions. Two earlier full runs
each hit a different intermittent Tk check. Both passed in isolation and in
the final complete run.

## M4-F — Audio verification and file-type sorting

Pre-verify and Post-verify use portable FFprobe to inspect supported audio
streams and containers. A recognized audio container can pass with a
different filename suffix. Confirmed WAV structural defects are eligible for
the existing protected Purge workflow. Unsupported containers, unavailable
tools, timeouts, and ambiguous input failures retain their separate outcomes.

File-type sorting orders non-GIF images, GIF, audio, video, and other files in ascending
File Type + Name order. Natural names determine order within each category.
Descending reverses the complete key. Preview numbering follows the resulting
collection order.

A disposable copy of the mixed test folder produced 95 Verified and five
Corrupted results. The 19-byte `broken_audio.wav` contained plain text and
lacked a WAV signature. Pre-verify excluded the five corrupt files before
exact analysis, which excluded three copies and left 92 processing entries.

Local Windows verification on Python 3.13.17 passed all 811 tests, 11 opt-in
real-media tests, and focused audio, sorting, discovery, and GUI checks.
Ruff, compileall, pip check, and Git whitespace checks passed. The live VS
Code workspace showed zero Problems with `tests/test_app.py` open and
Pylance active.

## M4-F1 — Import Issues presentation

Confirmed Pre-verify corruption stays in Files Excluded with its
per-file evidence in the log. Import Issues counts only the remaining
verification outcomes that require attention, along with existing discovery
and exact duplicate check diagnostics.

Local Windows verification on Python 3.13.17 passed all 813 tests, including
20 focused GUI cases and 98 focused service regressions. Ruff, compileall,
pip check, and Git whitespace checks passed. The live VS Code workspace
showed zero Problems with Pylance active and Basic mode configured.

## M4 closure

The November 29, 2026 manual test report records all six outstanding
checks as passing. The mixed dataset yielded five corrupted files, three exact
duplicate exclusions, and 92 processing entries before perceptual removal.
The report also records the expected corruption reporting, Import Issues
visibility, independent Purge and Deduplicate actions in Files Excluded,
file-type sorting, and zero VS Code Problems with Pylance Basic enabled.

Windows CI passed on `0a55f8e` in
[run 46083739850](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46083739850).
The preceding local full-suite baseline was 813 passing tests. These results
establish the M4 baseline before M5-A changes.

## M5-A — Repacker configuration and format eligibility

The existing schema-v1 configuration stores independent photo, video, and
audio Repacker choices. Each category defaults off with four workers. The
default output formats are JPEG, MP4, and MP3, respectively. Missing keys in
existing configurations use these defaults. Unsupported values produce a
configuration error through the existing loader and atomic save path.

The read-only Repacker evaluator exposes the original stem, source extension,
intended output extension, and eligibility for each file. The filename
evaluator uses the intended extension for conversion. Standalone names retain
the original stem.
[Repacker architecture and format matrix](ARCHITECTURE.md#repacker-configuration-and-format-eligibility)

Conversion engines, safe output installation and source retention, and the
standalone and combined preview and processing workflows remain planned.

M5-A local Windows verification on Python 3.13.17 passed 174 focused tests
and all 858 tests in the full suite. Ruff, compileall, pip check, and Git
whitespace checks passed. Live VS Code Problems could not be verified because
the Windows automation connection was unavailable.

## M5-B — Photo conversion engine

The photo converter uses the format matrix for eligibility and canonical
suffixes. It shares HEIF decoder registration with other media services and
applies the documented JPEG, PNG, and TIFF settings. It opens sources
read-only and encodes one frame into an exclusive file in the caller's
application-owned staging directory. It reports failed encoding and cleanup
separately. Pillow determines decoder coverage, including for legacy RAW
candidates. The converter preserves the decoded dimensions. Embedded metadata
and additional frames may be omitted.

Video and audio conversion, verified installation, source retirement, and
the desktop Repacker workflows remain planned.

M5-B local Windows verification on Python 3.13.17 passed 176 focused tests,
all 901 tests in the full suite, and 11 opt-in real-media integration tests.
Ruff, compileall, pip check, and Git whitespace checks passed. Live Pylance
Basic diagnostics were unavailable because the Windows automation connection
could not be established.

## M5-C — Video and audio conversion engines

Video conversion copies compatible streams and selectively re-encodes others
using the legacy compatibility rules. FFmpeg retains automatic stream
selection. Audio conversion applies the legacy MP3 or WAV parameters and
works with the video category disabled. Both engines use the format matrix
and portable media tools. They reserve the temporary output before launching
FFmpeg and preserve the original on success and failure.
[Codec lists and conversion parameters](ARCHITECTURE.md#video-and-audio-conversion)

Output verification, final installation, source retirement, transaction
recovery, batch scheduling, and desktop workflows remain planned.

M5-C local Windows verification on Python 3.13.17 passed 225 focused tests,
all 937 tests in the full suite, and 21 opt-in integration tests with the
portable FFmpeg and FFprobe 9.1 Essentials build. Ruff, compileall, pip check,
and Git whitespace checks passed. Live Pylance Basic diagnostics were
unavailable because the Windows automation connection could not be established.

## M5-D — Standalone Repacker execution and recovery

The executor uses finalized collection entries, validates same-directory
destinations, and runs photo, video, and audio groups with independent worker
limits. It verifies actual temporary output formats and identities before
protecting originals. The transaction journal records the verified output and the
critical moves and retirement. Failures may roll back to a vacant source path
or retain the original and output for inspection. The recovery service can
settle registered interrupted Repacker transactions when identities and
current filesystem conditions support it. [Execution and recovery safety](FILE_SAFETY.md#standalone-repacker-installation-and-recovery)

At M5-D, manual acceptance testing, desktop controls, previews, combined
processing, and the complete optional Post-verify workflow were still planned.

The starting M5-C commit `2fedd22` passed
[Windows CI run 46219247089](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46219247089).
M5-D local verification on Windows and Python 3.13.17 passed 316 focused
tests, 38 focused native rename tests, all 961 tests in the full suite,
and 27 opt-in portable media tests. The full suite includes the large rename
regression omitted from the focused rename run. Ruff, compileall, pip check,
and Git whitespace checks passed. Live Pylance Basic diagnostics were
unavailable because the Windows automation connection could not be established.

## M5-E — Standalone Repacker desktop workflow

The Repacker tab displays eligible entries and previews their
canonical output names. The shared collection retains ineligible files.
Settings persist independent photo, video, and audio choices. Repack reviews
destinations in the background before invoking the M5-D executor. Changed
plans and collision-only subsets require confirmation in the existing dialog.

Installed outputs refresh the shared entry paths, sizes, identities, and
media metadata. Post-verify uses final paths before eligible Auto-clean.
Auto-clean clears completed entries while leaving unsuccessful ones available
for review. Physical cleanup still requires complete success. Existing
startup inspection presents Repacker recovery evidence and supports an
explicit retry of a selected unresolved transaction.

Combined processing and manual acceptance were pending at this checkpoint.

The starting M5-D commit `a8d20f1` passed
[Windows CI run 46226526867](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46226526867).
M5-E local Windows verification on Python 3.13.17 passed all 970 tests in the
full suite, 11 focused GUI tests, and 230 focused service and media tests,
including all 27 opt-in real-media cases. Ruff, compileall, pip check, and Git
whitespace checks passed. The desktop workflows ran through scripted Tk
checks. Live visual inspection and Pylance Basic diagnostics were unavailable.

## M5-F — Combined Rename + Repack

Bulk Rename previews eligible conversions using the current Repacker settings.
The existing planner reviews final filenames, dependency groups and independent
Single Folder roots. Mandatory verification precedes original protection, and
verified temporary outputs install at the reviewed final paths in the same
transaction as rename-only files. Selected recovery retry handles interrupted
combined transactions through the existing journal. Post-verify and Auto-clean
follow collection outcomes at the final paths.

The destination policy remains same-volume per import root. FFmpeg keeps its
automatic stream selection and can omit secondary streams. Photo encoders can
omit metadata or additional frames. Manual acceptance was pending at this checkpoint.

Local Windows verification on Python 3.13.17 passed all 989 tests in the full
suite, 375 focused tests including scripted Tk workflows, and all 29 opt-in
real-media tests. Ruff, compileall, pip check, and Git whitespace checks passed.
Real-media cases exercised photo, video, and audio together and an audio-only
combined batch. The Windows inspection connection was unavailable for live
visual and Pylance Basic checks.

## M5-G — Repacker integration and acceptance

The integration audit compared the running configuration and conversion code
with the legacy source. The settings retain three independently disabled
categories, four workers per category, the 1–8 range, and JPEG, MP4, and MP3
defaults. The alternate targets remain PNG and TIFF, MKV, and WAV.

| Stage | Verified behavior |
| --- | --- |
| M5-A | Settings persist. JPG and JPEG and TIF and TIFF are equivalent within their respective targets. TIF is accepted as input, and MPG and MPEG remain eligible for MP4 conversion. |
| M5-B | JPEG uses quality 95, preserves RGB and grayscale modes when appropriate, and composites detected transparency on white. PNG uses optimization, TIFF uses LZW, and HEIC shares the Pillow plugin. GIF stays outside the photo conversion matrix. |
| M5-C | The MP4 and MKV copy lists match the legacy implementation. Incompatible video uses H.264, medium, and CRF 23. Incompatible audio uses AAC at 128 kbps. Audio-only processing works independently. MP3 uses VBR quality 0, input metadata mapping, and ID3v2.3. WAV uses 16-bit PCM at 44.1 kHz. |
| M5-D | Mandatory output ownership, nonzero size, actual format, and decoder or stream checks precede original protection. Installation and retirement use verified identities and durable journal checkpoints. Recovery preserves uncertain artifacts and supports selected retry. |
| M5-E | Standalone filtering and previews follow the shared collection and settings. Scripted Tk checks cover progress, review, dependency failures, final-path Post-verify, Auto-clean, and recovery retry. |
| M5-F | Repacking precedes final naming and placement in a single job. Combined processing uses the reviewed candidate names, independent Single Folder roots, and existing collision handling. Failed and unresolved entries stay listed. Verified independent files can finish after a failure. |

The differences from the legacy application include processing order,
format eligibility, shared collection behavior, and original protection.
Portable executables are resolved in the app directory or imported from a
selected folder. The app has no PATH fallback or bundled media executables.
Missing media tools leave photo and rename-only processing available.
Counter remains a UI switch with its algorithm deferred.

Video re-encoding can lose fidelity. Automatic FFmpeg selection can omit
secondary streams. Photo conversion can omit metadata and frames, RAW
decoding depends on Pillow, and WAV conversion can reduce higher-resolution
source fidelity. An eligible source can still fail to decode. Mandatory
verification checks format and readability or streams within its defined
scope. [Repacker architecture](ARCHITECTURE.md#repacker-configuration-and-format-eligibility)

The committed baseline started clean at `9ccb78c`, matching `origin/main`
and the hosted branch. Its Windows lint and test job passed.
[GitHub Actions run](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46245376178)

Local Windows verification on Python 3.13.17 passed the full suite of 989
tests and 446 focused checks, including 13 scripted Repacker GUI cases. All 30
opt-in media tests passed. The new video-only case uses the acceptance fixtures
to verify unchanged files, MPEG input, stream copying, selective re-encoding,
silent video, and confirmed corruption evidence. A separate fixture smoke
check confirmed the probable pair, independent Single Folder destinations,
and eligible physical Auto-clean. Ruff, compileall, pip check, and Git
whitespace checks passed.

The audit added disposable fixtures, automated coverage, and a manual testing
guide. Live Windows inspection and Pylance Basic were unavailable during the
audit. The December 1, 2026 manual Repacker acceptance result was reported as
passing. The separate Pylance Basic result remains unverified.
[Repacker testing guide](REPACKER_TESTING.md)

## M6-A — Shared desktop controls and Settings

The three tabs keep one set of controls and one working collection. Process
dispatches Bulk Rename or Repacker, and Deduplicate has a dedicated control
in Bulk Rename and Duplicate Finder. Settings shows effective mode values
without persisting mode changes. An import keeps its duplicate and pre-verify
settings from when it started. Filename profiles and Counter were deferred at
this checkpoint.

Settings shows the resolved storage paths. The log viewer reads the current
log and available archives. Confirmed clearing uses the logging handler's
write lock to clear the active log and its recognized archives. Partial failures
are reported per file. [Desktop acceptance checklist](DEVELOPMENT.md#shared-controls-settings-and-logs)

On December 2, 2026, local Windows verification on Python 3.13.17 passed
997 tests in the full suite, 15 focused desktop, logging, and startup tests,
102 focused filename tests, and 30 opt-in real-media tests. Ruff, compileall,
pip check, and Git whitespace checks passed. Live Pylance Basic diagnostics
were unavailable. Manual desktop acceptance remains pending.

## M6-B — Filename profiles

Bulk Rename can create, apply, rename, update, and delete filename profiles.
Definitions store the expression, Single Folder, and all three Repacker
category preferences in `config.json`. Explicit selection in the dialog or
dropdown applies a validated definition. Built-in formats still update the
expression alone. Updates and deletions require confirmation. The existing
configuration writer preserves the prior state on write failure, and startup
loads definitions for selection with an empty active expression.

Profile controls are unavailable during an active import or another conflicting
operation. Applying a profile refreshes previews through the existing filename
path. Manual acceptance is pending. [Filename profile checklist](DEVELOPMENT.md#filename-profile-acceptance)

On December 2, 2026, Windows verification on Python 3.13.17 passed the full
1,016-test suite with zero failures or skips. The focused profile, configuration,
filename, and Repacker GUI run passed 197 tests. A focused rerun after the
operation-lock correction passed 20 tests. All 30 opt-in real-media tests,
Ruff, compileall, pip check, and Git whitespace checks passed. Live Pylance
Basic diagnostics were unavailable.

## M6-C — Keyboard shortcuts and About

The main window routes Add Files, Add Folder, Settings, and scan cancellation
shortcuts through their existing controls. Table selection and removal use
table-scoped bindings. Text controls retain native editing, and modal grabs
and operation locks retain precedence. About displays the authoritative
development version and opens the repository through the default browser
when requested. [Desktop acceptance checklist](DEVELOPMENT.md#keyboard-shortcuts-and-about-acceptance)

On December 2, 2026, local Windows verification on Python 3.13.17 passed
1,019 tests in the full suite and eight focused desktop tests. Ruff,
compileall, pip check, and Git whitespace checks passed. Live Pylance Basic
diagnostics were unavailable. Manual acceptance remains deferred to M6-E.

### Hosted shortcut regression

Windows CI for `159d4479d875e324a0e98e0ef1d09b5a05efa984` reported 1,018
passing tests and one failure in 381.24 seconds. The keyboard shortcut test
timed out waiting for Files Excluded after the import reported pre-verification
progress of 0/3. That progress is published before resolving the media probe
or checking the first file. The assertion's idle label describes the
processing phase, while the import controller tracks preparation separately.
The hosted log has no worker-thread traceback.
[Failed Windows CI job](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46721164925/job/142906687872)

Three ordinary local runs of the unchanged test passed. A controlled local
run forced garbage collection in the import worker at the start of
verification. It reproduced the same timeout and showed the worker waiting
in a Tk font finalizer while the test pumped `root.update()`. This
established a local mechanism for the symptom. The hosted trigger remains
unconfirmed.

The shortcut test now finalizes the closed Settings and log dialogs on the
Tk thread before starting the import. The test enables exact duplicate
checking and disables pre-verification, post-verification, and Auto-clean
in its isolated settings. It asserts successful import completion and the
presence of Files Excluded. The existing verification, Purge, and combined
workflow tests retain their coverage.

On December 2, 2026, the corrected test passed five consecutive isolated
runs in 4.84 to 4.98 seconds each. It also passed with garbage collection
forced during duplicate analysis after the Tk-thread cleanup. The focused
suite passed 77 tests in 130.86 seconds. The full local Windows suite passed
1,019 tests in 385.25 seconds with no failures or skips. Ruff, compileall,
pip check, and Git whitespace checks passed. Hosted Windows CI for
`aedf1d05a9aaeb2fbbb6c788abedfeddadeca20e` passed Ruff and 1,019 tests
in 257.95 seconds on Python 3.13.17.
[Passing Windows CI job](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46748160814/job/143003590030)

## M6.1 — Targeted maintainability review

Organized 39 existing modules under `ui`, `collection`, `filename`, `analysis`,
`media`, `operations`, `transactions`, and `filesystem`, keeping their
basenames. Version 0.1.0 and `python -m tidyfiles` remain at the package root
with the startup foundations. Updated source imports, test patches, and test
subprocess imports to use the canonical paths. The collection implementation
is `tidyfiles.collection.collection`.
[Package components](ARCHITECTURE.md#package-components)

The import graph preserves the original dependency edges and has no eager
cycles. The review retained the existing module boundaries and startup order.
Configuration, profiles, logs, managed Trash, journals, and recovery records
use the existing paths and formats. No migration is required.

On December 2, 2026, the unchanged Windows baseline on Python 3.13.17
passed 1,019 tests in 396.19 seconds. After relocation, the full suite passed
1,019 tests in 383.64 seconds, with zero failures or skips. All 1,019 default
test IDs and 44 worker test IDs matched the baseline in order. The final
focused suite passed 649 tests in 108.03 seconds, and the desktop suite passed
52 tests in 111.52 seconds. The opt-in FFmpeg and FFprobe integration suite
passed 30 tests in 23.61 seconds.

An offline wheel contained all 54 Python files, and all 54 imported from the
isolated installation. The documented `python -m tidyfiles` entry point reached
the Tk event loop with portable and Local AppData storage in disposable
environments. The installed entry point rejected a second instance before
storage, logging, configuration, or GUI initialization.

Ruff, compileall, pip check, Git whitespace checks, and local documentation
link and anchor checks passed. Live Pylance Basic diagnostics were unavailable.

Hosted Windows CI passed for relocation commit
`7547bae2ef1b5b483ca1bfcf3c0ddd3aac587d24`.
[Passing relocation run](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46755795388)
Visual refinement and manual desktop acceptance remain deferred to M6-D and M6-E.

### Result feedback extraction

`ui/result_feedback.py` formats rename summaries and classifies Trash outcomes
for Purge and Deduplicate. The formatter uses the existing outcome order,
detail limits, and verification and cleanup text. Both Trash workflows share
classification of moved entries and ordered failure details. The main window
owns dialogs, logging, collection reconciliation, and operation state.

On December 2, 2026, focused verification passed 130 tests in 77.96 seconds.
The full Windows suite on Python 3.13.17 passed 1,027 tests in 385.68 seconds,
with zero failures or skips. All 1,019 original default test IDs and 44 worker
IDs were retained in order. Eight new default cases cover rename summaries
and Trash result classification. Ruff, compileall, pip check, and Git
whitespace checks passed. The opt-in real-media suite was outside the scope
of this extraction because media execution and verification were unchanged.
Hosted Windows CI for result feedback commit
`d6009a1b9d68ecd81f4f22759395879686bc7d4f` passed Ruff and 1,027 tests
in 265.00 seconds.
[Passing result feedback job](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46767460997/job/143071874148)

### Columns dialog extraction

`ui/columns_dialog.py` owns the checklist, required-column presentation,
and dialog lifecycle. It reports toggles and restore requests through
callbacks. The main window owns mode-specific preferences, Treeview updates,
native width tracking, configuration writes, and closure on mode change or
shutdown. Restore Defaults reopens the checklist with the current preferences.

On December 2, 2026, the focused Windows suite passed 11 tests in 45.24
seconds, including the isolated collection-controls worker. The existing
mapped dialog test now also verifies Restore Defaults and callbacks from
closed dialogs. The full Windows suite on Python 3.13.17 passed 1,027 tests
in 380.96 seconds, with zero failures or skips. All 1,027 default test IDs
and 44 worker IDs matched the baseline in order. Ruff, compileall, pip check,
Git whitespace checks, and local documentation link checks passed.
Hosted Windows CI for Columns dialog commit
`eba2812f9c1b9d8dae82605363d98c836fffa509` passed Ruff and 1,027 tests
in 356.33 seconds.
[Passing Columns dialog job](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46770825540/job/143083554071)

### Recovery dialog extraction

`ui/recovery_dialog.py` presents the inspection, owns transaction and path
selection, and manages the modal window. The main window keeps action
availability checks, protected Repacker IDs, clear confirmation, and journal
and retry coordination. A clear request is discarded if the dialog closes or
conflicting work begins during confirmation.

On December 2, 2026, the focused Windows suite passed 97 tests in 34.20
seconds. The full Windows suite on Python 3.13.17 passed 1,027 tests in
398.78 seconds, with zero failures or skips. All 1,027 default test IDs and
44 worker IDs matched the baseline in order. Existing desktop tests gained
coverage for stale actions, protected and mixed selections, confirmation
cancellation and rechecks, and Explorer fallback and launch failure. Ruff,
compileall, pip check, Git whitespace checks, and local documentation link
and anchor checks passed. The opt-in real-media suite was outside the scope
of the presentation extraction. Hosted Windows CI for Recovery dialog commit
`5eb94941002e359e10998b45a86c8c63fbe0e02d` passed Ruff and 1,027 tests
in 375.28 seconds.
[Passing Recovery dialog job](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46775096903/job/143098362735)

### Settings dialog extraction

`ui/settings_dialog.py` owns all six Settings sections, their controls, and
the window lifecycle. The main window supplies effective values and control
availability, keeps configuration and save rollback, applies filename
profiles, and coordinates media tools and logs. Closed-dialog callbacks are
ignored. Media detection and import can finish while Settings is closed.

On December 2, 2026, the focused Windows suite passed 142 tests in 129.25
seconds. The full Windows suite on Python 3.13.17 passed 1,027 tests in
372.74 seconds, with zero failures or skips. All 1,027 default test IDs and
44 worker IDs matched the baseline in order. Existing desktop tests gained
coverage for disabled and stale callbacks, confirmation during closure,
appearance save rollback, and media work completing while Settings is closed.
Ruff, compileall, pip check, Git whitespace checks, and documentation link
and anchor checks passed. Media-tool and conversion workflows retained their
existing implementation. Hosted Windows CI for Settings dialog commit
`e324fb615c0a9af785ed98e7527ebc3ad412457c` passed Ruff and 1,027 tests
in 376.86 seconds.
[Passing Settings dialog job](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46793625202/job/143162094250)

### Directory metadata extraction

`filename/directory_metadata.py` owns read-only directory inspection, count
observations and diagnostics, and the bounded cache. The filename integration
module retains collection evaluation, request coordination, and result
publication. The evaluation service reuses its cache across requests, and
preflight continues to force fresh metadata through standalone evaluation.

On December 2, 2026, the focused Windows suite passed 176 tests in 41.24
seconds. The full Windows suite on Python 3.13.17 passed 1,029 tests in
407.20 seconds, with zero failures or skips. All 1,027 original default test
IDs and 44 worker IDs were retained in order. Two new tests cover independent
module import and observations without usable directory identity. Existing
coverage also checks cache reuse across service requests.

A comparison against the prior commit matched 11 directory observations,
the cancellation exception and message, and three filename evaluation
results on disposable fixtures. Ruff, compileall, pip check, Git whitespace
checks, and documentation link and anchor checks passed. The opt-in real-media
suite was outside the scope of the extraction. Hosted Windows CI for directory
metadata commit `b50d4de865111794c1b6af826311f0a373446d63` passed Ruff and
1,029 tests in 287.27 seconds.
[Passing directory metadata job](https://github.com/hectordoesgorug/TidyFiles/actions/runs/46796390408/job/143171425438)

### Filename preview readiness

The maintainability assessment of the filename preview lifecycle is complete.
Extracting it from the main window remains a possible future improvement.
The expected benefit did not justify the synchronization and lifecycle risks
before release.

A disposable 97-file probe reproduced Process becoming available when Bulk
Rename reopened with all filename cells still blank. The cached evaluation
was current, and the old availability check accepted it before the table
repaint completed. The probe ended before invoking Process.

The Process control and direct Bulk Rename action now require a current
evaluation and completed presentation of that request. Starting or interrupting
a repaint invalidates presentation. Only the active repaint can restore it
after all rows are applied. A missing row or failed update keeps processing
unavailable until the table is repaired and the preview is reapplied. Returning
from Repacker or Duplicate Finder still reuses a current evaluation. Partial
results remain reviewable under the existing rules. Destination planning and
independent execution preflight still govern execution.

The two tab-return cases failed against the original implementation. The
corrected worker covers both returns, the 96-of-97 row boundary, direct
processing rejection, cached evaluation reuse, superseded callbacks,
missing-row recovery, and shutdown with active filename and media work.
Independent media polling still runs outside Bulk Rename and without an
active preview request.

On December 2, 2026, the isolated preview worker passed 9 tests in 23.62
seconds and the focused Windows suite passed 169 tests in 215.62 seconds.
The full Windows suite on Python 3.13.17 passed 1,029 tests in 400.61 seconds,
with zero failures or skips. All 1,029 default test IDs and 44 original
worker IDs were retained in order. The worker inventory increased to 48 test
IDs. Ruff, compileall, pip check, Git whitespace checks, and local documentation
link and anchor checks passed. The opt-in real-media suite was outside this
correction's scope. Media processing and its coordination with file operations
were unchanged.

Hosted Windows verification of the readiness correction is pending and is
the remaining verification gate for closing M6.1.

## M6.2 — Final documentation and repository audit

The final audit follows M6.1 and precedes M7. It is required before the first
stable v1.0.0 release. Review the tracked documentation for technical accuracy,
navigation, obsolete material, and broken references. Check repository
organization and verify that the build, testing, and contribution instructions
are self-contained. Preserve useful architecture, safety requirements, and
verification history.

## Verification record

At the M0-C checkpoint, Windows GitHub Actions run #9 was reported as passing
Ruff and all 37 pytest tests. That is historical milestone evidence. The current
CI workflow runs Ruff and pytest on Windows with Python 3.13.

During M1-A, local Ruff, pytest (105 tests), compileall, and diff checks passed
on the working tree based on commit `442bb8ec92768835c394d4ed71a9b21cc04001ad`.
These local results do not represent a GitHub Actions run for the parser change.

For M1-B1, local Ruff, all 152 pytest tests, compileall, and `git diff --check`
passed on the working tree based on `4c0c48378087b7d77e04eb8d10897ea30bb35ff0`.
The focused parser/evaluator run passed all 115 tests. These are local results;
no GitHub Actions run or IDE type-checker result is claimed. Evaluator tests use
strings only and do not access user files.

For M1-B2, local Ruff, all 179 pytest tests, compileall, and `git diff --check`
passed on the working tree based on `67af79a222473a27f9b1e9d7f46ffb3d0ed8ad75`.
The focused parser/evaluator run passed all 142 tests. These are local results;
no GitHub Actions run or IDE type-checker result is claimed. Batch fixtures use
immutable synthetic file metadata and do not access user files.

For M1-C1, local Ruff, all 206 pytest tests, compileall, and `git diff --check`
passed on the working tree based on `13cf6a6646177bbc68746fbeda090b7dc9c3e6a0`.
The focused parser/evaluator/extension run passed all 169 tests. These are local
results; no GitHub Actions run or IDE type-checker result is claimed. Extension
tests use synthetic names and metadata and do not access user files.

For M1-C2, local verification was run on the uncommitted working tree based on
`e9a6491d1bb033f295c88eb8934d76929ca37e`: Ruff passed, pytest passed all 259
tests, compileall passed, and `git diff --check` passed. No `pyright` or `mypy`
executable was available. The new validator tests use synthetic names and
metadata; no target-volume or filesystem behavior is verified.

For M1-D, the local audit and three regression tests ran on `main` based on
`50a97a929130c5a6502ac9fc751d9f15700b79bb`. The checkout matched `origin/main`;
Windows CI run #14 passed Ruff and pytest for that commit. Locally, Ruff,
compileall, and `git diff --check` passed; pytest passed all 262 tests, including
three new audit regressions. No static type checker or coverage package was
available; test coverage was reviewed manually. The audit does not verify
target-volume behavior or filesystem execution.

For M1-D.12, the parser now retains the full original string in
`FilenameFormatParseError.expression`; non-string input records `None`. Local
verification passed Ruff, pytest (267 tests), compileall, and `git diff --check`;
the focused parser/evaluator run passed all 119 tests. The constructor audit
confirmed expression context on every string-input parser error path. No
`pyright`, `mypy`, or `basedpyright` executable was available. The audit
identified no other outstanding pure-engine issues. Integration and Windows
destination-volume behavior were outside its scope.

For M2-A, local verification ran on Windows with Python 3.13.17, on the
working tree based on `6c8c81d6286aa1e887330ebed754de15b02b03fd`. The focused
collection suite passed all 11 tests; Ruff passed; the full pytest suite passed
all 278 tests with no skips; `compileall` passed; and `git diff --check` passed
with line-ending conversion warnings for the two edited Markdown files. No
GitHub Actions result is claimed. The tests cover lexical Windows path keys,
path-based deduplication, context preservation, import-session finalization and
rollback, ordered immutable snapshots, optional metadata, and source-file
preservation. Scanning, asynchronous worker behavior, GUI integration, and
filesystem identity acquisition remain unverified and unimplemented.

M2-B verification covered discovery, filtering, metadata snapshots, and
collection updates.
On Windows with Python 3.13.17, Ruff passed, all 306 pytest tests passed with
no skips, compileall passed, and `git diff --check` passed. The focused
collection and discovery suites passed all 39 tests. Temporary synthetic-file
measurements accepted all 1,000 files in 0.2015 seconds and all 10,000 files in
1.4351 seconds; time to first result was 0.0015 and 0.0017 seconds, respectively.
The queue capacity was 128, peak occupancy was 4 and 8, and each scan used one
worker. With a queue capacity of 4, cancellation while the producer was blocked
on a full queue reached the cancelled state in 0.0009 seconds. These are local
observations, not performance thresholds. File/folder discovery remains a
service API; the GUI, processing acknowledgment, physical directory counts,
destination checks, and filesystem mutations are not implemented. GitHub
Actions run #17 passed Ruff and pytest for commit
`8c761a0a786e59a0e500e7cbbbcbf87efade8e6a`; the local M2-B measurements above
remain the recorded performance evidence.

For M2-C, focused collection-management, sorting, configuration, and
discovery-integration suites passed 85 tests. The full local suite passed all
343 tests with no skips; Ruff, compileall, and `git diff --check` also passed on
the working tree based on M2-B commit
`8c761a0a786e59a0e500e7cbbbcbf87efade8e6a`. This working-tree result did not
include CI evidence. After M2-C was committed as
`9f7e182db059285b3662a5d5092acf8fdc0ac838`, GitHub Actions run #18 passed Ruff
and pytest for that commit. Tests covered sorting, manual ordering, collection
management, and import integration.
GUI/settings integration, analysis acknowledgments and readiness, and
filesystem operations remained unimplemented at M2-C.

Synthetic in-memory benchmarks ran on Windows 11 (build 26300), Python 3.13.17,
with an Intel Core i5-10300H. Each cumulative import added 10% new entries
(minimum 100); manual reorder selected 10% and bulk removal selected 50% of the
post-import collection. Elapsed seconds:

| Operation | 1,000 | 10,000 | 100,000 |
| --- | ---: | ---: | ---: |
| Natural filename sort | 0.0116 | 0.1402 | 2.0479 |
| File Type + Name sort | 0.0123 | 0.1463 | 1.9884 |
| Size sort | 0.0078 | 0.0931 | 1.4126 |
| Cumulative import finalization | 0.0153 | 0.1708 | 2.4892 |
| Move 10% selection to top | 0.0003 | 0.0035 | 0.0696 |
| Remove 50% | 0.0007 | 0.0083 | 0.1536 |
| Clear All | 0.0000 | 0.0010 | 0.0090 |

Registration uses average O(1) membership and path-index lookups. Sorting is
O(n log n) with O(n) temporary keys and runs once when an import finalizes;
reordering and removal make one pass over the ordered IDs plus the selected
IDs; Clear All clears collection-owned indexes and sequences in O(n). These
measurements are local observations, not CI thresholds or production-volume
guarantees.

For M2-D, the focused adapter/metadata suite passed 51 tests, the focused
filename-engine suite passed 230 tests, and the focused collection/discovery
suite passed 51 tests, all with no skips. The full local suite passed all 394
tests with no skips; Ruff, `compileall -q src tests`, and `git diff --check`
passed. These are local Windows results on Python
3.13.17; no CI run is claimed for the uncommitted M2-D changes. Native Windows
symlink and hard-link fixtures passed. Junction/reparse-attribute, permission,
partial-enumeration and directory-replacement cases were simulated; they do not
prove behavior on every Windows filesystem or reparse provider. The tests cover
all 20 existing token kinds through the adapter, collection/root context,
ordered numbering, metadata caching/refresh, partial failures, conversion
extensions, batch-wide invalidity, lifecycle, cancellation and stale results.

Synthetic benchmarks used Windows 11 build 26300, Python 3.13.17, and an Intel
Core i5-10300H. Collection entries and source paths were synthetic; only the
temporary parent directories used for count-token benchmarks existed on disk.
In-memory workloads did not enumerate directories. Each evaluation used one
ordered batch; the service uses one worker and at most one replaceable pending
request. Transient context/result memory is O(n), as required by ordered batch
evaluation. The timed runs use a fresh cache per evaluation; a repeated
one-parent evaluation hit the cached observation once with zero enumerations,
while forced refresh performed one new enumeration. Times are seconds, local
observations rather than CI thresholds.

| Entries / parents | Workload | Contexts | Metadata | Engine | Total | Enumerations / cache hits |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1,000 / 10 | Basic | 0.003322 | 0 | 0.023778 | 0.028308 | 0 / 0 |
| 1,000 / 10 | Global numbering | 0.004073 | 0 | 0.025161 | 0.030591 | 0 / 0 |
| 1,000 / 10 | Per-directory numbering | 0.004156 | 0 | 0.024738 | 0.032089 | 0 / 0 |
| 1,000 / 10 | Directory counts | 0.003752 | 0.010811 | 0.025945 | 0.044756 | 10 / 0 |
| 1,000 / 10 | Mixed tokens | 0.003584 | 0 | 0.026149 | 0.031619 | 0 / 0 |
| 1,000 / 1,000 | Basic | 0.003294 | 0 | 0.018981 | 0.023404 | 0 / 0 |
| 1,000 / 1,000 | Global numbering | 0.004879 | 0 | 0.025790 | 0.032075 | 0 / 0 |
| 1,000 / 1,000 | Per-directory numbering | 0.003174 | 0 | 0.026258 | 0.030905 | 0 / 0 |
| 1,000 / 1,000 | Directory counts | 0.003584 | 0.925993 | 0.030478 | 0.964617 | 1,000 / 0 |
| 1,000 / 1,000 | Mixed tokens | 0.004273 | 0 | 0.028771 | 0.034622 | 0 / 0 |
| 10,000 / 10 | Basic | 0.038730 | 0 | 0.205776 | 0.255583 | 0 / 0 |
| 10,000 / 10 | Global numbering | 0.040223 | 0 | 0.258213 | 0.312668 | 0 / 0 |
| 10,000 / 10 | Per-directory numbering | 0.046675 | 0 | 0.264824 | 0.330726 | 0 / 0 |
| 10,000 / 10 | Directory counts | 0.044614 | 0.014322 | 0.271742 | 0.371258 | 10 / 0 |
| 10,000 / 10 | Mixed tokens | 0.041963 | 0 | 0.296710 | 0.353283 | 0 / 0 |
| 10,000 / 1,000 | Basic | 0.037509 | 0 | 0.216203 | 0.264590 | 0 / 0 |
| 10,000 / 1,000 | Global numbering | 0.039025 | 0 | 0.266909 | 0.319764 | 0 / 0 |
| 10,000 / 1,000 | Per-directory numbering | 0.037561 | 0 | 0.281276 | 0.337132 | 0 / 0 |
| 10,000 / 1,000 | Directory counts | 0.037053 | 0.940944 | 0.254274 | 1.278721 | 1,000 / 0 |
| 10,000 / 1,000 | Mixed tokens | 0.039104 | 0 | 0.305581 | 0.358425 | 0 / 0 |
| 100,000 / 10 | Basic | 0.495044 | 0 | 2.135440 | 2.930440 | 0 / 0 |
| 100,000 / 10 | Global numbering | 0.398040 | 0 | 2.849671 | 3.438795 | 0 / 0 |
| 100,000 / 10 | Per-directory numbering | 0.591407 | 0 | 2.729025 | 3.735288 | 0 / 0 |
| 100,000 / 10 | Directory counts | 0.434948 | 0.052528 | 2.872239 | 3.810273 | 10 / 0 |
| 100,000 / 10 | Mixed tokens | 0.568267 | 0 | 2.827922 | 3.814864 | 0 / 0 |
| 100,000 / 1,000 | Basic | 0.483106 | 0 | 2.313722 | 2.932766 | 0 / 0 |
| 100,000 / 1,000 | Global numbering | 0.401517 | 0 | 2.856240 | 3.414309 | 0 / 0 |
| 100,000 / 1,000 | Per-directory numbering | 0.547290 | 0 | 3.019563 | 3.732702 | 0 / 0 |
| 100,000 / 1,000 | Directory counts | 0.445330 | 0.988561 | 2.805015 | 4.689572 | 1,000 / 0 |
| 100,000 / 1,000 | Mixed tokens | 0.553096 | 0 | 3.205438 | 3.929362 | 0 / 0 |

For a 10,000-entry in-memory batch, cancellation during filename evaluation was
requested after 100 completed rows and observed 2.571 ms later; the result was
discarded as canceled. A separate test canceled while directory enumeration
was blocked and completed after the operating-system call returned. Cancellation
is cooperative and has no bound while a filesystem call is blocked.

M2-D covered ordered evaluation, directory counts, and preview diagnostics.
Destination selection was assigned to the planner. M2-E1 provided the
main-window shell and M2-E2 connected discovery and import with
incomplete-import warnings. Collection controls, preview evaluation,
incomplete-import acknowledgment, and preflight were staged for later
integration.
requirements included refreshing required counts and independently revalidating
sources, filesystem metadata, destination availability, target-volume
constraints, and collisions. Metadata observations alone do not authorize
execution.

## Open questions and deferred decisions

- Commas inside the final string argument of `RepS`, `RepM`, and `Ins` are
  literal content. The parser preserves them and the evaluator uses them
  verbatim.
- M1-B1 defines `MoveX:Y` against the remaining stem, supports zero-length
  `RepM` insertion, and allows empty replacement strings. M1-C2 preserves
  Unicode sequences without normalization and validates Windows device names.
- M1-B2 batch evaluation derives effective indexes from the supplied ordered
  snapshot, uses per-file import roots and physical-count metadata, and blocks
  batch validity when any file fails. It does not enumerate directories or
  authorize filesystem processing. M1-C1 adds source/output extension context
  and extension-resolved candidates; M1-C2 validates filename components but
  does not plan destination collisions.
- `<Ext>` emits the source extension except when it is the terminal `.<Ext>`
  declaration, which emits the intended output extension. Terminal literal
  suffixes matching the source or output extension are recognized case
  insensitively; extension-like text from tokens remains stem content. Candidate
  assembly preserves supplied extension spelling and is not final validation.
  Extension metadata accepts an optional leading dot; an empty string represents
  a known extensionless name, while `None` represents unavailable metadata.
- Numeric widths use a two-digit minimum. Repeated tokens share width per
  numeric family; `<IncNrDir>` width is calculated separately for each parent
  group, while Windows-normalized parent identity distinguishes groups.
- Legacy profile import is deferred.
- License selection, packaging, and publication remain pending.
