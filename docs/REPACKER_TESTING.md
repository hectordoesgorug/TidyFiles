# Repacker Integration and Manual Testing

Record each check as passed, failed, or unavailable. Use only the generated
folders below. Manual acceptance passed on December 1, 2026. Pylance Basic
diagnostics require a separate check.

## Prepare and reset the fixtures

Run from the checkout using the existing virtual environment and portable
FFmpeg and FFprobe pair in the checkout root.

```powershell
.\.venv\Scripts\python.exe tests/repacker_acceptance_fixtures.py
```

The first output line gives the new Windows temporary directory. The following
lines list the files. To reset, clear the app's collection and rerun the
command. Every run creates a fresh `tidyfiles-m5-*` directory with the same
names. Use the new path for the next scenario.

| Relative folder | Initial files | Expected outcome at JPEG, MP4 and MP3 |
| --- | --- | --- |
| `media/photos` | `Holiday.png`, `Bitmap.bmp`, `ShortTif.tif`, `LongTiff.tiff`, `Web.webp`, `Phone.heic` when available, `KeepJpeg.jpeg`, `KeepJpg.jpg`, `Animation.gif` | The first six become same-stem JPGs. Holiday's transparent area becomes white. The two existing JPEG spellings and GIF stay outside standalone Repacker. |
| `media/video` | `KeepMp4.mp4`, `Copy.mkv`, `VideoEncode.mkv`, `AudioEncode.mkv`, `Silent.mkv`, `Legacy.mpg` | All except KeepMp4 become same-stem MP4s. Copy retains MPEG-4 and AAC. VideoEncode becomes H.264 and keeps AAC. AudioEncode keeps MPEG-4 and becomes AAC. Silent has no audio. Legacy keeps MPEG-2 video. |
| `media/audio` | `KeepMp3.mp3`, `CDSource.wav`, `Lossless.flac` | CDSource and Lossless become MP3s. KeepMp3 stays outside standalone Repacker. |
| `media/ordinary` | `Notes.txt` | Available for ordinary renaming in Bulk Rename. |
| `conflicts` | `Blocked.png`, `BLOCKED.jpg`, `Clear.png` | Clear can become `Clear.jpg` through partial review. Both blocked files remain. |
| `failures` | `DecodeFailure.png`, `Notes.txt` | With Pre-verify off, the PNG fails conversion and stays listed at its original path. Notes can complete a combined batch independently. |
| `duplicates` | `01_Keeper.png`, `02_Exact.png`, `03_Corrupt.png`, `04_Similar.jpg` | Pre-verify excludes the truncated PNG. Exact checking excludes the redundant copy. Perceptual review can compare the keeper and the similar JPEG. |
| `single` | `RootA/nested/Holiday.png`, `RootA/nested/Notes.txt`, `RootA/nested/Thumbs.db`, `RootB/nested/Holiday.png` | Each root gets its own `Holiday_png.jpg`. RootA also gets `Notes_txt.txt`. Successful physical Auto-clean can remove the clutter and the empty nested folders. |

For isolated settings, logs, and recovery state, close any open TidyFiles
window normally and run this function from the checkout. The copied
application uses the existing interpreter and a fresh temporary directory.

```powershell
function New-M5AcceptanceApp([switch]$WithoutMediaTools) {
    $appCopy = 'from tempfile import mkdtemp; print(mkdtemp(prefix="tidyfiles-m5-app-"))' |
        .\.venv\Scripts\python.exe -
    Copy-Item -LiteralPath .\src, .\pyproject.toml -Destination $appCopy -Recurse
    if (!$WithoutMediaTools) {
        Copy-Item -LiteralPath .\ffmpeg.exe, .\ffprobe.exe -Destination $appCopy
    }
    return $appCopy
}

function Start-M5Acceptance([string]$AppCopy) {
    @'
import os
import runpy
import sys
from pathlib import Path

root = Path(sys.argv[1])
local = root / "local"
local.mkdir(exist_ok=True)
os.environ["LOCALAPPDATA"] = str(local)
sys.path.insert(0, str(root / "src"))
runpy.run_module("tidyfiles", run_name="__main__")
'@ | .\.venv\Scripts\python.exe - $AppCopy
}

$acceptanceApp = New-M5AcceptanceApp
Start-M5Acceptance $acceptanceApp
```

## Checklist

Use a fresh fixture set before repeating a processing scenario. Turn off
Pre-verify, Post-verify, Duplicate Checker, and Auto-clean for the basic
conversion checks, then enable them in the specified scenarios.

1. **Settings and persistence.** On a fresh app copy, confirm all three
   categories are off with four workers and JPEG, MP4, and MP3 selected.
   Set independent worker values, including 1 and 8, and change each format.
   Close and reopen Settings and then rerun `Start-M5Acceptance $acceptanceApp`
   to confirm the values persist. Restore the default targets for the remaining
   checks.
2. **Standalone previews and filtering.** Import `media` with Add Folder.
   Enable Photo, Video, and Audio. Repacker shows the convertible rows from
   the inventory. Their previews preserve each stem. Change Photo to TIFF
   and confirm both TIF spellings disappear and JPEG becomes eligible.
   Restore JPEG. Clear the expression in Bulk Rename, then return to Repacker
   and confirm Process is still ready.
3. **Independent categories.** On fresh inputs, enable only Photo and process
   `media/photos`, then only Video and process `media/video`, then only Audio
   and process `media/audio`. Compare the outputs and unchanged entries to the
   inventory. In the Photo run, open `Holiday.jpg` and check the white corners.
4. **Mixed standalone Repacker.** Enable all categories and process `media`.
   Watch the category progress and final results. Process starts from an
   unchanged, conflict-free plan. All eligible outputs install beside their
   sources, and completed conversions refresh the shared collection.
5. **Combined Rename + Repack.** Enable the three defaults, import fresh
   `media` in Bulk Rename, and use `<Name>_<Ext>.<Ext>`. Check
   `Holiday_png.jpg`, `Copy_mkv.mp4`, `Lossless_flac.mp3`, and
   `Notes_txt.txt`. Check that existing target formats and GIF remain visible
   for renaming. Click Process once and compare installed paths with previews.
6. **Ext and numbering.** Before processing, compare `<Name>.<Ext>` with
   `<Name>_<Ext>.<Ext>` on fresh Holiday. Expect `Holiday.jpg` and
   `Holiday_png.jpg`. Add `<IncNr>_` to the expression, reorder two rows,
   and confirm numbering follows the displayed collection order.
7. **Single Folder.** Add `single/RootA` and `single/RootB` separately in Bulk
   Rename. Enable JPEG conversion and Single Folder and use the combined
   expression. Verify the independent root outputs in the inventory. Repeat
   with Auto-clean enabled and confirm eligible physical cleanup.
8. **Collision and failed conversion.** With JPEG enabled, import
   `conflicts` and confirm the unaffected subset in standalone Repacker.
   Check the unrelated JPG and blocked PNG remain. Then import `failures`
   with Pre-verify off and run combined processing. Check that Notes reaches
   its final path while DecodeFailure remains listed as a conversion failure.
9. **Duplicate Finder and Pre-verify.** Enable Pre-verify, Duplicate Checker,
   and Perceptual Hashing before adding `duplicates`. Check the corruption
   and exact counts in Files Excluded. Confirm Import Issues does not repeat
   the confirmed corruption. Close Files Excluded and inspect the probable
   group. Finish or skip review before processing, and confirm excluded rows
   stay out of Repacker. Exercise Purge and Deduplicate only on these fixtures.
10. **Post-verify and Auto-clean.** Repeat standalone and combined processing
    with Post-verify on and Auto-clean off. In Bulk Rename, check the
    successful final paths and their verification statuses. Repeat with
    Auto-clean on and check that only completed entries leave the list.
    Repeat the mixed failure with Auto-clean on and verify failed files remain.
11. **Shared modes and ordering.** Switch between Bulk Rename, Repacker, and
    Duplicate Finder before and after processing. Sort and manually reorder
    rows, check the previews, and remove a disposable row from the list.
    Check that the file remains on disk. Counter is visible and disabled.
12. **Missing tools and import.** Close the test app and use
    `Start-M5Acceptance (New-M5AcceptanceApp -WithoutMediaTools)`.
    Enable the three defaults and
    run a combined batch with a PNG, MKV, and Notes. The MKV reports an
    unavailable dependency. Photo conversion and text renaming finish.
    Use Settings → Locate and Import to select the existing pair from the
    checkout. Confirm the isolated app reports both versions and retry the MKV.
13. **Live desktop review.** Check settings, table filtering, preview refresh,
    progress, final results, and mode switching on the normal Windows desktop.
    For recovery, use the scripted evidence below. Review the dialog live if
    a disposable unresolved transaction is already available.
14. **Pylance Basic.** Open the checkout in VS Code, select the existing
    `.venv\Scripts\python.exe`, set Python analysis type checking to Basic,
    and record actionable diagnostics from Problems.

## Recovery and verification evidence

Use scripted fault injection for uncertain or interrupted transactions.
These tests exercise protected originals, verified installation, failed journal
checkpoints, unowned artifacts, and the selected recovery retry. They also
check that normal close and cancellation remain blocked during critical work.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_repack_executor.py tests/test_repacker_gui.py
.\.venv\Scripts\python.exe -m pytest -q tests/media_integration_worker.py
```

The audit and automated counts are recorded in [Project Progress](PROGRESS.md#m5-g--repacker-integration-and-acceptance).
