# Sequoia visual and functional parity matrix

This matrix compares the earlier author implementation with the experimental public widget collection. Original screenshots provide historical visual context.

Status meanings:

- **Implemented—static/mock**: code and isolated checks exist; live Plasma behavior is not verified.
- **Native dependency**: supplied by the installed Plasma distribution, not copied into this candidate.
- **Excluded**: intentionally omitted for privacy, safety, trademark, or license reasons.
- **Blocked**: requires a disposable Plasma 6 runtime or a separate rights/provenance decision.

| Original component | Source evidence | Candidate implementation | Parity / verification |
| --- | --- | --- | --- |
| Apple/system menu and hit box | `plasmoids/org.kde.plasma.applemenu/` | `io.github.rmlinas.sequoia.system-menu` | Full original action set restored with fixed-command allowlist and unavailable-command disabling. Compact hover/click treatment retained. **Implemented—static/mock**; Apple logo remains **excluded**. |
| About This Mac / system information | `apps/about-this-mac/` | `system-menu/contents/ui/AboutDialog.qml` plus native KInfoCenter | Original 530×335 dialog proportions, capsule button, separators and hierarchy retained. Hardware is detected at runtime by KInfoCenter instead of hardcoded. **Implemented—static/mock**; live dialog test **blocked**. |
| Applications Dock stack | `plasmoids/org.kde.plasma.macosapplications/` | `io.github.rmlinas.sequoia.applications` | Original list1/list2/grid dimensions, search pill, view switcher, Utilities navigation, hover colors and animations retained; containment-bounds clamping and overflow Flickable cover small screens. Personal app inventory replaced by dynamic XDG discovery. **Implemented—static/mock**. |
| Application search and launch | Original `apps.js`, `scan_apps.py`, executable DataSource | `contents/scripts/app_driver.py` and QML token launcher | Search includes localized names/keywords. Visibility, TryExec, literal `%%`, strict field-code rejection, terminal fail-closed behavior and user overrides are handled. DBus-activatable entries are skipped rather than given guessed Exec semantics. Launch uses an argument vector, never a shell. Driver tests pass; native KService/KIO and Plasma launch tests **blocked**. |
| Downloads stack | `plasmoids/org.kde.plasma.macosdownloads/` | `io.github.rmlinas.sequoia.downloads` | 320×480 stack, packaged blue folder SVG, chronological FolderListModel and empty/error states retained. XDG Downloads and Qt URL opening replace hardcoded paths and `xdg-open`. **Implemented—static/mock**. |
| Downloads icons/timestamps | Original README and QML | Common suffix-to-icon mapping and FolderListModel dates | `iconName` is not a Qt FolderListModel role and was removed. Common MIME icons and fallback are implemented; exact original timestamp presentation was not present in the source QML. **Implemented—static/mock**. |
| Etched separators | `plasmoids/org.kde.plasma.macosseparator/` | `io.github.rmlinas.sequoia.separator` | Original 2 px highlight/shadow construction and horizontal/vertical orientation retained, with Kirigami light/dark colors. **Implemented—static/mock**. |
| Floating Dock and running dots | `plasmoids/org.kde.plasma.taskmanager/` and original layout notes | `io.github.rmlinas.sequoia.dock` plus floating bottom panel | Clean KDE Task Manager v6.6.0 QML, namespaced ID, running indicators, launcher controls and a rounded floating background. **Implemented—static/mock**; compiled Plasma module and live dock test **blocked**. |
| Active window title | `plasmoids/org.kde.plasma.windowtitlereborn/` | `io.github.rmlinas.sequoia.window-title` | Replaced the owner-modified copy with clean Window Title Reborn v1.0.0-plasma6.6. Namespaced ID, active title/icon, actions, tooltips and configuration retained; bold 13 px defaults. **Implemented—static/mock**; Plasma 6.6 runtime **blocked**. |
| Global application menu | Original unified menubar description | Native `org.kde.plasma.appmenu` in top layout | Uses the platform implementation rather than an unverified third-party copy. **Native dependency**; appmenu service and live menu test **blocked**. |
| Clock and date | Original `scripts/setup-layout.sh` clock settings | `io.github.rmlinas.sequoia.clock` | Exact `h:mm AP` and `ddd d MMM` formats plus expanded calendar. **Implemented—static/mock**; locale and live rendering test **blocked**. |
| Status indicators / Control Centre | Original unified menubar description | Native `org.kde.plasma.systemtray` and Task Manager audio indicators | Status icons come from the running Plasma installation. A separate Control Centre toggle is **not implemented**; this remains a partial parity item. |
| Light and dark appearance | Original hardcoded dark QML and SF typography | Kirigami theme colors in custom QML | Hardcoded white text and dark surfaces replaced with theme colors. **Implemented—static/mock**; actual light/dark screenshots **blocked**. |
| Original folder artwork | `icons/macos_applications_folder.svg`, `icons/macos_downloads_folder.svg` | `contents/icons/` in the two stack packages | Reviewed vector-only author assets, no embedded raster or external workspace path; loaded with `Qt.resolvedUrl`. **Implemented—static/mock**; redistribution permission confirmed for both folder SVGs. |
| Apple/Safari/Antigravity artwork | `icons/apple-logo.svg`, `safari.svg`, `antigravity.svg` | Not included | Redistribution permission and trademark/asset provenance are not established. **Excluded**; safe fallback icon remains a visual difference. |
| SF Pro / SF Mono typography | Original font downloader and QML | Not included; installed system font | No unverified font binaries or third-party mirrors. **Excluded** for license safety; exact typography parity remains **blocked**. |
| Personal desktop launchers and private links | `desktop-entries/`, hardcoded paths and account-like metadata | Removed | Dynamic application discovery and generic fixed launchers replace them. **Implemented—static/mock**. |
| Hardware, kernel, GRUB, udev and touchpad tuning | `hardware/`, original master installer | Not included | Outside a safe appearance-only installer. **Excluded intentionally**. |
| Top bar and floating dock layout | Original fixed-ID `scripts/setup-layout.sh` | `sequoia_install.py` layout transaction | Dynamic containment discovery, unique IDs, actual Plasma 6 `[Containments]` applet layout plus `plasmashellrc` `[PlasmaViews][Panel N]`/Defaults/screen groups, native applet reuse, coordinated plasmashell stop/start, and exact two-file backup/restore. Mock layout and shell-sync tests pass; live panel test **blocked**. |
| Installation, removal and rollback | Original overwrite/restart-based installer | `install.sh`, `uninstall.sh`, `sequoia_install.py` | Dry-run default, explicit apply, no root, conflict refusal, locked write-ahead journal, per-step ownership/checksums, session-scoped plasmashell quiescence, partial-install/crash recovery, exact two-file restore, and per-hash config/package preservation for repeated edits. Mock tests pass; real `kpackagetool6` and VM rollback **blocked**. |
| Showcase and before/after images | Four genuine original PNGs | `docs/showcase/` (historical examples, text metadata stripped) | Original design is illustrated; current candidate runtime and fresh VM screenshots remain **blocked**. |

## Source inventory summary

The source snapshot contains 80 tracked files: six custom applet directories, copied Task Manager and Window Title Reborn trees, an About dialog, desktop entries, five SVG files, four historical screenshots, hardware/kernel scripts, font/layout/backup scripts, installer/uninstaller, README and license. The candidate deliberately excludes hardware tuning, personal launchers, unverified installable Apple assets and SF fonts while retaining the appearance and interaction components listed above.

## Runtime validation roadmap

The experimental public release does not claim that the **blocked** items have passed. A stable release requires isolated Plasma 6.6 VM validation, actual install/rollback evidence and fresh screenshots.
