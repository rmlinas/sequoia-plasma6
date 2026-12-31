#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 rmlinas
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == "--recover" ]]; then
  shift
  exec python3 "$src/sequoia_install.py" recover "$@"
fi
exec python3 "$src/sequoia_install.py" uninstall "$@"
