#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for scripts/check-qml.py."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check-qml.py"


class CheckQml(unittest.TestCase):
    def run_on(self, qml):
        with tempfile.TemporaryDirectory() as directory:
            if qml is not None:
                (Path(directory) / "Example.qml").write_text(qml, encoding="utf-8")
            return subprocess.run([sys.executable, SCRIPT, directory], capture_output=True, text=True)

    def assert_finds(self, qml, message):
        result = self.run_on(qml)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(message, result.stdout)

    def assert_clean(self, qml):
        result = self.run_on(qml)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_pages_and_dialogs_declare_orientations(self):
        self.assert_finds("Page {\n}\n", "without allowedOrientations")
        self.assert_finds("Dialog {\n}\n", "without allowedOrientations")
        self.assert_clean("Page {\n    allowedOrientations: Orientation.All\n}\n")
        self.assert_clean("Item {\n}\n")

    def test_missing_components(self):
        self.assert_finds("Item {\n    CheckBox {\n    }\n}\n", "Example.qml:2: CheckBox")
        self.assert_clean("Item {\n    ButtonLayout {\n    }\n}\n")

    def test_fixed_colours(self):
        for colour in ('"#fff"', '"#4aa3df"', '"#804aa3df"', '"white"', "Qt.rgba(0, 0, 0, 1)"):
            with self.subTest(colour):
                self.assert_finds("Item {\n    property color c: %s\n}\n" % colour, "fixed colour")

    def test_allowed_colours(self):
        for line in ('color: Theme.highlightColor', 'color: "transparent"', '// was "#fff"',
                     'color: "#fff" // fixed colour: paper is white', 'text: "#1 of 3"'):
            with self.subTest(line):
                self.assert_clean("Item {\n    %s\n}\n" % line)

    def test_no_files_is_an_error(self):
        self.assertEqual(self.run_on(None).returncode, 2)


if __name__ == "__main__":
    unittest.main()
