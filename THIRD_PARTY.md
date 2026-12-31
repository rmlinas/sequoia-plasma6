# Provenance, licenses and third-party revisions

## Original adapted source

- Original custom widgets and folder artwork: rmlinas.
- Original root notice: GPL-3.0-or-later, Copyright 2026 rmlinas. Full text: `LICENSE`.
- Adapted custom QML/JavaScript and folder SVGs are distributed under the project license, except where upstream licenses apply. No private Git history, hardware scripts, personal launchers, SF fonts or standalone Apple, Safari or Antigravity assets are included. Historical screenshots are documentary illustrations, separate from installable assets.

The following source files were reviewed as vector-only artwork without embedded raster images or external asset references:

- `macos_applications_folder.svg`
- `macos_downloads_folder.svg`

They are packaged under each applet's `contents/icons/` directory and loaded with `Qt.resolvedUrl`. Distribution rights for both folder SVGs have been explicitly confirmed.

### Folder SVG redistribution status: confirmed

On 2026-12-31, the owner explicitly confirmed distribution rights under GPL-3.0 for both folder SVG files. They are included in this release. This confirmation covers only those two SVGs, not unrelated Apple branding or fonts.

## KDE Plasma Desktop Task Manager

- Upstream: https://github.com/KDE/plasma-desktop
- Reviewed tag: `v6.6.0`
- Reviewed commit: `e7ff5e6be3ea897b344d5df3b94db68b7c27de55`
- Source directory: `applets/taskmanager/`
- Candidate: `plasmoids/io.github.rmlinas.sequoia.dock/`
- Licenses: GPL-2.0-or-later and LGPL-2.0-or-later according to the upstream SPDX headers. The upstream notices are retained in every copied file.
- License texts: `third-party/plasma-desktop/LICENSES/`.
- Local changes: namespaced plugin ID/metadata, a rounded floating background, and replacement of the icons-only plugin check with the namespaced ID. Official Plasma Task Manager imports remain runtime dependencies; the official system package is not overwritten.

## Window Title Reborn

- Upstream: https://github.com/ShrekBytes/window-title-reborn
- Reviewed tag: `v1.0.0-plasma6.6`
- Reviewed commit: `7eecb8464db331e34090b9e2a567d3f4435e4038`
- Candidate: `plasmoids/io.github.rmlinas.sequoia.window-title/`
- License: GPL-3.0-or-later; upstream notice: `third-party/window-title-reborn/LICENSE`.
- Local changes: namespaced plugin ID/metadata and bold 13 px / 17 px icon defaults. The clean upstream files replace the earlier author's modified menu and machine-specific paths.
- Requirement: Plasma 6.6 or newer, as declared by upstream.

## Optional WhiteSur dependencies

WhiteSur is not bundled, downloaded, or automatically installed by the candidate. The QML uses standard icon names so an independently installed WhiteSur icon theme can supply them.

| Component | Upstream | Reviewed revision | License / review state |
| --- | --- | --- | --- |
| WhiteSur KDE | https://github.com/vinceliuice/WhiteSur-kde | `cf4df59ce91004f7ea39358b1b8ff917d5c329f7` | GPL-3.0; optional dependency only. Review each installed asset and notice before distribution. |
| WhiteSur icon theme | https://github.com/vinceliuice/WhiteSur-icon-theme | `73d8040da51a9ed74e47c7366e7e9ff437601a5c` | GPL-3.0; optional dependency only. Review each installed asset and notice before distribution. |

These revisions were read from the official upstream repositories during this task. They are not claims that a particular WhiteSur release was runtime-tested. WhiteSur branding selectors and Apple trademark assets require separate review and are not endorsed by this candidate.

## Native KDE components

The top bar uses the distribution's `org.kde.plasma.appmenu` and `org.kde.plasma.systemtray` applets. Their code is not copied into this candidate. The dock uses Plasma's compiled Task Manager runtime module. Their licenses remain with the installed KDE packages; no KDE Control Centre code is redistributed here.

## Excluded assets and fonts

- Apple SF Pro, SF Pro Display, SF Pro Text and SF Mono binaries: not included and not downloaded. Apple's font page and the actual font license must be reviewed before any future inclusion.
- `apple-logo.svg`, `safari.svg`, `antigravity.svg`: not included because redistribution permission, trademark treatment and asset provenance have not been established.
- Personal desktop files: not included. Four genuine historical screenshots are retained under `docs/showcase/` with the owner's approval; text metadata removed, pixels unchanged. The About screenshot shows generic model/component specifications from the earlier desktop; no unique device serial, account identifier or private filename is visible. Third-party marks and wallpaper shown in the historical illustrations are not licensed as standalone assets or installed. Fresh VM screenshots remain outstanding for the stable-release roadmap.
- Hardware/kernel/GRUB/udev/input tuning: not included in the appearance installer.

## Release status

This experimental release retains all applicable upstream notices; historical screenshots are illustrations only. Real Plasma runtime and rollback validation remain outstanding.
