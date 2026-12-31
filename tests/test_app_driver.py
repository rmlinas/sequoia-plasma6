# SPDX-FileCopyrightText: 2026 rmlinas
# SPDX-License-Identifier: GPL-3.0-or-later
import importlib.util
import os
from pathlib import Path
import tempfile
import time
import unittest
import warnings
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
DRIVER_PATH = ROOT / "plasmoids/io.github.rmlinas.sequoia.applications/contents/scripts/app_driver.py"
SPEC = importlib.util.spec_from_file_location("sequoia_app_driver", DRIVER_PATH)
driver = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(driver)


class AppDriverTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.data = self.root / "data"
        self.system = self.root / "system"
        self.bin = self.root / "bin dir"
        self.data.mkdir()
        self.system.mkdir()
        self.bin.mkdir()
        self.log = self.root / "launch.log"
        self.executable = self.bin / "demo app"
        self.executable.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" >> \"$DEMO_LOG\"\n")
        self.executable.chmod(0o755)
        self.env = dict(
            os.environ,
            HOME=str(self.root),
            XDG_DATA_HOME=str(self.data),
            XDG_DATA_DIRS=str(self.system),
            PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
            DEMO_LOG=str(self.log),
            LANG="en_US.UTF-8",
        )

    def tearDown(self):
        self.temporary.cleanup()

    def write_desktop(self, base, desktop_id, contents):
        directory = base / "applications"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / desktop_id
        path.write_text(contents)
        return path

    def valid_entry(self, name="Demo App"):
        return f"""[Desktop Entry]\nType=Application\nName={name}\nExec=\"{self.executable}\" --label \"%c\" %U\nIcon=demo-icon\nCategories=Utility;\n"""

    def test_discovers_visible_apps_without_exec_or_paths(self):
        self.write_desktop(self.data, "demo.desktop", self.valid_entry())
        with mock.patch.dict(os.environ, self.env, clear=True):
            result = driver.discover()
        self.assertEqual(len(result["apps"]), 1)
        app = result["apps"][0]
        self.assertEqual(app["name"], "Demo App")
        self.assertRegex(app["token"], r"^[0-9a-f]{64}$")
        self.assertNotIn("exec", app)
        self.assertNotIn("path", app)

    def test_missing_executable_and_hidden_override_are_filtered(self):
        self.write_desktop(self.system, "demo.desktop", self.valid_entry())
        self.write_desktop(self.data, "demo.desktop", "[Desktop Entry]\nType=Application\nName=Hidden\nNoDisplay=true\nExec=demo\n")
        self.write_desktop(self.system, "missing.desktop", "[Desktop Entry]\nType=Application\nName=Missing\nExec=definitely-not-installed-sequoia\n")
        with mock.patch.dict(os.environ, self.env, clear=True):
            self.assertEqual(driver.discover()["apps"], [])

    def test_launch_uses_argument_vector_not_shell(self):
        marker = self.root / "injected"
        desktop_id = "odd ; $(touch should-not-run).desktop"
        entry = f"""[Desktop Entry]\nType=Application\nName=Odd App\nExec=\"{self.executable}\" \"literal ; touch {marker}\"\n"""
        self.write_desktop(self.data, desktop_id, entry)
        with mock.patch.dict(os.environ, self.env, clear=True):
            apps = driver.discover()["apps"]
            self.assertEqual(len(apps), 1)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ResourceWarning)
                self.assertEqual(driver.launch(apps[0]["token"]), 0)
        for _ in range(30):
            if self.log.exists():
                break
            time.sleep(0.05)
        self.assertTrue(self.log.exists())
        self.assertIn("literal ; touch", self.log.read_text())
        self.assertFalse(marker.exists())
        with mock.patch.dict(os.environ, self.env, clear=True):
            self.assertEqual(driver.launch("not-a-token"), 2)

    def test_field_codes_are_expanded_without_shell(self):
        self.write_desktop(self.data, "demo.desktop", self.valid_entry())
        with mock.patch.dict(os.environ, self.env, clear=True):
            app = driver.discover()["apps"][0]
            values = driver.parse_desktop(self.data / "applications/demo.desktop")
            arguments = driver.expand_exec(values, self.data / "applications/demo.desktop", "Demo App")
        self.assertEqual(arguments[0], str(self.executable))
        self.assertIn("Demo App", arguments)
        self.assertNotIn("%U", arguments)
        self.assertNotIn("%c", arguments)
        self.assertTrue(app["token"])

    def test_literal_percent_unknown_codes_and_dbus_activation_are_fail_closed(self):
        path = self.write_desktop(self.data, "demo.desktop", self.valid_entry())
        values = driver.parse_desktop(path)
        values["Exec"] = f'"{self.executable}" --label "label%%"'
        arguments = driver.expand_exec(values, path, "Demo App")
        self.assertIn("label%", arguments)
        values["Exec"] = f'"{self.executable}" %Z'
        self.assertIsNone(driver.expand_exec(values, path, "Demo App"))
        values["Exec"] = f'"{self.executable}" prefix%c'
        self.assertIsNone(driver.expand_exec(values, path, "Demo App"))
        values["Exec"] = f'"{self.executable}"'
        values["DBusActivatable"] = "true"
        self.assertFalse(driver.visible(values, "demo.desktop"))
        self.assertIsNone(driver.expand_exec(values, path, "Demo App"))

    def test_terminal_mode_requires_a_terminal(self):
        path = self.write_desktop(self.data, "demo.desktop", self.valid_entry())
        values = driver.parse_desktop(path)
        values["Exec"] = f'"{self.executable}"'
        values["Terminal"] = "true"
        with mock.patch.object(driver.shutil, "which", return_value=None):
            self.assertIsNone(driver.expand_exec(values, path, "Demo App"))
        with mock.patch.object(driver.shutil, "which", side_effect=lambda name: "/usr/bin/konsole" if name == "konsole" else None):
            arguments = driver.expand_exec(values, path, "Demo App")
        self.assertEqual(arguments[:2], ["/usr/bin/konsole", "-e"])
        self.assertEqual(arguments[2], str(self.executable))


if __name__ == "__main__":
    unittest.main()
