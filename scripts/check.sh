#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# All checks. A missing tool is a failure, never a skip.
#   scripts/check.sh          everything (needs the container image)
#   scripts/check.sh --quick  only the checks that need no container; not enough for a merge
set -uo pipefail
cd "$(dirname "$0")/.."

# Turns on .githooks/pre-push, also where Claude Code's settings did not.
[[ $(git config core.hooksPath) = .githooks ]] || git config core.hooksPath .githooks

engine=${BURNGLASS_ENGINE:-docker}
image=${BURNGLASS_IMAGE:-burnglass-plasma:26.10}
quick=0
case ${1:-} in
    "") ;;
    --quick) quick=1 ;;
    *) echo "check: unknown option $1" >&2; exit 2 ;;
esac

for tool in git python3; do
    command -v "$tool" >/dev/null || { echo "check: $tool is missing" >&2; exit 1; }
done

failed=()
step() { # name, command...
    local name=$1
    shift
    echo "== $name"
    "$@" || failed+=("$name")
}
in_container() {
    "$engine" run --rm --network none -v "$PWD:/src:ro" -e QT_QPA_PLATFORM=offscreen \
        -e PYTHONDONTWRITEBYTECODE=1 "$image" "$@"
}

export PYTHONDONTWRITEBYTECODE=1
step "Python tests" python3 -W error -m unittest discover -s tests -t .
step "Personal data" python3 scripts/scan_personal.py
for script in install.sh scripts/*.sh container/*.sh; do step "Syntax of $script" bash -n "$script"; done

if [ $quick = 0 ]; then
    if command -v "$engine" >/dev/null && "$engine" image inspect "$image" >/dev/null 2>&1; then
        step "Python tests in the container" in_container python3 -W error -m unittest discover -s tests -t .
        step "QML lint" in_container python3 scripts/lint_qml.py
        step "QML tests" in_container tests/qml/run.sh
        step "Install, update and remove" in_container container/install-test.sh
        step "The widget in a real panel" scripts/screenshot.sh --view popup --out build/check/popup.png
        # A new user's history comes so fast that an old, lower size of the window can win.
        rm -rf build/check/home
        step "A made-up home" python3 -m tests.support.small_home build/check/home
        small=(scripts/screenshot.sh --view popup --state live --home build/check/home --screen 1280x1200 --fits)
        step "The drop-down fits a small history" "${small[@]}" --out build/check/small.png
        step "The drop-down ignores a saved height" "${small[@]}" --saved 504x240 --out build/check/saved.png
        step "The settings window" scripts/screenshot.sh --view settings --out build/check/settings.png
    else
        echo "check: no image $image. Start $engine and run scripts/container-build.sh" >&2
        failed+=("container image")
    fi
fi

if [ ${#failed[@]} -gt 0 ]; then
    printf 'FAILED: %s\n' "${failed[@]}" >&2
    exit 1
fi
if [ $quick = 1 ]; then echo "Quick checks passed. The QML checks did not run."; else echo "All checks passed."; fi
