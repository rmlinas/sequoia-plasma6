#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 rmlinas
# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

TOKEN_RE = re.compile(r"^[0-9a-f]{64}$")
ICON_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+.-]{0,255}$")


def unescape(value):
    replacements = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}
    result = []
    index = 0
    while index < len(value):
        if value[index] == "\\" and index + 1 < len(value):
            following = value[index + 1]
            result.append(replacements.get(following, "\\" + following))
            index += 2
        else:
            result.append(value[index])
            index += 1
    return "".join(result)


def parse_desktop(path):
    values = {}
    group = None
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return values
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1]
            continue
        if group != "Desktop Entry" or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = unescape(value.strip())
    return values


def data_directories():
    home = os.environ.get("XDG_DATA_HOME")
    if home:
        yield Path(home)
    else:
        yield Path.home() / ".local" / "share"
    dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")
    for directory in dirs.split(":"):
        if directory:
            yield Path(directory)


def desktop_files():
    seen = set()
    for base in data_directories():
        applications = base / "applications"
        if not applications.is_dir():
            continue
        for root, directories, files in os.walk(applications, followlinks=False):
            directories.sort()
            for filename in sorted(files):
                if not filename.endswith(".desktop"):
                    continue
                path = Path(root) / filename
                try:
                    relative = path.relative_to(applications)
                except ValueError:
                    continue
                desktop_id = str(relative).replace(os.sep, "-")
                if desktop_id in seen:
                    continue
                seen.add(desktop_id)
                yield desktop_id, path


def truthy(value):
    return value.strip().lower() == "true"


def localized(values, key):
    language = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "en"
    language = language.split(".", 1)[0]
    candidates = [language, language.split("_", 1)[0], "en"]
    for candidate in candidates:
        for suffix in (f"{key}[{candidate}]", f"{key}[{candidate.split('@', 1)[0]}]"):
            if values.get(suffix):
                return values[suffix]
    return values.get(key, "")


def visible(values, desktop_id):
    if values.get("Type", "Application") != "Application":
        return False
    if truthy(values.get("Hidden", "false")) or truthy(values.get("NoDisplay", "false")):
        return False
    if truthy(values.get("DBusActivatable", "false")):
        return False
    current = {item for item in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if item}
    only = {item for item in values.get("OnlyShowIn", "").split(";") if item}
    not_show = {item for item in values.get("NotShowIn", "").split(";") if item}
    if only and not current.intersection(only):
        return False
    if current.intersection(not_show):
        return False
    try_exec = values.get("TryExec", "").strip()
    if try_exec and not resolve_executable(try_exec):
        return False
    return bool(desktop_id)


def resolve_executable(value):
    value = value.strip()
    if not value or "\0" in value:
        return None
    if os.path.isabs(value):
        if os.path.isfile(value) and os.access(value, os.X_OK):
            return value
        return None
    return shutil.which(value)


def expand_exec(values, path, name):
    if truthy(values.get("DBusActivatable", "false")):
        return None
    try:
        arguments = shlex.split(values.get("Exec", ""), posix=True)
    except ValueError:
        return None
    expanded = []
    for argument in arguments:
        if argument in ("%f", "%F", "%u", "%U"):
            continue
        if argument == "%i":
            icon = values.get("Icon", "")
            if icon:
                expanded.extend(["--icon", icon])
            continue
        if argument == "%c":
            expanded.append(name)
            continue
        if argument == "%k":
            expanded.append(str(path))
            continue
        result = []
        index = 0
        valid = True
        while index < len(argument):
            if argument[index] != "%":
                result.append(argument[index])
                index += 1
                continue
            if index + 1 >= len(argument):
                valid = False
                break
            code = argument[index + 1]
            if code == "%":
                result.append("%")
                index += 2
                continue
            valid = False
            break
        if not valid:
            return None
        if result:
            expanded.append("".join(result))
    if not expanded:
        return None
    executable = resolve_executable(expanded[0])
    if not executable:
        return None
    expanded[0] = executable
    if truthy(values.get("Terminal", "false")):
        terminal = shutil.which("konsole") or shutil.which("xterm")
        if terminal is None:
            return None
        expanded = [terminal, "-e", *expanded]
    return expanded


def record(desktop_id, path, values):
    name = localized(values, "Name") or path.stem
    icon = values.get("Icon", "")
    if not ICON_RE.fullmatch(icon):
        icon = ""
    return {
        "id": desktop_id,
        "token": hashlib.sha256(desktop_id.encode("utf-8")).hexdigest(),
        "name": name,
        "icon": icon,
        "categories": [item for item in values.get("Categories", "").split(";") if item],
        "keywords": localized(values, "Keywords"),
    }


def entries():
    for desktop_id, path in desktop_files():
        values = parse_desktop(path)
        if not visible(values, desktop_id):
            continue
        name = localized(values, "Name") or path.stem
        if not expand_exec(values, path, name):
            continue
        yield desktop_id, path, values, name, record(desktop_id, path, values)


def discover():
    apps = [item[4] for item in entries()]
    apps.sort(key=lambda item: (item["name"].casefold(), item["id"]))
    return {"schema": 1, "apps": apps}


def launch(token):
    if not TOKEN_RE.fullmatch(token):
        return 2
    for desktop_id, path, values, name, item in entries():
        if item["token"] != token:
            continue
        arguments = expand_exec(values, path, name)
        if not arguments:
            return 4
        working_directory = values.get("Path", "")
        cwd = working_directory if os.path.isabs(working_directory) and os.path.isdir(working_directory) else None
        try:
            subprocess.Popen(
                arguments,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                start_new_session=True,
            )
        except OSError:
            return 4
        print(json.dumps({"launched": True, "name": name}, ensure_ascii=True))
        return 0
    return 3


def main(argv):
    if len(argv) == 2 and argv[1] == "discover":
        print(json.dumps(discover(), ensure_ascii=True))
        return 0
    if len(argv) == 3 and argv[1] == "launch":
        return launch(argv[2])
    print("usage: app_driver.py discover | launch <token>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
