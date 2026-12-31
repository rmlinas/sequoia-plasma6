# SPDX-FileCopyrightText: 2026 rmlinas
# SPDX-License-Identifier: GPL-3.0-or-later
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sequoia_installer", ROOT / "sequoia_install.py")
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)
PACKAGE_NAMES = ["system-menu", "applications", "downloads", "separator", "dock", "window-title", "clock"]
PACKAGE_IDS = [f"io.github.rmlinas.sequoia.{name}" for name in PACKAGE_NAMES]
APPLETS_NAME = "plasma-org.kde.plasma.desktop-appletsrc"
SHELL_NAME = "plasmashellrc"

ORIGINAL_APPLETS = """[Containments][4]
plugin=org.kde.panel
location=3
formfactor=2

[Containments][4][General]
AppletOrder=7;8;9;10

[Containments][4][Applets][7]
plugin=org.kde.plasma.kickoff

[Containments][4][Applets][8]
plugin=org.kde.plasma.icontasks

[Containments][4][Applets][9]
plugin=org.kde.plasma.systemtray

[Containments][4][Applets][9][Configuration][General]
keep=yes

[Containments][4][Applets][10]
plugin=org.example.unrelated

[Containments][4][Applets][10][Configuration][General]
keep=unrelated
"""

ORIGINAL_SHELL = """[PlasmaViews][Panel 4]
floating=0

[PlasmaViews][Panel 4][Horizontal1920]
offset=12
maxLength=1800
minLength=400

[PlasmaViews][Panel 4][Defaults]
thickness=30
offset=12

[Unrelated]
keep=yes
"""


class CandidateTests(unittest.TestCase):
    def test_namespace_and_package_entry_points(self):
        packages = {path.name for path in (ROOT / "plasmoids").iterdir() if path.is_dir()}
        self.assertEqual(packages, set(PACKAGE_IDS))
        for package_id in PACKAGE_IDS:
            package = ROOT / "plasmoids" / package_id
            metadata = json.loads((package / "metadata.json").read_text())
            self.assertEqual(metadata["KPackageStructure"], "Plasma/Applet")
            self.assertEqual(metadata["KPlugin"]["Id"], package_id)
            self.assertEqual(metadata["X-Plasma-API-Minimum-Version"], "6.6")
            self.assertTrue((package / "contents/ui/main.qml").is_file())

    def test_no_personal_paths_or_proprietary_assets(self):
        forbidden = re.compile(r"/home/|/Users/|\.gemini|@macos\.|SF Pro|SFMono|AppleDesignResources|apple-logo\.svg|safari\.svg|antigravity\.svg")
        for path in (ROOT / "plasmoids").rglob("*"):
            if path.is_file():
                self.assertIsNone(forbidden.search(path.read_text(errors="replace")), str(path))
        self.assertFalse((ROOT / "icons").exists())
        self.assertFalse((ROOT / "hardware").exists())
        self.assertFalse((ROOT / "screenshots").exists())

    def test_downloads_use_xdg_and_qt_urls(self):
        qml = (ROOT / "plasmoids/io.github.rmlinas.sequoia.downloads/contents/ui/main.qml").read_text()
        self.assertIn("StandardPaths.DownloadLocation", qml)
        self.assertIn("Qt.openUrlExternally(model.fileUrl)", qml)
        self.assertIn("Qt.resolvedUrl", qml)
        self.assertNotIn("DataSource", qml)
        self.assertNotIn("xdg-open", qml)
        self.assertNotIn("model.filePath", qml)

    def test_dynamic_launcher_does_not_pass_exec_to_shell(self):
        qml = (ROOT / "plasmoids/io.github.rmlinas.sequoia.applications/contents/ui/main.qml").read_text()
        driver = (ROOT / "plasmoids/io.github.rmlinas.sequoia.applications/contents/scripts/app_driver.py").read_text()
        self.assertIn("app_driver.py", qml)
        self.assertIn("discover", qml)
        self.assertIn("launchApplication(modelData)", qml)
        self.assertIn("invalidateDiscovery", qml)
        self.assertIn("discoverApplications(true)", qml)
        self.assertNotIn("modelData.exec", qml)
        self.assertNotIn("AppsData", qml)
        self.assertIn("subprocess.Popen", driver)
        self.assertNotIn("shell=True", driver)
        self.assertFalse((ROOT / "plasmoids/io.github.rmlinas.sequoia.applications/contents/scripts/apps.js").exists())
        self.assertFalse((ROOT / "plasmoids/io.github.rmlinas.sequoia.applications/contents/scripts/scan_apps.py").exists())

    def test_packaged_svg_assets_are_self_contained(self):
        for package_id, filename in (
            ("io.github.rmlinas.sequoia.applications", "macos_applications_folder.svg"),
            ("io.github.rmlinas.sequoia.downloads", "macos_downloads_folder.svg"),
        ):
            asset = ROOT / "plasmoids" / package_id / "contents/icons" / filename
            self.assertTrue(asset.is_file())
            contents = asset.read_text()
            self.assertIn("<svg", contents)
            self.assertNotIn("data:image", contents)
            self.assertNotIn("<image", contents)

    def test_third_party_provenance_and_notices(self):
        dock = json.loads((ROOT / "plasmoids/io.github.rmlinas.sequoia.dock/metadata.json").read_text())
        title = json.loads((ROOT / "plasmoids/io.github.rmlinas.sequoia.window-title/metadata.json").read_text())
        self.assertEqual(dock["X-Sequoia-Upstream-Commit"], "e7ff5e6be3ea897b344d5df3b94db68b7c27de55")
        self.assertEqual(title["X-Sequoia-Upstream-Commit"], "7eecb8464db331e34090b9e2a567d3f4435e4038")
        self.assertTrue((ROOT / "third-party/plasma-desktop/LICENSES/GPL-2.0-or-later.txt").is_file())
        self.assertTrue((ROOT / "third-party/plasma-desktop/LICENSES/LGPL-2.0-or-later.txt").is_file())
        self.assertTrue((ROOT / "third-party/window-title-reborn/LICENSE").is_file())
        self.assertIn("SPDX-License-Identifier", (ROOT / "plasmoids/io.github.rmlinas.sequoia.dock/contents/ui/Task.qml").read_text())

    def test_shell_and_python_syntax(self):
        subprocess.run(["bash", "-n", str(ROOT / "install.sh")], check=True)
        subprocess.run(["bash", "-n", str(ROOT / "uninstall.sh")], check=True)
        for path in (ROOT / "sequoia_install.py", ROOT / "plasmoids/io.github.rmlinas.sequoia.applications/contents/scripts/app_driver.py"):
            compile(path.read_text(), str(path), "exec")

    def mock_environment(self, root):
        bindir = root / "bin"
        bindir.mkdir()
        mock = bindir / "kpackagetool6"
        mock.write_text("""#!/bin/bash
set -eu
printf '%s %s\\n' "$3" "${4##*/}" >> "$MOCK_LOG"
case "$3" in
  --install)
    id="${4##*/}"
    target="$XDG_DATA_HOME/plasma/plasmoids/$id"
    mkdir -p "$target"
    printf '{"KPlugin":{"Id":"%s"}}\\n' "$id" > "$target/metadata.json"
    if [[ "${FAIL_ID:-}" == "$id" ]]; then
      printf 'partial\\n' > "$target/partial"
      exit 7
    fi
    if [[ "${CRASH_ID:-}" == "$id" ]]; then
      printf 'partial\\n' > "$target/partial"
      kill -KILL "$PPID"
      exit 99
    fi
    ;;
  --remove)
    if [[ "${CRASH_REMOVE_ID:-}" == "$4" ]]; then
      rm -rf "$XDG_DATA_HOME/plasma/plasmoids/$4"
      kill -KILL "$PPID"
      exit 99
    fi
    if [[ "${FAIL_REMOVE_ID:-}" == "$4" ]]; then
      exit 9
    fi
    rm -rf "$XDG_DATA_HOME/plasma/plasmoids/$4"
    ;;
  *) exit 2 ;;
esac
""")
        mock.chmod(0o755)
        for name in ("systemctl", "pgrep"):
            tool = bindir / name
            tool.write_text("#!/bin/sh\nexit 1\n")
            tool.chmod(0o755)
        env = dict(
            os.environ,
            HOME=str(root),
            XDG_CONFIG_HOME=str(root / "config"),
            XDG_DATA_HOME=str(root / "data"),
            PATH=str(bindir) + os.pathsep + os.environ["PATH"],
            MOCK_LOG=str(root / "calls"),
        )
        return env

    def write_layout(self, root, applets=ORIGINAL_APPLETS, shell=ORIGINAL_SHELL):
        config = root / "config"
        config.mkdir(parents=True, exist_ok=True)
        (config / APPLETS_NAME).write_text(applets)
        if shell is not None:
            (config / SHELL_NAME).write_text(shell)
        return config / APPLETS_NAME, config / SHELL_NAME

    def parse(self, path):
        parser = installer.new_parser()
        parser.read_string(path.read_text())
        return parser

    def shell_fixture(self, root, env, stop_complete=False):
        self.write_layout(root)
        result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply"], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        transaction = installer.Transaction(ROOT, root / "config", root / "data")
        state = transaction.read_state()
        state["status"] = "uninstalling"
        state["operation"] = "uninstall"
        state["shell"] = {
            "was_running": True,
            "kind": "service",
            "stop_requested": True,
            "stop_complete": stop_complete,
            "restarted": False,
        }
        transaction.write_state(state)
        return transaction

    def run_fake_shell(self, transaction, env, shell, operation, restart_on_detect=None):
        real_run = subprocess.run
        real_atomic = installer.atomic_write
        real_copy = installer.copy_atomic
        config_home = transaction.config_home

        detect_calls = [0]

        def detect():
            detect_calls[0] += 1
            if detect_calls[0] == restart_on_detect:
                shell.running = True
            return (shell.running, "service" if shell.running else "")

        def run(command, *args, **kwargs):
            command = list(command)
            if command[:3] == ["systemctl", "--user", "stop"]:
                shell.events.append("stop")
                if shell.fail_stop:
                    return subprocess.CompletedProcess(command, 1, "", "stop failed")
                shell.running = False
                return subprocess.CompletedProcess(command, 0, "", "")
            if command[:3] == ["systemctl", "--user", "start"]:
                shell.events.append("start")
                shell.running = True
                return subprocess.CompletedProcess(command, 0, "", "")
            return real_run(command, *args, **kwargs)

        def check_live_write(path):
            path = Path(path)
            if path.parent == config_home and path.name in installer.CONFIG_FILES:
                shell.events.append(("write", path.name, shell.running))
                if shell.running:
                    raise AssertionError(f"live config write: {path}")

        def atomic(path, content):
            check_live_write(path)
            return real_atomic(path, content)

        def copy(source, destination):
            check_live_write(destination)
            return real_copy(source, destination)

        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(transaction, "detect_plasmashell", side_effect=detect), \
                mock.patch.object(installer.subprocess, "run", side_effect=run), \
                mock.patch.object(installer, "atomic_write", side_effect=atomic), \
                mock.patch.object(installer, "copy_atomic", side_effect=copy):
            return operation()

    def test_installer_dry_run_and_existing_package(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            result = subprocess.run(["bash", str(ROOT / "install.sh")], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Dry run: no files changed", result.stdout)
            self.assertFalse((root / "data").exists())
            target = root / "data/plasma/plasmoids/io.github.rmlinas.sequoia.downloads"
            target.mkdir(parents=True)
            marker = target / "keep"
            marker.write_text("unchanged")
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply", "--no-layout"], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(marker.read_text(), "unchanged")
            self.assertFalse((root / "config/sequoia-plasma6/last-transaction.json").exists())

    def test_partial_install_is_rolled_back_and_journaled(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            env["FAIL_ID"] = "io.github.rmlinas.sequoia.downloads"
            env["FAIL_REMOVE_ID"] = "io.github.rmlinas.sequoia.downloads"
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply", "--no-layout"], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0, result.stdout)
            target = root / "data/plasma/plasmoids"
            self.assertFalse(target.exists() and any(target.iterdir()))
            state = json.loads((root / "config/sequoia-plasma6/last-transaction.json").read_text())
            self.assertEqual(state["schema"], 2)
            self.assertEqual(state["status"], "rolled_back")
            events = [step["event"] for step in state["steps"]]
            self.assertIn("package_install_start", events)
            self.assertIn("package_remove_start", events)
            self.assertIn("package_remove_verified", events)

    def test_failed_rollback_can_be_recovered(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            env["FAIL_ID"] = "io.github.rmlinas.sequoia.downloads"
            env["FAIL_REMOVE_ID"] = "io.github.rmlinas.sequoia.system-menu"
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply", "--no-layout"], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            state_path = root / "config/sequoia-plasma6/last-transaction.json"
            self.assertEqual(json.loads(state_path.read_text())["status"], "rollback_failed")
            self.assertTrue((root / "data/plasma/plasmoids/io.github.rmlinas.sequoia.system-menu").exists())
            env.pop("FAIL_ID")
            env.pop("FAIL_REMOVE_ID")
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--recover"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(state_path.read_text())["status"], "rolled_back")
            target = root / "data/plasma/plasmoids"
            self.assertFalse(target.exists() and any(target.iterdir()))

    def test_interrupted_install_recovers_partial_target(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            env["CRASH_ID"] = "io.github.rmlinas.sequoia.downloads"
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply", "--no-layout"], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            state_path = root / "config/sequoia-plasma6/last-transaction.json"
            self.assertEqual(json.loads(state_path.read_text())["status"], "installing")
            self.assertTrue((root / "data/plasma/plasmoids/io.github.rmlinas.sequoia.downloads/partial").exists())
            env.pop("CRASH_ID")
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--recover"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(state_path.read_text())["status"], "rolled_back")
            target = root / "data/plasma/plasmoids"
            self.assertFalse(target.exists() and any(target.iterdir()))

    def test_apply_reinstall_repeat_uninstall_and_preexisting_target(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply", "--no-layout"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            target = root / "data/plasma/plasmoids"
            self.assertEqual({path.name for path in target.iterdir()}, set(PACKAGE_IDS))
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply", "--no-layout"], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual({path.name for path in target.iterdir()}, set(PACKAGE_IDS))
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh")], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({path.name for path in target.iterdir()}, set(PACKAGE_IDS))
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(target.exists() and any(target.iterdir()))
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            other = root / "other"
            other.mkdir()
            other_env = self.mock_environment(other)
            preexisting = other / "data/plasma/plasmoids/io.github.rmlinas.sequoia.clock"
            preexisting.mkdir(parents=True)
            marker = preexisting / "keep"
            marker.write_text("do not delete")
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply", "--no-layout"], env=other_env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(marker.read_text(), "do not delete")

    def test_two_file_layout_boundaries_order_and_exact_restore(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            layout, shell = self.write_layout(root)
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            changed_applets = layout.read_text()
            changed_shell = shell.read_text()
            applets = self.parse(layout)
            views = self.parse(shell)
            self.assertNotIn("[Containment][", changed_applets)
            for key in ("floating", "floatingApplets", "panelLengthMode", "thickness", "maxLength", "minLength", "panelOpacity"):
                self.assertNotIn(key, changed_applets)
            order = applets.get("Containments][4][General", "AppletOrder").split(";")
            plugins = [applets.get(installer.applet_section(4, int(applet_id)), "plugin") for applet_id in order]
            self.assertEqual(plugins, [
                "io.github.rmlinas.sequoia.system-menu",
                "io.github.rmlinas.sequoia.window-title",
                "org.kde.plasma.appmenu",
                "io.github.rmlinas.sequoia.clock",
                "org.kde.plasma.systemtray",
                "io.github.rmlinas.sequoia.separator",
                "org.kde.plasma.kickoff",
                "org.kde.plasma.icontasks",
                "org.example.unrelated",
            ])
            self.assertEqual(plugins.count("org.kde.plasma.systemtray"), 1)
            self.assertEqual(applets.get(installer.applet_section(4, 9) + "][Configuration][General", "keep"), "yes")
            self.assertEqual(views.get("PlasmaViews][Panel 4", "floating"), "0")
            self.assertEqual(views.get("PlasmaViews][Panel 4][Defaults", "thickness"), "36")
            self.assertEqual(views.get("PlasmaViews][Panel 4][Horizontal1920", "offset"), "0")
            self.assertFalse(views.has_option("PlasmaViews][Panel 4][Horizontal1920", "maxLength"))
            self.assertEqual(views.get("Unrelated", "keep"), "yes")
            dock_panel = next(panel for panel in installer.panel_ids(applets) if applets.get(installer.containment_section(panel), "location") == "4")
            self.assertEqual(views.get(f"PlasmaViews][Panel {dock_panel}", "floating"), "1")
            self.assertEqual(views.get(f"PlasmaViews][Panel {dock_panel}", "panelLengthMode"), "2")
            self.assertEqual(views.get(f"PlasmaViews][Panel {dock_panel}][Defaults", "thickness"), "64")
            self.assertEqual(views.get(f"PlasmaViews][Panel {dock_panel}][Defaults", "maxLength"), "900")
            self.assertEqual(views.get(f"PlasmaViews][Panel {dock_panel}][Defaults", "length"), "900")
            state = json.loads((root / "config/sequoia-plasma6/last-transaction.json").read_text())
            self.assertEqual(state["status"], "installed")
            self.assertEqual(state["config"][APPLETS_NAME]["before_sha256"], installer.sha256_bytes(ORIGINAL_APPLETS.encode()))
            self.assertEqual(state["config"][SHELL_NAME]["installed_sha256"], installer.sha256_bytes(changed_shell.encode()))
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(layout.read_text(), ORIGINAL_APPLETS)
            self.assertEqual(shell.read_text(), ORIGINAL_SHELL)

    def test_uninstall_preserves_each_distinct_config_edit_before_override(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            layout, shell = self.write_layout(root)
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            applets_b = ORIGINAL_APPLETS + "\n# applet edit B\n"
            shell_b = ORIGINAL_SHELL + "\n# shell edit B\n"
            layout.write_text(applets_b)
            shell.write_text(shell_b)
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(layout.read_text(), applets_b)
            self.assertEqual(shell.read_text(), shell_b)
            self.assertTrue((root / "data/plasma/plasmoids/io.github.rmlinas.sequoia.dock").exists())
            state_path = root / "config/sequoia-plasma6/last-transaction.json"
            state = json.loads(state_path.read_text())
            for filename, expected in ((APPLETS_NAME, applets_b), (SHELL_NAME, shell_b)):
                entries = state["config"][filename]["preserved_changes"]
                self.assertEqual(len(entries), 1)
                self.assertEqual(Path(entries[0]["path"]).read_text(), expected)
                self.assertEqual(entries[0]["sha256"], installer.sha256_bytes(expected.encode()))
            applets_c = ORIGINAL_APPLETS + "\n# applet edit C\n"
            shell_c = ORIGINAL_SHELL + "\n# shell edit C\n"
            layout.write_text(applets_c)
            shell.write_text(shell_c)
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply", "--restore-anyway"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(layout.read_text(), ORIGINAL_APPLETS)
            self.assertEqual(shell.read_text(), ORIGINAL_SHELL)
            state = json.loads(state_path.read_text())
            for filename, expected_b, expected_c in ((APPLETS_NAME, applets_b, applets_c), (SHELL_NAME, shell_b, shell_c)):
                entries = state["config"][filename]["preserved_changes"]
                self.assertEqual(len(entries), 2)
                by_hash = {entry["sha256"]: entry for entry in entries}
                for expected in (expected_b, expected_c):
                    digest = installer.sha256_bytes(expected.encode())
                    self.assertIn(digest, by_hash)
                    self.assertEqual(Path(by_hash[digest]["path"]).read_text(), expected)
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_absent_shell_config_is_removed_on_restore(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            layout, shell = self.write_layout(root, shell=None)
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(shell.exists())
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(shell.exists())
            self.assertEqual(layout.read_text(), ORIGINAL_APPLETS)

    def test_missing_backup_fails_restore_and_recovers(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            layout, shell = self.write_layout(root)
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            state_path = root / "config/sequoia-plasma6/last-transaction.json"
            state = json.loads(state_path.read_text())
            backup = Path(state["config"][APPLETS_NAME]["backup"])
            saved = backup.read_bytes()
            backup.unlink()
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(state_path.read_text())["status"], "uninstall_failed")
            self.assertTrue((root / "data/plasma/plasmoids/io.github.rmlinas.sequoia.dock").exists())
            backup.write_bytes(saved)
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--recover"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(state_path.read_text())["status"], "uninstalled")
            self.assertEqual(layout.read_text(), ORIGINAL_APPLETS)
            self.assertEqual(shell.read_text(), ORIGINAL_SHELL)

    def test_interrupted_uninstall_recovers_after_config_restore(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            layout, shell = self.write_layout(root)
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            env["CRASH_REMOVE_ID"] = "io.github.rmlinas.sequoia.clock"
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            state_path = root / "config/sequoia-plasma6/last-transaction.json"
            self.assertEqual(json.loads(state_path.read_text())["status"], "uninstalling")
            self.assertEqual(layout.read_text(), ORIGINAL_APPLETS)
            env.pop("CRASH_REMOVE_ID")
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--recover"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(state_path.read_text())["status"], "uninstalled")
            self.assertEqual(layout.read_text(), ORIGINAL_APPLETS)
            self.assertEqual(shell.read_text(), ORIGINAL_SHELL)
            target = root / "data/plasma/plasmoids"
            self.assertFalse(target.exists() and any(target.iterdir()))

    def test_shell_exit_sync_is_not_mistaken_for_user_edit(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            layout, shell = self.write_layout(root)
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            state_path = root / "config/sequoia-plasma6/last-transaction.json"
            state = json.loads(state_path.read_text())
            state["shell"] = {"was_running": True, "kind": "service", "stop_requested": True, "stop_complete": True, "restarted": False}
            state["config_pre_stop"] = {
                name: record["installed_sha256"]
                for name, record in state["config"].items()
            }
            layout.write_text(layout.read_text() + "# plasmashell shutdown sync\n")
            state_path.write_text(json.dumps(state))
            transaction = installer.Transaction(ROOT, root / "config", root / "data")
            transaction.settle_shell_sync(state)
            self.assertEqual(state["config"][APPLETS_NAME]["installed_sha256"], installer.sha256_file(layout))
            self.assertEqual(transaction.restore_configs(state), [])
            self.assertEqual(layout.read_text(), ORIGINAL_APPLETS)
            self.assertEqual(shell.read_text(), ORIGINAL_SHELL)

    def test_modified_package_preserves_each_distinct_edit_before_removal(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--apply", "--no-layout"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            package = root / "data/plasma/plasmoids/io.github.rmlinas.sequoia.dock"
            (package / "user-change").write_text("package edit B")
            package_b_hash = installer.hash_path(package, include_volatile=True)
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((package / "user-change").read_text(), "package edit B")
            state_path = root / "config/sequoia-plasma6/last-transaction.json"
            state = json.loads(state_path.read_text())
            package_id = "io.github.rmlinas.sequoia.dock"
            self.assertEqual(len(state["packages"][package_id]["preserved_changes"]), 1)
            (package / "user-change").write_text("package edit C")
            (package / "another-change").write_text("newest C")
            package_c_hash = installer.hash_path(package, include_volatile=True)
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply", "--restore-anyway"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(package.exists())
            state = json.loads(state_path.read_text())
            entries = state["packages"][package_id]["preserved_changes"]
            self.assertEqual(len(entries), 2)
            by_hash = {entry["sha256"]: entry for entry in entries}
            self.assertIn(package_b_hash, by_hash)
            self.assertIn(package_c_hash, by_hash)
            self.assertEqual((Path(by_hash[package_b_hash]["path"]) / "user-change").read_text(), "package edit B")
            self.assertEqual((Path(by_hash[package_c_hash]["path"]) / "user-change").read_text(), "package edit C")
            self.assertEqual((Path(by_hash[package_c_hash]["path"]) / "another-change").read_text(), "newest C")
            result = subprocess.run(["bash", str(ROOT / "uninstall.sh"), "--apply"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_recovery_reconciles_live_shell_before_every_config_write(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        for stop_complete in (False, True):
            with self.subTest(stop_complete=stop_complete), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                env = self.mock_environment(root)
                transaction = self.shell_fixture(root, env, stop_complete=stop_complete)
                shell = mock.Mock(running=True, fail_stop=False, events=[])
                self.run_fake_shell(transaction, env, shell, transaction.recover)
                writes = [event for event in shell.events if isinstance(event, tuple) and event[0] == "write"]
                self.assertTrue(writes)
                self.assertTrue(all(not event[2] for event in writes))
                self.assertLess(shell.events.index("stop"), shell.events.index(writes[0]))
                self.assertTrue(shell.running)
                self.assertEqual(transaction.read_state()["status"], "uninstalled")

    def test_recovery_stops_external_restart_before_restore(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            transaction = self.shell_fixture(root, env, stop_complete=True)
            shell = mock.Mock(running=False, fail_stop=False, events=[])
            self.run_fake_shell(transaction, env, shell, transaction.recover, restart_on_detect=2)
            writes = [event for event in shell.events if isinstance(event, tuple) and event[0] == "write"]
            self.assertTrue(writes)
            self.assertTrue(all(not event[2] for event in writes))
            self.assertIn("stop", shell.events)
            self.assertTrue(shell.running)

    def test_recovery_failed_stop_does_not_write_and_can_retry(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            transaction = self.shell_fixture(root, env)
            shell = mock.Mock(running=True, fail_stop=True, events=[])
            with self.assertRaises(installer.InstallError):
                self.run_fake_shell(transaction, env, shell, transaction.recover)
            self.assertTrue(shell.running)
            self.assertFalse([event for event in shell.events if isinstance(event, tuple) and event[0] == "write"])
            shell.fail_stop = False
            self.run_fake_shell(transaction, env, shell, transaction.recover)
            self.assertEqual(transaction.read_state()["status"], "uninstalled")

    def test_aborted_removal_restarts_shell_before_retry(self):
        if os.geteuid() == 0:
            self.skipTest("installer refuses root")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = self.mock_environment(root)
            transaction = self.shell_fixture(root, env)
            env["FAIL_REMOVE_ID"] = "io.github.rmlinas.sequoia.clock"
            shell = mock.Mock(running=True, fail_stop=False, events=[])
            with self.assertRaises(installer.InstallError):
                self.run_fake_shell(transaction, env, shell, transaction.recover)
            self.assertTrue(shell.running)
            self.assertIn("start", shell.events)
            self.assertEqual((root / "config" / APPLETS_NAME).read_text(), ORIGINAL_APPLETS)
            env.pop("FAIL_REMOVE_ID")
            self.run_fake_shell(transaction, env, shell, transaction.recover)
            self.assertEqual(transaction.read_state()["status"], "uninstalled")

    def test_process_fallback_signals_only_session_scoped_pid(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            transaction = installer.Transaction(ROOT, root / "config", root / "data")
            transaction._plasma_pids = [123]
            state = transaction.new_state()
            with mock.patch.object(transaction, "detect_plasmashell", return_value=(True, "process")), \
                    mock.patch.object(transaction, "plasma_process_ids", return_value=[123]), \
                    mock.patch.object(transaction, "wait_for_plasmashell", return_value=True), \
                    mock.patch("os.kill") as kill:
                transaction.stop_plasmashell(state)
            kill.assert_called_once_with(123, installer.signal.SIGTERM)

    def test_direct_restart_stays_in_invoking_session(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            transaction = installer.Transaction(ROOT, root / "config", root / "data")
            state = transaction.new_state()
            state["shell"] = {
                "was_running": True,
                "kind": "process",
                "stop_requested": True,
                "stop_complete": True,
                "restarted": False,
            }
            with mock.patch.object(transaction, "plasma_running", side_effect=[False, True]), \
                    mock.patch.object(installer.shutil, "which", return_value="/usr/bin/plasmashell"), \
                    mock.patch.object(installer.subprocess, "Popen") as popen:
                transaction.finish_plasmashell(state)
            self.assertFalse(popen.call_args.kwargs.get("start_new_session", False))

    def test_relative_xdg_and_unknown_option_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            env = dict(os.environ, HOME=temporary, XDG_DATA_HOME="relative")
            result = subprocess.run(["bash", str(ROOT / "install.sh")], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            result = subprocess.run(["bash", str(ROOT / "install.sh"), "--unknown"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
