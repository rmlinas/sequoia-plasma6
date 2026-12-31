# Sequoia-inspired widgets for KDE Plasma 6

An unofficial, macOS Sequoia-inspired widget collection for KDE Plasma 6. Includes a floating dock, menu bar, applications and downloads stacks, window title, clock and transactional user-level installer. It is not an Apple product or an operating-system transformation.

**Experimental release (v0.1.0-alpha).** 34 automated tests pass, including mocked install, rollback and recovery. The target is Plasma 6.6+, but actual Plasma/QML loading, installation and removal have not yet been verified in a running Plasma session. Try this in a disposable VM or separate test profile first; do not apply the layout to a desktop you depend on. Contributions and runtime reports are welcome.

## Features

| Area | Implementation |
| --- | --- |
| System menu | Full system menu with About, System Profile, Settings, Discover, System Monitor, Sleep, Restart, Shut Down, Lock, and Log Out actions. Unavailable fixed commands are disabled. |
| Information dialog | A standalone QML About dialog shows runtime platform, Qt and screen information. **More Info** opens the native KInfoCenter for detected hardware details. |
| Applications stack | Dynamic freedesktop/XDG application discovery, localized names and keywords, search, one-column/two-column/grid views, and a Utilities folder. The original dimensions and animations are retained. |
| Safe application launching | The Python helper parses desktop entries and launches an argument vector with `subprocess.Popen`, never `shell=True`. QML sends only a SHA-256 token, not an Exec string or file name. Terminal entries fail closed without konsole/xterm; unknown field codes and DBus-activatable entries are not launched through an incomplete Exec fallback. |
| Downloads stack | Uses the configured XDG Downloads location, packaged folder artwork, common MIME icon mappings, and `Qt.openUrlExternally(model.fileUrl)`. No shell interpolation of file names. |
| Floating dock | Namespaced KDE Task Manager based dock with running-application indicators, a floating rounded background, and a separate bottom floating panel when layout installation is applied. |
| Window title | Clean Window Title Reborn upstream code under a namespaced ID, with the theme's bold 13 px title defaults. |
| Top bar | System menu, window title, native Global Menu, clock/date, native System Tray indicators, and separators. |
| Clock | `h:mm AP` time and `ddd d MMM` date, with a calendar in the expanded representation. |
| Separator | Etched horizontal and vertical separators with theme-aware light/dark colors. |
| Appearance | Kirigami theme colors replace hardcoded white text and dark-only surfaces. No SF font binaries are bundled. |

See [PARITY.md](PARITY.md) for the component-by-component source and verification matrix.

## Original project showcase

These are genuine screenshots from the author's earlier working desktop, not generated mockups. They show the visual inspiration and original behavior; the experimental release has a different default dock placement and excludes some of the original branding, fonts and private hardware configuration. They are **not** evidence that the current installer or all seven widgets have been tested in Plasma 6.6.

![Original desktop with top menu bar and vertical dock](docs/showcase/desktop.png)

| Detail | Screenshot |
| --- | --- |
| Dock | [View original dock](docs/showcase/dock.png) |
| Menu bar | [View original menu bar](docs/showcase/menubar.png) |
| About dialog | [View original About dialog](docs/showcase/about_this_mac.png) |

Screenshots are documentary illustrations only; visible third-party marks and wallpaper are not included as installable assets or claimed under this project's software license. Text metadata was stripped without changing the displayed pixels.

## Requirements

- KDE Plasma 6.6 or newer is the **target**, because the bundled Window Title Reborn and Task Manager sources are Plasma 6.6 upstream snapshots. Other Plasma 6 versions are not claimed to work.
- Python 3 and `kpackagetool6` for installation.
- Plasma's Qt Quick, Kirigami, Plasma, Task Manager, and FolderListModel QML modules.
- Native `org.kde.plasma.appmenu` and `org.kde.plasma.systemtray` applets for the top bar. The Task Manager dock also uses Plasma's compiled Task Manager runtime module.
- `qml6` only when opening `contents/ui/AboutDialog.qml` directly for a standalone runtime test.
- WhiteSur KDE and WhiteSur icon themes are optional visual dependencies, not downloaded or installed by this helper. See [THIRD_PARTY.md](THIRD_PARTY.md) for reviewed upstream revisions and license notices.

No root, sudo, kernel, GRUB, udev, input, font, or hardware tuning is performed.

## Install

From this directory:

```bash
./install.sh                 # dry run; no writes
./install.sh --apply         # install packages and apply the backed-up layout
./install.sh --apply --no-layout  # install packages only
```

The installer refuses root and existing package destinations. It also refuses to duplicate existing Sequoia layout entries. A transaction backup is stored under `${XDG_CONFIG_HOME:-~/.config}/sequoia-plasma6/backups/`; `last-transaction.json` is a write-ahead, per-step journal with ownership flags, SHA-256 checksums and exact backups of both Plasma config files.

The layout step uses the Plasma 6.6 split contract: appletsrc contains `[Containments][id]`, applets and `AppletOrder`; `plasmashellrc` contains `[PlasmaViews][Panel N]`, `Defaults`, and existing screen-size groups. It selects an existing panel, makes it the top panel, reuses a native appmenu/System Tray instead of duplicating it, and creates a separate floating bottom dock panel. It does not invent a panel when no layout exists: applying the layout then stops with an error; `--no-layout` remains available for package-only installation.

When plasmashell is running, the default apply path stops it before editing and starts it again afterward. This avoids a live shell overwriting the edited files on exit. Use `--no-restart` to refuse a running shell and perform the operation with Plasma offline. No system-wide service or root operation is used.

If an install is interrupted or a rollback fails, recover it with:

```bash
./install.sh --recover
# or, after an interrupted uninstall:
./uninstall.sh --recover
```

To remove the theme and restore the saved layout:

```bash
./uninstall.sh               # dry run
./uninstall.sh --apply       # verify, restore both configs, then remove owned packages
```

Uninstall refuses to overwrite a config file or package changed after installation. Every distinct changed content hash is preserved as a fsync/hash-verified image under the transaction backup and recorded in `preserved_changes`; an explicit `./uninstall.sh --apply --restore-anyway` (or the same option with `--recover`) authorizes restoration while retaining all earlier and newest copies. Recovery revalidates the actual plasmashell session before every config mutation and aborts if the session cannot be verified. Repeating uninstall is safe. Repeating install without uninstalling is deliberately refused; this is safer than overwriting a user's existing theme.

## Verification status

The authoring sandbox does not contain Plasma 6, Qt/QML runtime tools, `kpackagetool6`, or `kwriteconfig6`. Therefore:

- Static Python and shell checks, desktop-entry driver tests, mock package installation, conflict refusal, partial/crash recovery, live-shell state-machine tests, per-hash preservation, layout restoration, and uninstall tests are available in `tests/` (**34/34 PASS** in the authoring sandbox).
- Real QML loading, actual `kpackagetool6` installation, panel rendering, application launching through Plasma, visual parity, screen scaling, and real screenshots are **not verified**.
- Four original, visually reviewed screenshots are included as a historical showcase. Fresh runtime screenshots must still be captured in a disposable Plasma 6 VM using synthetic applications and files.

Follow [VM-TEST.md](VM-TEST.md) for the reproducible isolated runtime procedure. Do not interpret the mock test result as a Plasma runtime pass.

## Known limitations

- Apple logo, Safari, Antigravity, and other unverified Apple-branded assets are not distributed. The system menu currently uses the KDE start-here icon as a safe fallback; this is a remaining visual-parity difference.
- Apple SF fonts are not bundled or downloaded. The candidate uses the installed system font; exact SF typography is not claimed.
- The native Control Centre toggle is not separately reimplemented. Native System Tray provides status indicators where the running Plasma installation supplies them.
- Global application menus depend on the platform appmenu service and compatible applications.
- The custom desktop-entry driver intentionally skips `DBusActivatable=true` entries rather than guessing their D-Bus service semantics. Native KService/KIO activation remains a Plasma VM verification item; terminal-only entries are hidden when neither konsole nor xterm is available.
- The dock's default pinned launchers are fixed, generic KDE entries. Users can change them through Task Manager's normal launcher controls.
- Exact pixel parity, all screen sizes, HiDPI, vertical panels, missing modules, and rollback in a live Plasma session remain release-gate checks. If the invoking Plasma session cannot be verified, the installer fails closed rather than risking a live-config write.
- The two original folder SVGs are included under GPL-3.0 with the author's explicit permission; see [THIRD_PARTY.md](THIRD_PARTY.md).
- This experimental release is not a claim of full visual or runtime parity. The original screenshots show the earlier implementation; they are not current install results.

## License and credits

Original adapted widget code and the two reviewed folder SVGs: Copyright 2026 rmlinas, GPL-3.0-or-later; see [LICENSE](LICENSE).

- KDE Plasma Desktop Task Manager: upstream `v6.6.0`, commit `e7ff5e6be3ea897b344d5df3b94db68b7c27de55`; GPL-2.0-or-later and LGPL-2.0-or-later notices are retained per file. See `third-party/plasma-desktop/`.
- Window Title Reborn: upstream `v1.0.0-plasma6.6`, commit `7eecb8464db331e34090b9e2a567d3f4435e4038`; GPL-3.0-or-later. See `third-party/window-title-reborn/`.
- Optional WhiteSur KDE and icon themes: GPL-3.0; exact reviewed revisions and asset-review requirements are recorded in [THIRD_PARTY.md](THIRD_PARTY.md).

Independent and not affiliated with or endorsed by Apple, KDE e.V., WhiteSur authors, or third-party widget authors. macOS and Sequoia are Apple names used only to describe the visual inspiration.
