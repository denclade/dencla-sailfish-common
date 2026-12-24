#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks QML rules shared by all harbour apps that no compiler sees.

1. No components that Silica 1.2 (Sailfish OS 5.1) lacks.
2. Every page and dialog declares its allowedOrientations; the default is
   portrait only.
3. Colours come from Theme. A line that needs a fixed one says why:
   // fixed colour: <reason>
"""

import argparse
from pathlib import Path
import re
import sys

MISSING = re.compile(r"^\s*(TabView|TabHeader|CheckBox)\s*\{")
PAGE_ROOT = re.compile(r"^(Page|Dialog)\s*\{", re.MULTILINE)
ORIENTATION = re.compile(r"^\s*allowedOrientations\s*:", re.MULTILINE)
NAMES = "white|black|red|green|blue|yellow|orange|gray|grey|cyan|magenta|purple|pink|brown"
FIXED_COLOUR = re.compile(rf"""["'](#(?:[0-9a-fA-F]{{3,4}}|[0-9a-fA-F]{{6}}|[0-9a-fA-F]{{8}})|{NAMES})["']"""
                          r"|\bQt\.(rgba|hsla)\(\s*[\d.]")
REASON = re.compile(r"//.*\bfixed colour: \S")


def without_comment(line):
    """The code of a line; keeps "//" inside of URLs."""
    return re.split(r"(?<!:)//", line, maxsplit=1)[0]


def check(path):
    text = path.read_text(encoding="utf-8")
    findings = []
    if PAGE_ROOT.search(text) and not ORIENTATION.search(text):
        findings.append(f"{path}: page or dialog without allowedOrientations")
    for number, line in enumerate(text.splitlines(), 1):
        code = without_comment(line)
        missing = MISSING.match(code)
        if missing:
            findings.append(f"{path}:{number}: {missing.group(1)} does not exist in Silica 1.2")
        if FIXED_COLOUR.search(code) and not REASON.search(line):
            findings.append(f"{path}:{number}: fixed colour, use Theme: {line.strip()}")
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("directory", type=Path, nargs="?", default=Path("qml"))
    args = parser.parse_args()
    files = sorted(args.directory.rglob("*.qml"))
    if not files:
        parser.error(f"no QML files in {args.directory}")
    findings = [finding for path in files for finding in check(path)]
    for finding in findings:
        print(finding)
    if findings:
        sys.exit(1)
    print(f"ok: QML rules ({len(files)} files)")


if __name__ == "__main__":
    main()
