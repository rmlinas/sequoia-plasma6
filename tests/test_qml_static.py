# SPDX-FileCopyrightText: 2026 rmlinas
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class QmlStaticTests(unittest.TestCase):
    def test_balanced_qml_delimiters(self):
        issues = []
        for path in sorted(ROOT.rglob("*.qml")):
            text = path.read_text()
            stack = []
            index = 0
            state = "code"
            quote = ""
            while index < len(text):
                char = text[index]
                following = text[index + 1] if index + 1 < len(text) else ""
                if state == "line":
                    if char == "\n":
                        state = "code"
                elif state == "block":
                    if char == "*" and following == "/":
                        state = "code"
                        index += 1
                elif state == "string":
                    if char == "\\":
                        index += 1
                    elif char == quote:
                        state = "code"
                else:
                    if char == "/" and following == "/":
                        state = "line"
                        index += 1
                    elif char == "/" and following == "*":
                        state = "block"
                        index += 1
                    elif char in "\"'":
                        state = "string"
                        quote = char
                    elif char in "({[":
                        stack.append((char, index))
                    elif char in ")}]":
                        expected = {")": "(", "]": "[", "}": "{"}[char]
                        if not stack or stack[-1][0] != expected:
                            issues.append(f"{path}: mismatched {char} at {index}")
                            break
                        stack.pop()
                index += 1
            else:
                if stack:
                    issues.append(f"{path}: unclosed delimiters {stack[-3:]}")
        self.assertEqual(issues, [])

    def test_no_nonexistent_folder_icon_role(self):
        qml = (ROOT / "plasmoids/io.github.rmlinas.sequoia.downloads/contents/ui/main.qml").read_text()
        self.assertNotIn("model.iconName", qml)
        self.assertIn("model.fileSuffix", qml)


if __name__ == "__main__":
    unittest.main()
