#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Runs the QML tests. Called by scripts/check.sh inside the container.
set -euo pipefail
cd "$(dirname "$0")"
export HOME=/tmp/home XDG_RUNTIME_DIR=/tmp/runtime
export TZ=Europe/Amsterdam  # has days of 23 and 25 hours, which UTC would hide
mkdir -p -m 700 "$HOME" "$XDG_RUNTIME_DIR"
# The second run has a locale that writes 1.234 for our 1,234. It only reads the variable, so the
# locale does not have to be installed.
dbus-run-session -- qmltestrunner -input .
LC_ALL=de_DE.UTF-8 dbus-run-session -- qmltestrunner -input german.qml
