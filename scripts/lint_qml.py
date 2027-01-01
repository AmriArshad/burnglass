#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs qmllint on the package. Every warning fails, except one that Plasma causes.

Plasma puts i18n() and its family into each widget at run time, where qmllint cannot see them.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent / "package" / "contents"
files = sorted(str(path) for path in root.rglob("*.qml"))
if not files:
    sys.exit("lint_qml: found no QML files")

run = subprocess.run(["qmllint", "--json", "-", *files], capture_output=True, text=True)
report = json.loads(run.stdout)
if len(report["files"]) != len(files):
    sys.exit(f"lint_qml: asked for {len(files)} files, qmllint reported {len(report['files'])}")

found = 0
for entry in report["files"]:
    source = Path(entry["filename"]).read_text(encoding="utf-8").splitlines()
    for warning in entry["warnings"]:
        line, column = warning.get("line", 0), warning.get("column", 0)
        at = source[line - 1][column - 1:] if line else ""
        if warning["id"] == "unqualified" and re.match(r"i18nc?p?\(", at):
            continue
        found += 1
        name = Path(entry["filename"]).relative_to(root)
        print(f"{name}:{line}:{column}: {warning['message']} [{warning['id']}]")
    if not entry["success"] and not entry["warnings"]:
        found += 1
        print(f"{entry['filename']}: qmllint failed without a message")
print(f"lint_qml: {len(files)} files, {found} problems")
sys.exit(1 if found else 0)
