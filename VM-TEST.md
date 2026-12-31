# Disposable Plasma 6 runtime verification procedure

**Status: NOT RUN for this experimental release.** The sandbox has no Plasma 6, Qt/QML runtime, `kpackagetool6`, or `kwriteconfig6`. This is a reproducible procedure for an isolated VM, not a claim of a runtime pass.

## 1. Prepare an isolated VM

1. Use a disposable VM with a clean user and stock Breeze theme. KDE Plasma 6.6+ on Wayland is the target; record the exact distribution and versions. Do not use the author's workstation or an existing user profile.
2. Install the distribution's Plasma 6.6 packages through the VM image's normal package process. Include Plasma Task Manager, Global Menu, System Tray, Qt Quick Controls, Kirigami and FolderListModel modules.
3. Create a snapshot before testing. Clone this public repository into the disposable VM, or copy the reviewed release contents into it.
4. Record evidence without including hostname, account names, hardware serials or personal files:

```bash
plasmashell --version
kpackagetool6 --version
qml6 --version
python3 --version
printf 'session=%s\n' "$XDG_SESSION_TYPE"
```

5. Enter the candidate directory and run the isolated checks:

```bash
python3 -m unittest discover -s tests -v
bash -n install.sh
bash -n uninstall.sh
```

## 2. Install and inspect

```bash
./install.sh                       # must be a dry run
./install.sh --apply               # packages + backed-up layout
```

Verify that the command reports the backup path and does not request root. The default apply path coordinates a user-session plasmashell stop/start; do not substitute a system service restart on a host. Use `--no-restart` only when the VM session is intentionally offline.

Inspect both config files, not only appletsrc: appletsrc must contain the ordered `[Containments][id]`/applet structure, while `plasmashellrc` must contain the corresponding `[PlasmaViews][Panel N]`, `Defaults`, and applicable screen-size groups. Confirm that native appmenu/System Tray applets were reused rather than duplicated.

Inspect the user-level log for QML errors:

```bash
journalctl --user -b --no-pager | grep -iE 'sequoia|qml|plasmashell' || true
```

Check the actual panel configuration with a text diff against the pre-install snapshot of both files. The expected appletsrc structure uses `[Containments][id]`, `plugin=...`, a top panel at `location=3`, and a separate floating bottom panel at `location=4`; view properties belong to `plasmashellrc`.

## 3. Runtime matrix

| Check | Expected result and evidence |
| --- | --- |
| Top bar | System menu, active window title/icon, Global Menu, clock/date and System Tray are visible in the intended order. Capture a full-panel screenshot. |
| System menu | Open every available action. About opens the 530×335 dialog; More Info opens KInfoCenter. Missing commands are disabled or produce the explicit error dialog. |
| Dock | Floating bottom panel has rounded background, running dots, launcher/context actions and etched separators. Test pinned and running applications. |
| Applications | Search by name and keyword; switch list1/list2/grid; open Utilities and return; install/remove a synthetic desktop file while the launcher is open and confirm refresh; launch several discovered applications. Confirm no Exec text is visible or executed as a shell command. Record DBus-activatable entries as skipped by the custom driver, not as a native KService pass. |
| Downloads | Create synthetic files with spaces, quotes, Unicode, semicolons and literal `$()` characters. Open files and the Downloads folder; test empty and missing-directory states. No filename may reach a shell. |
| Window title | Switch active windows and activities; verify title, icon, middle-click and tooltip behavior. |
| Clock | Verify time/date format and expanded calendar in both locales where available. |
| Appearance | Switch light and dark Plasma themes; check contrast, separators, folder artwork and dialog colors. |
| Scaling/resolution | Test 100% and 200% scaling, 1280×720 and 1920×1080, horizontal and vertical panels. Record overflow or clipping instead of hiding it. |
| Missing dependencies | Start with no WhiteSur installation and with optional appmenu/System Tray packages unavailable where the VM permits. Verify explicit fallback/diagnostics; do not silently claim full parity. |
| Reinstall | Run `./install.sh --apply` a second time. It must refuse existing packages/layout entries and preserve their checksums. Uninstall, then perform a clean reinstall. |
| Rollback/recovery | Use the mock partial-install, failed-removal, crash and missing-backup tests and, in the VM, an intentionally failing package transaction. Verify every touched target is removed or preserved, both original config files are byte-identical, and `./install.sh --recover` completes an interrupted transaction. |
| Uninstall | Run `./uninstall.sh --apply`; verify all owned packages are gone, both previous config files are byte-identical, and unrelated applets remain. Edit a config after install and confirm default refusal plus explicit `--restore-anyway` preservation; repeat uninstall and confirm it is idempotent. |

## 4. Required interruption and repeated-edit VM matrix

Perform these rows in the disposable VM only, with a fresh snapshot before each interruption. Record the installer PID, transaction ID, plasma process state and SHA-256 hashes; do not run them on the author's desktop.

| Scenario | Required action and evidence |
| --- | --- |
| Persisted stop request, incomplete stop | Start an install/uninstall, interrupt it after `stop_requested=true` but before `stop_complete=true`, leaving plasmashell running. Run the appropriate `--recover` command. Both config writes must occur only after plasmashell is verifiably stopped. |
| External shell restart | Repeat with `stop_complete=true`, then start plasmashell outside the transaction before recovery. Recovery must stop and reverify it again; it must not trust the old journal flag. |
| Failed stop | Force the VM's user-session stop to fail. Recovery must return an error, write neither config file and remove no package. Retry after the stop works. |
| Aborted removal | Make one owned package removal fail after config restoration. Recovery must attempt to restart plasmashell, preserve the failed transaction state, and succeed on a later retry. |
| Repeated config edits | After installation, write synthetic edit B to both config files and run default uninstall (must refuse and preserve B). Write distinct edit C to both files and run explicit `--restore-anyway`. Both B and C images must remain in `preserved_changes` with distinct hashes/paths; final config must equal the original A bytes. |
| Repeated package edits | Repeat B/refusal/C/override with a modified owned package. Both exact package images must be preserved and verified before the newest image is removed. |

For config evidence, compare the original and restored files with `sha256sum` and inspect `last-transaction.json` without printing personal content. For process evidence, use only the invoking user's session (`pgrep -a -u "$(id -u)" plasmashell` as a diagnostic, never as a broad kill command).

## 5. Synthetic downloads fixture

Create files with Python inside the VM so the fixture itself cannot interpret shell metacharacters:

```bash
python3 - <<'PY'
from pathlib import Path
downloads = Path.home() / "Downloads"
downloads.mkdir(parents=True, exist_ok=True)
for name in ("plain.txt", "space name.txt", "quote'\".txt", "semi;colon.txt", "unicode-ž.txt", "dollar$(not-a-command).txt"):
    (downloads / name).write_text("synthetic Sequoia VM fixture\n", encoding="utf-8")
PY
```

Use the configured XDG Downloads location if it differs. Do not include real personal filenames in screenshots or logs.

## 6. Screenshots and evidence

1. Use a synthetic wallpaper, synthetic window titles and a clean user with no account/app information visible.
2. Capture at least: full desktop/top bar, floating dock, applications list/grid/search, Downloads, About dialog, light theme, dark theme, and one small/HiDPI view.
3. Save originals outside the repository first. Inspect pixels and metadata with the VM's screenshot tool and `exiftool` or an equivalent tool. Remove metadata and personal content before any approved inclusion.
4. Record the exact Plasma/Qt versions, scaling, resolution, panel orientation, commands and pass/fail result for every matrix row.
5. Attach the fresh before/after comparison to the release audit. Do not substitute mock images or the historical showcase screenshots. Include the recovery and repeated-edit evidence from section 4; a static test pass is not a substitute for these runtime rows.

## 7. Release decision

A runtime pass requires every applicable row to pass or to have an explicitly accepted limitation. Until the matrix is completed, this is an experimental release; report runtime results with precise version and logs, free from personal identifiers.
