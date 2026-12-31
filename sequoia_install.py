#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 rmlinas
# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
import configparser
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import signal
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

PACKAGE_NAMES = (
    "system-menu",
    "applications",
    "downloads",
    "separator",
    "dock",
    "window-title",
    "clock",
)
PACKAGE_IDS = tuple(f"io.github.rmlinas.sequoia.{name}" for name in PACKAGE_NAMES)
TOP_APPLETS = (
    "io.github.rmlinas.sequoia.system-menu",
    "io.github.rmlinas.sequoia.window-title",
    "org.kde.plasma.appmenu",
    "io.github.rmlinas.sequoia.clock",
    "org.kde.plasma.systemtray",
    "io.github.rmlinas.sequoia.separator",
)
DOCK_APPLETS = (
    "io.github.rmlinas.sequoia.dock",
    "io.github.rmlinas.sequoia.separator",
    "io.github.rmlinas.sequoia.applications",
    "io.github.rmlinas.sequoia.downloads",
    "io.github.rmlinas.sequoia.separator",
)
CONFIG_FILES = (
    "plasma-org.kde.plasma.desktop-appletsrc",
    "plasmashellrc",
)
VIEW_KEYS = (
    "thickness",
    "floating",
    "floatingApplets",
    "alignment",
    "panelLengthMode",
    "panelVisibility",
    "panelOpacity",
    "transparent",
    "maxLength",
    "minLength",
    "offset",
)
ACTIVE_STATUSES = {
    "installing",
    "uninstalling",
    "rolling_back",
    "rollback_failed",
    "uninstall_failed",
    "recovery_failed",
}


class InstallError(RuntimeError):
    pass


def absolute_path(value, label):
    path = Path(value)
    if not path.is_absolute():
        raise InstallError(f"{label} must be absolute")
    return path


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def path_exists(path):
    return path.exists() or path.is_symlink()


def sha256_bytes(content):
    return hashlib.sha256(content).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def hash_path(path, include_volatile=False):
    if path.is_symlink():
        return "symlink:" + sha256_bytes(os.readlink(path).encode())
    if path.is_file():
        return "file:" + sha256_file(path)
    if not path.is_dir():
        return None
    digest = hashlib.sha256()
    for root, directories, files in os.walk(path, followlinks=False):
        directories[:] = sorted(name for name in directories if include_volatile or name != "__pycache__")
        files[:] = sorted(name for name in files if include_volatile or not name.endswith(".pyc"))
        for name in directories + files:
            item = Path(root) / name
            relative = item.relative_to(path).as_posix()
            if item.is_symlink():
                kind = "symlink:" + os.readlink(item)
            elif item.is_dir():
                kind = "directory"
            else:
                kind = "file:" + sha256_file(item)
            digest.update((relative + "\0" + kind + "\n").encode())
    return "tree:" + digest.hexdigest()


def fsync_directory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def atomic_write_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists():
            shutil.copymode(path, temporary)
        os.replace(temporary, path)
        fsync_directory(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_write(path, content):
    atomic_write_bytes(path, content.encode("utf-8"))


def fsync_tree(path):
    for root, _, files in os.walk(path, followlinks=False):
        for name in files:
            item = Path(root) / name
            if item.is_symlink():
                continue
            with item.open("rb") as stream:
                os.fsync(stream.fileno())
        fsync_directory(Path(root))


def copy_atomic(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=destination.name + ".", dir=destination.parent)
    os.close(descriptor)
    try:
        shutil.copyfile(source, temporary)
        shutil.copymode(source, temporary)
        with open(temporary, "rb") as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        fsync_directory(destination.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def remove_path(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def new_parser():
    parser = configparser.RawConfigParser(
        strict=False,
        interpolation=None,
        delimiters=("=",),
        comment_prefixes=("#",),
        allow_no_value=True,
        empty_lines_in_values=True,
    )
    parser.optionxform = str
    return parser


def read_parser(path):
    parser = new_parser()
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            parser.read_file(stream)
    return parser


def parser_text(parser):
    output = io.StringIO()
    parser.write(output)
    return output.getvalue()


def containment_section(containment_id):
    return f"Containments][{containment_id}"


def applets_section(containment_id):
    return f"Containments][{containment_id}][Applets"


def applet_section(containment_id, applet_id):
    return f"Containments][{containment_id}][Applets][{applet_id}"


def configuration_section(containment_id, applet_id, group):
    return f"Containments][{containment_id}][Applets][{applet_id}][Configuration][{group}"


def panel_view_section(panel_id):
    return f"PlasmaViews][Panel {panel_id}"


def numeric_ids(parser):
    result = []
    for section in parser.sections():
        result.extend(int(value) for value in re.findall(r"\[(\d+)", section))
    return result


def next_id(parser):
    return max(numeric_ids(parser), default=0) + 1


def panel_ids(parser):
    result = []
    for section in parser.sections():
        match = re.fullmatch(r"Containments\]\[(\d+)", section)
        if match and (
            parser.get(section, "plugin", fallback="") == "org.kde.panel"
            or parser.get(section, "pluginId", fallback="") == "org.kde.panel"
        ):
            result.append(int(match.group(1)))
    return sorted(result)


def set_value(parser, section, key, value):
    if not parser.has_section(section):
        parser.add_section(section)
    parser.set(section, key, str(value))


def get_value(parser, section, key, fallback=""):
    return parser.get(section, key, fallback=fallback)


def applet_entries(parser, containment_id, plugin_id=None):
    prefix = applets_section(containment_id) + "]["
    result = []
    for section in parser.sections():
        if not section.startswith(prefix):
            continue
        match = re.fullmatch(re.escape(prefix) + r"(\d+)", section)
        if not match:
            continue
        if plugin_id is not None:
            plugin = parser.get(section, "plugin", fallback=parser.get(section, "pluginId", fallback=""))
            if plugin != plugin_id:
                continue
        result.append((int(match.group(1)), section))
    return sorted(result)


def add_applet(parser, containment_id, plugin_id, reuse=True):
    if reuse:
        existing = applet_entries(parser, containment_id, plugin_id)
        if len(existing) > 1:
            raise InstallError(f"Duplicate existing {plugin_id} applets in containment {containment_id}")
        if existing:
            return existing[0][0], False
    applet_id = next_id(parser)
    section = applet_section(containment_id, applet_id)
    set_value(parser, section, "plugin", plugin_id)
    set_value(parser, section, "immutability", 1)
    return applet_id, True


def set_applet_order(parser, containment_id, desired_ids):
    general = containment_section(containment_id) + "][General"
    old_order = [entry for entry in get_value(parser, general, "AppletOrder", fallback="").split(";") if entry]
    existing = {applet_id for applet_id, _ in applet_entries(parser, containment_id)}
    desired = list(dict.fromkeys(int(applet_id) for applet_id in desired_ids))
    ordered_existing = list(dict.fromkeys(int(entry) for entry in old_order if entry.isdigit() and int(entry) in existing))
    unrelated = [applet_id for applet_id in ordered_existing if applet_id not in desired]
    unrelated.extend(sorted(existing - set(unrelated) - set(desired)))
    ordered = desired + unrelated
    set_value(parser, general, "AppletOrder", ";".join(str(entry) for entry in ordered))


def set_applet_configuration(parser, containment_id, applet_id, group, values):
    section = configuration_section(containment_id, applet_id, group)
    for key, value in values.items():
        set_value(parser, section, key, value)


def clear_view_keys(parser, containment_id):
    general = containment_section(containment_id) + "][General"
    if parser.has_section(general):
        for key in VIEW_KEYS:
            parser.remove_option(general, key)


def create_panel(parser, location):
    containment_id = next_id(parser)
    section = containment_section(containment_id)
    for key, value in {
        "plugin": "org.kde.panel",
        "formfactor": 2,
        "location": location,
        "immutability": 1,
        "lastScreen": 0,
    }.items():
        set_value(parser, section, key, value)
    return containment_id


def layout_has_sequoia(parser):
    for section in parser.sections():
        plugin = parser.get(section, "plugin", fallback=parser.get(section, "pluginId", fallback=""))
        if plugin in PACKAGE_IDS:
            return True
    return False


def panel_screen_groups(parser, panel_id):
    parent = panel_view_section(panel_id)
    prefix = parent + "]["
    result = []
    for section in parser.sections():
        if not section.startswith(prefix):
            continue
        child = section[len(prefix):]
        if child == "Defaults" or re.fullmatch(r"(?:Horizontal|Vertical)\d+", child):
            result.append(section)
    return result


def configure_panel_view(parser, panel_id, thickness, floating, length_mode, maximum_length=None):
    parent = panel_view_section(panel_id)
    for key, value in {
        "floating": int(floating),
        "floatingApplets": int(floating),
        "panelVisibility": 0,
        "panelOpacity": 2,
        "panelLengthMode": length_mode,
        "alignment": 132,
    }.items():
        set_value(parser, parent, key, value)
    defaults = parent + "][Defaults"
    set_value(parser, defaults, "thickness", thickness)
    set_value(parser, defaults, "offset", 0)
    if length_mode == 2:
        set_value(parser, defaults, "length", maximum_length)
    elif parser.has_section(defaults):
        parser.remove_option(defaults, "length")
    groups = [defaults] + [group for group in panel_screen_groups(parser, panel_id) if not group.endswith("][Defaults")]
    for group in groups:
        set_value(parser, group, "offset", 0)
        if length_mode == 2:
            set_value(parser, group, "maxLength", maximum_length)
            set_value(parser, group, "minLength", 320)
        else:
            if parser.has_section(group):
                parser.remove_option(group, "maxLength")
                parser.remove_option(group, "minLength")
                parser.remove_option(group, "length")


def render_layout_files(applet_path, shell_path=None, require_panel=True):
    if shell_path is None:
        shell_path = applet_path.with_name("plasmashellrc")
    if not applet_path.exists():
        if require_panel:
            raise InstallError(f"No Plasma applet layout found: {applet_path}")
        return None, None, ["No Plasma applet layout found; package installation will not create a panel."]
    applets = read_parser(applet_path)
    shell = read_parser(shell_path)
    if layout_has_sequoia(applets):
        raise InstallError("Existing Sequoia layout entries found; uninstall or restore the previous transaction first")
    panels = panel_ids(applets)
    if not panels:
        if require_panel:
            raise InstallError("No existing Plasma panel found; refusing to guess a panel layout")
        return None, None, ["No existing Plasma panel found; package installation will not create a panel."]
    top_panel = next(
        (panel for panel in panels if get_value(applets, containment_section(panel), "location", fallback="") == "3"),
        panels[0],
    )
    top_section = containment_section(top_panel)
    set_value(applets, top_section, "location", 3)
    set_value(applets, top_section, "formfactor", 2)
    clear_view_keys(applets, top_panel)
    top_ids = []
    for plugin_id in TOP_APPLETS:
        applet_id, _ = add_applet(applets, top_panel, plugin_id, reuse=True)
        top_ids.append(applet_id)
    set_applet_order(applets, top_panel, top_ids)
    configure_panel_view(shell, top_panel, thickness=36, floating=False, length_mode=0)
    dock_panel = create_panel(applets, location=4)
    clear_view_keys(applets, dock_panel)
    dock_ids = []
    for plugin_id in DOCK_APPLETS:
        applet_id, _ = add_applet(applets, dock_panel, plugin_id, reuse=False)
        dock_ids.append(applet_id)
    set_applet_order(applets, dock_panel, dock_ids)
    dock_id = dock_ids[0]
    set_applet_configuration(applets, dock_panel, dock_id, "General", {
        "fill": "false",
        "launchers": "applications:systemsettings.desktop,applications:org.kde.discover.desktop,preferred://filemanager,preferred://browser",
        "groupingStrategy": 0,
        "separateLaunchers": "true",
    })
    configure_panel_view(shell, dock_panel, thickness=64, floating=True, length_mode=2, maximum_length=900)
    actions = [
        f"Top panel containment {top_panel}; new floating dock containment {dock_panel}",
        f"Panel view settings written to {shell_path.name}",
    ]
    return parser_text(applets), parser_text(shell), actions


def render_layout(applet_path, shell_path=None, require_panel=False):
    applets, shell, actions = render_layout_files(applet_path, shell_path, require_panel=require_panel)
    if shell_path is None:
        return applets, actions
    return applets, shell, actions


class Transaction:
    def __init__(self, source, config_home, data_home, allow_restart=True):
        self.source = Path(source)
        self.config_home = Path(config_home)
        self.data_home = Path(data_home)
        self.state_dir = self.config_home / "sequoia-plasma6"
        self.state_path = self.state_dir / "last-transaction.json"
        self.lock_path = self.state_dir / "transaction.lock"
        self.backups_root = self.state_dir / "backups"
        self.applet_layout = self.config_home / CONFIG_FILES[0]
        self.shell_config = self.config_home / CONFIG_FILES[1]
        self.allow_restart = allow_restart

    def package_target(self, package_id):
        if package_id not in PACKAGE_IDS:
            raise InstallError(f"Unknown package ID: {package_id}")
        return self.data_home / "plasma" / "plasmoids" / package_id

    def path_within(self, value, directory):
        try:
            Path(value).resolve().relative_to(Path(directory).resolve())
            return True
        except (OSError, ValueError, TypeError):
            return False

    def validate_preservation_journal(self, state, record, owner):
        entries = record.get("preserved_changes", [])
        if not isinstance(entries, list):
            raise InstallError(f"Transaction preservation journal is invalid for {owner}")
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                raise InstallError(f"Transaction preservation journal is invalid for {owner}")
            if not isinstance(entry.get("sha256"), str) or not re.fullmatch(r"(?:(?:file|tree|symlink):)?[0-9a-f]{64}", entry["sha256"]):
                raise InstallError(f"Transaction preservation hash is invalid for {owner}")
            preserved = Path(entry["path"])
            if preserved.name != owner or not self.path_within(preserved, state.get("backup", self.backups_root)):
                raise InstallError(f"Transaction preservation path is invalid for {owner}")

    def validate_state_shape(self, state):
        if state.get("schema") != 2:
            raise InstallError("Unsupported transaction state schema; no automatic changes were made")
        if state.get("status") not in ACTIVE_STATUSES | {"installed", "uninstalled", "rolled_back"}:
            raise InstallError("Transaction state has an invalid status")
        if state.get("operation") not in {"install", "uninstall", "recover"}:
            raise InstallError("Transaction state has an invalid operation")
        packages = state.get("packages")
        if not isinstance(packages, dict) or set(packages) != set(PACKAGE_IDS):
            raise InstallError("Transaction state has an invalid package list")
        for package_id, record in packages.items():
            if not isinstance(record, dict) or record.get("target") != str(self.package_target(package_id)):
                raise InstallError(f"Transaction state has an invalid target for {package_id}")
            if not isinstance(record.get("existed_before"), bool):
                raise InstallError(f"Transaction state has an invalid ownership flag for {package_id}")
            if record.get("state") not in {"pending", "installing", "installed", "failed", "removing", "remove_failed", "removed", "preexisting"}:
                raise InstallError(f"Transaction state has an invalid package step for {package_id}")
            if record.get("user_changes_backup"):
                preserved = record["user_changes_backup"]
                if not isinstance(preserved, str) or Path(preserved).name != package_id or not self.path_within(preserved, state.get("backup", self.backups_root)):
                    raise InstallError(f"Transaction state has an invalid preserved-package path for {package_id}")
            self.validate_preservation_journal(state, record, package_id)
        if state.get("backup") is not None and not isinstance(state.get("backup"), str):
            raise InstallError("Transaction state has an invalid backup path")
        if state.get("backup"):
            if not self.path_within(state["backup"], self.backups_root) or Path(state["backup"]).parent.resolve() != self.backups_root.resolve():
                raise InstallError("Transaction state has an invalid backup path")
        config = state.get("config")
        if not isinstance(config, dict) or not set(config).issubset(CONFIG_FILES):
            raise InstallError("Transaction state has an invalid config list")
        for filename, record in config.items():
            if not isinstance(record, dict) or record.get("path") != str(self.config_home / filename):
                raise InstallError(f"Transaction state has an invalid config path for {filename}")
            if any(key in record and record[key] is not None and not isinstance(record[key], str) for key in ("backup", "user_changes_backup")):
                raise InstallError(f"Transaction state has an invalid path value for {filename}")
            if record.get("backup"):
                backup = Path(record["backup"])
                if backup.name != filename or not self.path_within(backup, state.get("backup", self.backups_root)):
                    raise InstallError(f"Transaction state has an invalid backup for {filename}")
            if record.get("user_changes_backup"):
                preserved = Path(record["user_changes_backup"])
                if preserved.name != filename or not self.path_within(preserved, state.get("backup", self.backups_root)):
                    raise InstallError(f"Transaction state has an invalid preserved-file path for {filename}")
            self.validate_preservation_journal(state, record, filename)
        if not isinstance(state.get("steps"), list):
            raise InstallError("Transaction state has an invalid journal")

    def read_state(self):
        if not self.state_path.exists():
            return None
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise InstallError(f"Cannot read transaction state: {error}")
        if not isinstance(state, dict):
            raise InstallError("Transaction state is not an object")
        self.validate_state_shape(state)
        return state

    def write_state(self, state):
        state["updated_utc"] = utc_now()
        atomic_write(self.state_path, json.dumps(state, indent=2, sort_keys=True) + "\n")

    @contextmanager
    def locked(self):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+") as stream:
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise InstallError("Another Sequoia transaction is running; retry after it finishes") from error
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

    def new_state(self):
        return {
            "schema": 2,
            "transaction_id": uuid.uuid4().hex,
            "status": "installing",
            "operation": "install",
            "created_utc": utc_now(),
            "updated_utc": utc_now(),
            "packages": {
                package_id: {
                    "target": str(self.package_target(package_id)),
                    "existed_before": False,
                    "state": "pending",
                    "target_sha256": None,
                }
                for package_id in PACKAGE_IDS
            },
            "config": {},
            "backup": "",
            "layout_applied": False,
            "shell": {
                "was_running": False,
                "kind": "",
                "stop_requested": False,
                "stop_complete": False,
                "restarted": False,
            },
            "steps": [],
        }

    def record_step(self, state, event, **details):
        step = {"sequence": len(state.get("steps", [])) + 1, "event": event, "utc": utc_now()}
        step.update(details)
        state.setdefault("steps", []).append(step)
        self.write_state(state)

    def require_no_active_state(self):
        state = self.read_state()
        if state is None:
            return None
        status = state.get("status")
        if status in ACTIVE_STATUSES:
            raise InstallError(f"Transaction {state.get('transaction_id', '')} is {status}; run install.sh --recover or uninstall.sh --recover")
        if status == "installed":
            raise InstallError("An installed Sequoia transaction already exists; uninstall it before installing again")
        return state

    def ensure_targets_absent(self):
        for package_id in PACKAGE_IDS:
            target = self.package_target(package_id)
            if path_exists(target):
                raise InstallError(f"Existing package not overwritten: {target}")

    def preflight_install(self, apply_layout, require_panel=True):
        self.require_no_active_state()
        for package_id in PACKAGE_IDS:
            package = self.source / "plasmoids" / package_id
            if not (package / "metadata.json").is_file():
                raise InstallError(f"Missing package: {package_id}")
        self.ensure_targets_absent()
        for filename in CONFIG_FILES:
            path = self.config_home / filename
            if path.is_symlink():
                raise InstallError(f"Refusing to replace symbolic-link config file: {path}")
        if apply_layout:
            render_layout_files(self.applet_layout, self.shell_config, require_panel=require_panel)

    def create_backup(self, state):
        self.backups_root.mkdir(parents=True, exist_ok=True)
        backup = Path(tempfile.mkdtemp(prefix=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-"), dir=self.backups_root))
        state["backup"] = str(backup)
        state["config"] = {}
        self.write_state(state)
        for filename in CONFIG_FILES:
            source = self.config_home / filename
            record = {
                "path": str(source),
                "backup": "",
                "existed_before": False,
                "before_sha256": None,
                "installed_sha256": None,
                "restored_sha256": None,
                "touched": False,
                "layout_changed": False,
                "restored": False,
            }
            if source.is_symlink():
                raise InstallError(f"Refusing to replace symbolic-link config file: {source}")
            if source.exists():
                if not source.is_file():
                    raise InstallError(f"Config path is not a regular file: {source}")
                record["existed_before"] = True
                record["before_sha256"] = sha256_file(source)
                saved = backup / filename
                copy_atomic(source, saved)
                if sha256_file(saved) != record["before_sha256"]:
                    raise InstallError(f"Backup checksum mismatch: {source}")
                record["backup"] = str(saved)
            state["config"][filename] = record
            self.write_state(state)
        return backup

    def config_path(self, filename):
        if filename not in CONFIG_FILES:
            raise InstallError(f"Unknown config file in transaction: {filename}")
        return self.config_home / filename

    def current_config_hash(self, filename):
        path = self.config_path(filename)
        if path.is_symlink():
            raise InstallError(f"Config file became a symbolic link: {path}")
        if not path.exists():
            return None
        if not path.is_file():
            raise InstallError(f"Config path is not a regular file: {path}")
        return sha256_file(path)

    def write_layout(self, state, rendered):
        for filename, content in rendered.items():
            if content is None:
                continue
            record = state["config"][filename]
            record["touched"] = True
            record["layout_changed"] = True
            record["restored"] = False
            record["installed_sha256"] = sha256_bytes(content.encode("utf-8"))
            state["layout_applied"] = True
            self.record_step(state, "config_write_start", file=filename)
            path = self.config_path(filename)
            self.ensure_plasmashell_quiescent(state)
            atomic_write(path, content)
            self.ensure_plasmashell_quiescent(state)
            actual = self.current_config_hash(filename)
            if actual != record["installed_sha256"]:
                raise InstallError(f"Config checksum verification failed after writing {path}")
            self.record_step(state, "config_write_verified", file=filename, sha256=actual)

    def verify_layout_installed(self, state):
        errors = []
        for filename, record in state.get("config", {}).items():
            if not record.get("layout_changed"):
                continue
            self.ensure_plasmashell_quiescent(state)
            actual = self.current_config_hash(filename)
            if actual != record.get("installed_sha256"):
                errors.append(f"{filename}: expected {record.get('installed_sha256')}, found {actual}")
        if errors:
            raise InstallError("Layout postcondition failed: " + "; ".join(errors))

    def valid_package_target(self, package_id):
        target = self.package_target(package_id)
        if not target.is_dir() or target.is_symlink():
            return False
        metadata = target / "metadata.json"
        if not metadata.is_file():
            return False
        try:
            data = json.loads(metadata.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return data.get("KPlugin", {}).get("Id") == package_id

    def verify_packages_installed(self, state):
        errors = []
        for package_id, record in state["packages"].items():
            if record.get("state") != "installed":
                errors.append(f"{package_id}: not marked installed")
            elif not self.valid_package_target(package_id):
                errors.append(f"{package_id}: package target or metadata is invalid")
            elif hash_path(self.package_target(package_id)) != record.get("target_sha256"):
                errors.append(f"{package_id}: package checksum changed after installation")
        if errors:
            raise InstallError("Package postcondition failed: " + "; ".join(errors))

    def install_packages(self, state):
        tool = shutil.which("kpackagetool6")
        if tool is None:
            raise InstallError("Install kpackagetool6 from KDE Plasma 6 first")
        for package_id in PACKAGE_IDS:
            record = state["packages"][package_id]
            target = self.package_target(package_id)
            if path_exists(target):
                if record.get("state") == "pending":
                    record["existed_before"] = True
                    record["state"] = "preexisting"
                    self.write_state(state)
                raise InstallError(f"Existing package not overwritten: {target}")
            record["state"] = "installing"
            record["existed_before"] = False
            self.record_step(state, "package_install_start", package=package_id, target=str(target))
            package = self.source / "plasmoids" / package_id
            result = subprocess.run(
                [tool, "--type", "Plasma/Applet", "--install", str(package)],
                capture_output=True,
                text=True,
            )
            record["returncode"] = result.returncode
            if result.returncode != 0:
                record["state"] = "failed"
                self.write_state(state)
                detail = result.stderr.strip() or result.stdout.strip()
                raise InstallError(f"Install failed for {package_id}: {detail}")
            if not self.valid_package_target(package_id):
                record["state"] = "failed"
                self.write_state(state)
                raise InstallError(f"Install returned success but package target is invalid for {package_id}")
            record["state"] = "installed"
            record["target_sha256"] = hash_path(target)
            self.record_step(state, "package_install_verified", package=package_id, sha256=record["target_sha256"])

    def package_checksum_changed(self, package_id, record):
        target = self.package_target(package_id)
        expected = record.get("target_sha256")
        return bool(expected and path_exists(target) and hash_path(target) != expected)

    def preservation_entries(self, record):
        entries = record.setdefault("preserved_changes", [])
        if not isinstance(entries, list):
            raise InstallError("Transaction preservation journal is invalid")
        legacy = record.get("user_changes_backup")
        if legacy and not any(isinstance(entry, dict) and entry.get("path") == legacy for entry in entries):
            legacy_path = Path(legacy)
            if legacy_path.exists():
                digest = sha256_file(legacy_path) if legacy_path.is_file() and not legacy_path.is_symlink() else hash_path(legacy_path, include_volatile=True)
                if digest:
                    entries.append({"sha256": digest, "path": legacy})
        return entries

    def preservation_image_valid(self, entry, package=False):
        path = Path(entry["path"])
        if not path_exists(path):
            return False
        try:
            if package:
                return hash_path(path, include_volatile=True) == entry["sha256"]
            return path.is_file() and not path.is_symlink() and sha256_file(path) == entry["sha256"]
        except OSError:
            return False

    def record_preservation(self, state, record, entry, event, **details):
        entries = self.preservation_entries(record)
        for index, existing in enumerate(entries):
            if existing.get("sha256") == entry["sha256"]:
                if existing["path"] != entry["path"]:
                    entries[index] = entry
                    record["user_changes_backup"] = entry["path"]
                    record["user_changes_sha256"] = entry["sha256"]
                    self.record_step(state, event, sha256=entry["sha256"], path=entry["path"], **details)
                    return entry
                record["user_changes_backup"] = existing["path"]
                record["user_changes_sha256"] = existing["sha256"]
                self.write_state(state)
                return existing
        entries.append(entry)
        record["user_changes_backup"] = entry["path"]
        record["user_changes_sha256"] = entry["sha256"]
        self.record_step(state, event, sha256=entry["sha256"], path=entry["path"], **details)
        return entry

    def preserve_package(self, state, package_id, record):
        target = self.package_target(package_id)
        if not path_exists(target):
            return None
        current_hash = hash_path(target, include_volatile=True)
        destination = Path(state["backup"]) / "user-changes" / uuid.uuid4().hex / package_id
        for existing in self.preservation_entries(record):
            if existing.get("sha256") == current_hash and self.preservation_image_valid(existing, package=True):
                return self.record_preservation(state, record, existing, "package_preserve_verified", package=package_id)
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            if target.is_dir() and not target.is_symlink():
                shutil.copytree(target, destination, symlinks=True)
                fsync_tree(destination)
            elif target.is_symlink():
                destination.symlink_to(os.readlink(target), target_is_directory=target.is_dir())
            elif target.is_file():
                atomic_write_bytes(destination, target.read_bytes())
            else:
                raise InstallError(f"Unsupported package target type: {target}")
            if hash_path(target, include_volatile=True) != current_hash or hash_path(destination, include_volatile=True) != current_hash:
                raise InstallError(f"Package changed while preserving {package_id}")
        except BaseException:
            if path_exists(destination):
                remove_path(destination)
            raise
        entry = {"sha256": current_hash, "path": str(destination)}
        return self.record_preservation(state, record, entry, "package_preserve_verified", package=package_id)

    def prepare_package_restore(self, state, force=False):
        errors = []
        for package_id, record in state["packages"].items():
            if record.get("state") not in {"installed", "removing", "remove_failed"}:
                continue
            if not self.package_checksum_changed(package_id, record):
                continue
            try:
                self.preserve_package(state, package_id, record)
            except (OSError, InstallError) as error:
                errors.append(f"{package_id}: cannot preserve changed package: {error}")
                continue
            if not force:
                errors.append(f"{package_id} changed after installation; refusing to remove user edits")
        if errors or force:
            self.write_state(state)
        return errors

    def remove_package(self, package_id, record, partial_install=False):
        if record.get("existed_before", False):
            record["state"] = "preexisting"
            return None
        target = self.package_target(package_id)
        if not path_exists(target):
            record["state"] = "removed"
            record["target_sha256"] = None
            return None
        tool = shutil.which("kpackagetool6")
        result = None
        if tool is not None:
            result = subprocess.run(
                [tool, "--type", "Plasma/Applet", "--remove", package_id],
                capture_output=True,
                text=True,
            )
        if path_exists(target) and not record.get("existed_before", False) and (result is None or result.returncode == 0 or partial_install):
            try:
                remove_path(target)
            except OSError as error:
                return f"{package_id}: cannot remove partial target {target}: {error}"
        if path_exists(target):
            detail = ""
            if result is not None:
                detail = result.stderr.strip() or result.stdout.strip()
            return f"{package_id}: package target remains after removal {detail}".rstrip()
        record["state"] = "removed"
        record["target_sha256"] = None
        return None

    def remove_packages(self, state, force=False):
        errors = []
        for package_id in reversed(PACKAGE_IDS):
            record = state["packages"][package_id]
            if record.get("existed_before", False):
                continue
            if record.get("state") not in {"installing", "failed", "installed", "removing", "remove_failed"}:
                continue
            if state.get("layout_applied") or state.get("status") in ACTIVE_STATUSES:
                try:
                    self.ensure_plasmashell_quiescent(state)
                except InstallError as error:
                    record["state"] = "remove_failed"
                    self.write_state(state)
                    errors.append(f"{package_id}: cannot establish Plasma quiescence: {error}")
                    continue
            if self.package_checksum_changed(package_id, record):
                try:
                    self.preserve_package(state, package_id, record)
                except (OSError, InstallError) as error:
                    record["state"] = "remove_failed"
                    self.write_state(state)
                    errors.append(f"{package_id}: cannot preserve changed package: {error}")
                    continue
                if not force:
                    record["state"] = "remove_failed"
                    self.write_state(state)
                    errors.append(f"{package_id} changed after installation; refusing to remove user edits")
                    continue
            partial_install = record.get("state") in {"installing", "failed"} or record.get("target_sha256") is None
            record["state"] = "removing"
            self.record_step(state, "package_remove_start", package=package_id, target=str(self.package_target(package_id)))
            error = self.remove_package(package_id, record, partial_install=partial_install)
            if error:
                record["state"] = "remove_failed"
                self.write_state(state)
                errors.append(error)
            else:
                self.record_step(state, "package_remove_verified", package=package_id)
        return errors

    def verify_packages_removed(self, state):
        errors = []
        for package_id, record in state["packages"].items():
            if record.get("existed_before", False) or record.get("state") in {"pending", "preexisting"}:
                continue
            if path_exists(self.package_target(package_id)):
                errors.append(f"{package_id}: target still exists")
        if errors:
            raise InstallError("Package removal postcondition failed: " + "; ".join(errors))

    def preserve_config_change(self, state, filename, record, path):
        if not path_exists(path):
            return None
        if path.is_symlink() or not path.is_file():
            raise InstallError(f"Cannot preserve non-regular config file: {path}")
        content = path.read_bytes()
        digest = sha256_bytes(content)
        for existing in self.preservation_entries(record):
            if existing.get("sha256") == digest and self.preservation_image_valid(existing):
                return self.record_preservation(state, record, existing, "config_preserve_verified", file=filename)
        destination = Path(state["backup"]) / "user-changes" / uuid.uuid4().hex / filename
        atomic_write_bytes(destination, content)
        if sha256_file(destination) != digest:
            raise InstallError(f"Preservation checksum mismatch for {filename}")
        entry = {"sha256": digest, "path": str(destination)}
        return self.record_preservation(state, record, entry, "config_preserve_verified", file=filename)

    def config_hashes(self, state):
        result = {}
        for filename, record in state.get("config", {}).items():
            if record.get("layout_changed"):
                result[filename] = self.current_config_hash(filename)
        return result

    def config_change_errors(self, state):
        errors = []
        for filename, record in state.get("config", {}).items():
            if not record.get("layout_changed"):
                continue
            current = self.current_config_hash(filename)
            if current != record.get("before_sha256") and current != record.get("installed_sha256"):
                errors.append(f"{filename} changed after installation; refusing to overwrite user edits")
        return errors

    def preserve_changed_configs(self, state):
        for filename, record in state.get("config", {}).items():
            if not record.get("layout_changed"):
                continue
            current = self.current_config_hash(filename)
            if current == record.get("before_sha256") or current == record.get("installed_sha256"):
                continue
            self.preserve_config_change(state, filename, record, self.config_path(filename))
        self.write_state(state)

    def prepare_config_restore(self, state, force=False):
        previous = state.get("config_pre_stop")
        if isinstance(previous, dict):
            pre_stop = previous
        else:
            pre_stop = self.config_hashes(state)
            state["config_pre_stop"] = pre_stop
            self.write_state(state)
        errors = self.config_change_errors(state)
        if errors:
            self.preserve_changed_configs(state)
        if errors and not force:
            return errors
        return []

    def settle_shell_sync(self, state):
        shell = state.get("shell", {})
        if not shell.get("was_running") or not shell.get("stop_complete"):
            return
        pre_stop = state.get("config_pre_stop", {})
        changed = False
        for filename, record in state.get("config", {}).items():
            if not record.get("layout_changed") or filename not in pre_stop:
                continue
            current = self.current_config_hash(filename)
            if pre_stop[filename] == record.get("installed_sha256") and current != record.get("installed_sha256"):
                record["shell_sync_sha256"] = current
                record["installed_sha256"] = current
                changed = True
        if changed:
            self.write_state(state)

    def restore_configs(self, state, force=False):
        errors = []
        for filename, record in state.get("config", {}).items():
            if not record.get("layout_changed"):
                continue
            path = self.config_path(filename)
            before = record.get("before_sha256")
            installed = record.get("installed_sha256")
            try:
                self.record_step(state, "config_restore_start", file=filename)
                self.ensure_plasmashell_quiescent(state)
                current = self.current_config_hash(filename)
                changed = current != before and current != installed
                if changed:
                    self.preserve_config_change(state, filename, record, path)
                    if not force:
                        errors.append(f"{filename} changed after installation; refusing to overwrite user edits")
                        continue
                self.ensure_plasmashell_quiescent(state)
                latest = self.current_config_hash(filename)
                if latest != current:
                    current = latest
                    changed = current != before and current != installed
                    if changed:
                        self.preserve_config_change(state, filename, record, path)
                        if not force:
                            errors.append(f"{filename} changed while Plasma was stopping; refusing to overwrite user edits")
                            continue
                if before is None:
                    if path_exists(path):
                        remove_path(path)
                elif current != before:
                    backup = Path(record["backup"])
                    if not backup.is_file():
                        raise InstallError(f"Backup is missing: {backup}")
                    copy_atomic(backup, path)
                self.ensure_plasmashell_quiescent(state)
                actual = self.current_config_hash(filename)
                if actual != before:
                    raise InstallError(f"restored checksum {actual} does not match {before}")
                record["restored"] = True
                record["restored_sha256"] = before
                self.record_step(state, "config_restore_verified", file=filename, sha256=before)
            except (OSError, InstallError) as error:
                try:
                    latest = self.current_config_hash(filename)
                    if latest != before and latest != installed:
                        self.preserve_config_change(state, filename, record, path)
                except (OSError, InstallError):
                    pass
                errors.append(f"{filename}: {error}")
        return errors

    def plasma_process_ids(self):
        self._plasma_session_unknown = False
        proc = Path("/proc")
        if not proc.is_dir():
            self._plasma_session_unknown = True
            return []
        current_bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS")
        current_session = os.environ.get("XDG_SESSION_ID")
        current_sid = None
        if not current_bus and not current_session:
            try:
                current_sid = os.getsid(0)
            except OSError:
                pass
        result = []
        try:
            entries = list(proc.iterdir())
        except OSError:
            self._plasma_session_unknown = True
            return []
        for entry in entries:
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            try:
                if (entry / "comm").read_text(encoding="utf-8").strip() != "plasmashell":
                    continue
                status = (entry / "status").read_text(encoding="utf-8").splitlines()
                uid_line = next(line for line in status if line.startswith("Uid:"))
                fields = uid_line.split()
                effective_uid = int(fields[2] if len(fields) > 2 else fields[1])
                if effective_uid != os.geteuid():
                    continue
                if current_bus or current_session:
                    try:
                        environment_data = (entry / "environ").read_bytes()
                    except OSError:
                        self._plasma_session_unknown = True
                        continue
                    environment = {}
                    for item in environment_data.split(b"\0"):
                        if b"=" in item:
                            key, value = item.split(b"=", 1)
                            environment[key] = value
                    matched = False
                    mismatched = False
                    for key, current in ((b"DBUS_SESSION_BUS_ADDRESS", current_bus), (b"XDG_SESSION_ID", current_session)):
                        if not current or key not in environment:
                            continue
                        if environment[key] == current.encode():
                            matched = True
                        else:
                            mismatched = True
                    if mismatched:
                        self._plasma_session_unknown = True
                        continue
                    if not matched:
                        self._plasma_session_unknown = True
                        continue
                elif current_sid is not None:
                    try:
                        session_id = os.getsid(pid)
                    except OSError:
                        self._plasma_session_unknown = True
                        continue
                    if session_id != current_sid:
                        continue
                else:
                    self._plasma_session_unknown = True
                    continue
            except (OSError, StopIteration, ValueError, IndexError):
                continue
            result.append(pid)
        return result

    def detect_plasmashell(self):
        self._plasma_pids = []
        if shutil.which("systemctl") is not None:
            try:
                result = subprocess.run(
                    ["systemctl", "--user", "is-active", "plasma-plasmashell.service"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if result.returncode == 0 and result.stdout.strip() == "active":
                    return True, "service"
            except (OSError, subprocess.TimeoutExpired):
                pass
        self._plasma_pids = self.plasma_process_ids()
        if getattr(self, "_plasma_session_unknown", False):
            return True, "unknown"
        if self._plasma_pids:
            return True, "process"
        return False, ""

    def plasma_running(self):
        return self.detect_plasmashell()[0]

    def run_plasma_systemctl(self, action):
        try:
            return subprocess.run(
                ["systemctl", "--user", action, "plasma-plasmashell.service"],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise InstallError(f"Could not {action} plasmashell service: {error}") from error

    def stop_plasmashell(self, state):
        running, kind = self.detect_plasmashell()
        shell = state.setdefault("shell", {})
        if not running:
            if shell.get("was_running") and shell.get("stop_requested"):
                shell["stop_complete"] = True
                shell["restarted"] = False
                self.write_state(state)
            return
        shell.update({
            "was_running": True,
            "kind": kind,
            "stop_requested": True,
            "stop_complete": False,
            "restarted": False,
        })
        self.write_state(state)
        if kind == "unknown":
            raise InstallError("Cannot verify the invoking user's plasmashell session; refusing to mutate Plasma config")
        if not self.allow_restart:
            raise InstallError("plasmashell is running; omit --no-restart for a coordinated restart or run with the shell offline")
        if kind == "service":
            result = self.run_plasma_systemctl("stop")
            if result.returncode != 0:
                raise InstallError("Could not stop plasmashell service: " + (result.stderr.strip() or result.stdout.strip()))
        else:
            pids = list(getattr(self, "_plasma_pids", []))
            if not pids:
                raise InstallError("No session-scoped plasmashell process found to stop")
            if getattr(self, "_plasma_session_unknown", False) or set(self.plasma_process_ids()) != set(pids):
                raise InstallError("plasmashell session processes changed before termination; refusing to signal unconfirmed PIDs")
            for pid in pids:
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    continue
                except OSError as error:
                    raise InstallError(f"Could not stop plasmashell process {pid}: {error}") from error
        if not self.wait_for_plasmashell(False):
            raise InstallError("plasmashell did not stop within 10 seconds")
        shell["stop_complete"] = True
        self.write_state(state)

    def ensure_plasmashell_quiescent(self, state):
        running, _ = self.detect_plasmashell()
        if running:
            self.stop_plasmashell(state)
            return
        shell = state.setdefault("shell", {})
        if shell.get("was_running") and shell.get("stop_requested") and not shell.get("stop_complete"):
            shell["stop_complete"] = True
            shell["restarted"] = False
            self.write_state(state)

    def prepare_plasmashell(self, state, enabled, recovery=False):
        if not enabled:
            return
        previous = state.get("shell", {})
        running, kind = self.detect_plasmashell()
        if recovery and previous.get("was_running") and previous.get("stop_requested") and not previous.get("restarted"):
            state["shell"] = {
                "was_running": True,
                "kind": kind or previous.get("kind", ""),
                "stop_requested": True,
                "stop_complete": False,
                "restarted": False,
            }
        else:
            state["shell"] = {
                "was_running": running,
                "kind": kind,
                "stop_requested": False,
                "stop_complete": False,
                "restarted": False,
            }
        self.write_state(state)
        if running:
            self.stop_plasmashell(state)
        elif state["shell"]["was_running"] and state["shell"]["stop_requested"]:
            state["shell"]["stop_complete"] = True
            self.write_state(state)

    def wait_for_plasmashell(self, running, attempts=100):
        for _ in range(attempts):
            if self.plasma_running() == running:
                return True
            time.sleep(0.1)
        return False

    def finish_plasmashell(self, state):
        shell = state.get("shell", {})
        if not shell.get("was_running") or not shell.get("stop_requested") or shell.get("restarted"):
            return
        if self.plasma_running():
            shell["restarted"] = True
            self.write_state(state)
            return
        kind = shell.get("kind", "")
        if kind == "service":
            result = self.run_plasma_systemctl("start")
            if result.returncode != 0:
                raise InstallError("Could not restart plasmashell service: " + (result.stderr.strip() or result.stdout.strip()))
        else:
            executable = shutil.which("plasmashell")
            if executable is None:
                raise InstallError("plasmashell is stopped and no plasmashell executable is available to restart it")
            subprocess.Popen([executable], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        if not self.wait_for_plasmashell(True):
            raise InstallError("plasmashell did not become active within 10 seconds after restart")
        shell["restarted"] = True
        self.write_state(state)

    def finish_after_abort(self, state):
        try:
            self.finish_plasmashell(state)
        except (InstallError, OSError) as error:
            return error
        return None

    def rollback(self, state, force=False):
        state["status"] = "rolling_back"
        self.write_state(state)
        try:
            self.prepare_plasmashell(state, True, recovery=True)
        except (InstallError, OSError) as error:
            try:
                self.finish_plasmashell(state)
            except (InstallError, OSError) as finish_error:
                error = InstallError(f"{error}; {finish_error}")
            state["status"] = "rollback_failed"
            self.write_state(state)
            raise InstallError(f"Rollback could not establish Plasma quiescence: {error}; run install.sh --recover") from error
        errors = self.remove_packages(state, force=force)
        errors.extend(self.restore_configs(state, force=force))
        try:
            self.verify_packages_removed(state)
        except InstallError as error:
            errors.append(str(error))
        try:
            self.finish_plasmashell(state)
        except InstallError as error:
            errors.append(str(error))
        if errors:
            state["status"] = "rollback_failed"
            self.write_state(state)
            raise InstallError("Rollback incomplete: " + "; ".join(errors) + "; run install.sh --recover")
        state["status"] = "rolled_back"
        self.write_state(state)

    def install(self, apply_changes, apply_layout):
        self.preflight_install(apply_layout, require_panel=apply_changes)
        if not apply_changes:
            for package_id in PACKAGE_IDS:
                print(f"Would install {package_id} into {self.package_target(package_id)}")
            if apply_layout:
                _, _, actions = render_layout_files(self.applet_layout, self.shell_config, require_panel=False)
                for action in actions:
                    print(action)
            else:
                print("Layout changes skipped (--no-layout)")
            print("Dry run: no files changed.")
            return 0
        if os.geteuid() == 0:
            raise InstallError("Run as the desktop user, never root")
        if shutil.which("kpackagetool6") is None:
            raise InstallError("Install kpackagetool6 from KDE Plasma 6 first")
        with self.locked():
            self.require_no_active_state()
            self.ensure_targets_absent()
            state = self.new_state()
            self.write_state(state)
            try:
                self.prepare_plasmashell(state, apply_layout)
                self.create_backup(state)
                self.install_packages(state)
                if apply_layout:
                    applets, shell, actions = render_layout_files(self.applet_layout, self.shell_config)
                    self.write_layout(state, {CONFIG_FILES[0]: applets, CONFIG_FILES[1]: shell})
                    self.verify_layout_installed(state)
                    for action in actions:
                        print(action)
                self.verify_packages_installed(state)
                self.finish_plasmashell(state)
                state["status"] = "installed"
                state["operation"] = "install"
                self.write_state(state)
            except BaseException as error:
                try:
                    self.rollback(state)
                except InstallError as rollback_error:
                    raise InstallError(f"{error}; {rollback_error}") from error
                if isinstance(error, Exception):
                    raise
                raise
        print(f"Installed {len(PACKAGE_IDS)} user-level applets. Backup: {state['backup']}")
        if not apply_layout:
            print("No panel layout was changed; add widgets manually if needed.")
        return 0

    def validate_uninstall_state(self, state):
        if state is None:
            raise InstallError("No Sequoia transaction state found; refusing to remove unowned packages")
        if state.get("status") in ACTIVE_STATUSES:
            raise InstallError(f"Transaction is {state.get('status')}; run uninstall.sh --recover before retrying")
        if state.get("status") == "uninstalled":
            return False
        if state.get("status") != "installed":
            raise InstallError(f"Transaction status {state.get('status')!r} cannot be uninstalled")
        if set(state.get("config", {})) != set(CONFIG_FILES):
            raise InstallError("Installed transaction does not contain both config backups")
        packages = state.get("packages")
        if not isinstance(packages, dict) or set(packages) != set(PACKAGE_IDS):
            raise InstallError("Transaction state has an invalid package list")
        for package_id, record in packages.items():
            if not isinstance(record, dict) or record.get("target") != str(self.package_target(package_id)):
                raise InstallError(f"Transaction state has an invalid target for {package_id}")
            if record.get("existed_before", False):
                raise InstallError(f"Transaction unexpectedly owns pre-existing package {package_id}; refusing removal")
        return True

    def uninstall(self, apply_changes, restore_anyway=False):
        state = self.read_state()
        if apply_changes and restore_anyway and state and state.get("status") in {"uninstalling", "uninstall_failed", "recovery_failed"}:
            return self.recover(restore_anyway=True)
        should_uninstall = self.validate_uninstall_state(state)
        if not should_uninstall:
            print("Sequoia transaction is already uninstalled.")
            return 0
        packages = state["packages"]
        if not apply_changes:
            for package_id in PACKAGE_IDS:
                print(f"Would remove {package_id} from {self.package_target(package_id)}")
            if state.get("layout_applied"):
                print("Would verify and restore both Plasma config files; changed files are refused unless --restore-anyway is explicit")
            print("Dry run: no files changed.")
            return 0
        if os.geteuid() == 0:
            raise InstallError("Run as the desktop user, never root")
        with self.locked():
            state = self.read_state()
            if not self.validate_uninstall_state(state):
                print("Sequoia transaction is already uninstalled.")
                return 0
            state["status"] = "uninstalling"
            state["operation"] = "uninstall"
            self.write_state(state)
            try:
                errors = self.prepare_package_restore(state, force=restore_anyway)
                if errors:
                    raise InstallError("Uninstall refused: " + "; ".join(errors))
                errors = self.prepare_config_restore(state, force=restore_anyway)
                if errors:
                    raise InstallError("Uninstall refused: " + "; ".join(errors))
                self.prepare_plasmashell(state, bool(state.get("layout_applied")))
                self.settle_shell_sync(state)
                errors = self.restore_configs(state, force=restore_anyway)
                if errors:
                    raise InstallError("Uninstall refused: " + "; ".join(errors))
                for filename, record in state.get("config", {}).items():
                    if record.get("layout_changed") and self.current_config_hash(filename) != record.get("before_sha256"):
                        raise InstallError(f"Config restore postcondition failed for {filename}")
                removal_errors = self.remove_packages(state, force=restore_anyway)
                if removal_errors:
                    raise InstallError("Package removal failed: " + "; ".join(removal_errors))
                self.verify_packages_removed(state)
                self.finish_plasmashell(state)
                state["status"] = "uninstalled"
                state["operation"] = "uninstall"
                state["uninstalled_utc"] = utc_now()
                self.write_state(state)
            except BaseException as error:
                finish_error = self.finish_after_abort(state)
                if isinstance(error, Exception):
                    state["status"] = "uninstall_failed"
                    state["operation"] = "uninstall"
                    self.write_state(state)
                    if finish_error:
                        raise InstallError(f"{error}; {finish_error}") from error
                elif finish_error:
                    raise InstallError(f"{error}; {finish_error}") from error
                raise
        print(f"Removed {len(PACKAGE_IDS)} applets and restored the previous layout. Backup retained at {state['backup']}")
        return 0

    def recover(self, restore_anyway=False):
        with self.locked():
            state = self.read_state()
            if state is None:
                print("No Sequoia transaction recovery is needed.")
                return 0
            status = state.get("status")
            if status in {"installed", "uninstalled", "rolled_back"}:
                print(f"Transaction is {status}; no recovery action needed.")
                return 0
            if status not in ACTIVE_STATUSES:
                raise InstallError(f"Cannot recover transaction status {status!r}")
            if status in {"installing", "rolling_back", "rollback_failed"} or (status == "recovery_failed" and state.get("operation") == "install"):
                self.rollback(state, force=restore_anyway)
                print("Interrupted installation was rolled back; no owned packages or layout changes remain.")
                return 0
            if status in {"uninstalling", "uninstall_failed", "recovery_failed"}:
                try:
                    errors = self.prepare_package_restore(state, force=restore_anyway)
                    if errors:
                        raise InstallError("; ".join(errors))
                    errors = self.prepare_config_restore(state, force=restore_anyway)
                    if errors:
                        raise InstallError("; ".join(errors))
                    self.prepare_plasmashell(state, bool(state.get("layout_applied")), recovery=True)
                    self.settle_shell_sync(state)
                    errors = self.restore_configs(state, force=restore_anyway)
                    if errors:
                        raise InstallError("; ".join(errors))
                    removal_errors = self.remove_packages(state, force=restore_anyway)
                    if removal_errors:
                        raise InstallError("; ".join(removal_errors))
                    self.verify_packages_removed(state)
                    self.finish_plasmashell(state)
                    state["status"] = "uninstalled"
                    state["operation"] = "uninstall"
                    state["uninstalled_utc"] = utc_now()
                    self.write_state(state)
                except BaseException as error:
                    finish_error = self.finish_after_abort(state)
                    if isinstance(error, Exception):
                        state["status"] = "recovery_failed"
                        self.write_state(state)
                        if finish_error:
                            raise InstallError(f"{error}; {finish_error}") from error
                    elif finish_error:
                        raise InstallError(f"{error}; {finish_error}") from error
                    raise
                print("Interrupted uninstall was completed; previous config and package state verified.")
                return 0
        raise InstallError(f"Cannot recover transaction status {status!r}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Install or remove the Sequoia Plasma 6 theme")
    parser.add_argument("action", choices=("install", "uninstall", "recover"))
    parser.add_argument("--apply", action="store_true", help="apply changes; without this flag the command is a dry run")
    parser.add_argument("--dry-run", action="store_true", help="explicit dry run (the default)")
    parser.add_argument("--no-layout", action="store_true", help="install packages without changing Plasma panels")
    parser.add_argument("--no-restart", action="store_true", help="refuse to restart a running plasmashell")
    parser.add_argument("--restore-anyway", action="store_true", help="explicitly overwrite changed config after preserving a copy")
    arguments = parser.parse_args(argv)
    if arguments.dry_run and arguments.apply:
        parser.error("--dry-run and --apply are mutually exclusive")
    if arguments.no_layout and arguments.action != "install":
        parser.error("--no-layout is only valid for install")
    if arguments.restore_anyway and arguments.action not in {"uninstall", "recover"}:
        parser.error("--restore-anyway is only valid for uninstall or recover")
    home = Path(os.environ.get("HOME", str(Path.home())))
    config_home = absolute_path(os.environ.get("XDG_CONFIG_HOME", str(home / ".config")), "XDG_CONFIG_HOME")
    data_home = absolute_path(os.environ.get("XDG_DATA_HOME", str(home / ".local" / "share")), "XDG_DATA_HOME")
    source = Path(__file__).resolve().parent
    transaction = Transaction(source, config_home, data_home, allow_restart=not arguments.no_restart)
    try:
        if arguments.action == "install":
            return transaction.install(arguments.apply, not arguments.no_layout)
        if arguments.action == "uninstall":
            return transaction.uninstall(arguments.apply, arguments.restore_anyway)
        return transaction.recover(arguments.restore_anyway)
    except InstallError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except (OSError, configparser.Error, subprocess.SubprocessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
