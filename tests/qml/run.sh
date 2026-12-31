#!/usr/bin/env bash
# Runs the QML tests. Called by scripts/check.sh inside the container.
set -euo pipefail
cd "$(dirname "$0")"
export HOME=/tmp/home XDG_RUNTIME_DIR=/tmp/runtime
mkdir -p -m 700 "$HOME" "$XDG_RUNTIME_DIR"
exec dbus-run-session -- qmltestrunner -input .
