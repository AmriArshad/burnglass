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

# The checks run in lanes, side by side. Each lane does its steps one after the other and writes
# into files of its own. It ends with 0 when it came to its end, also when a step failed. Only
# when it cannot write down a failure, for example on a full disk, it ends with an error itself.
work=$(mktemp -d) || exit 1
label=burnglass-check=$$-$RANDOM
lanes=() pids=() failed=()
step() { # name, command...
    local name=$1
    shift
    echo "== $name"
    "$@" </dev/null || echo "$name" >>"$work/$lane.failed" || unsaved=1
}
start() { # lane, a function with the same name
    local lane=$1 unsaved=0
    (trap - EXIT; "$lane"; exit $unsaved) >"$work/$lane.log" 2>&1 &
    lanes+=("$lane") pids+=($!)
}
in_container() {
    "$engine" run --rm --label "$label" --network none -v "$PWD:/src:ro" -e QT_QPA_PLATFORM=offscreen \
        -e PYTHONDONTWRITEBYTECODE=1 "$image" "$@"
}
# Nothing may go on after this script, also when somebody stops it.
clean_up() {
    local pid left
    for pid in "${pids[@]}"; do kill -TERM -- "-$pid" 2>/dev/null; done
    if [ $quick = 0 ] && left=$("$engine" ps -aq --filter "label=$label" 2>/dev/null) && [ -n "$left" ]; then
        "$engine" rm -f $left >/dev/null 2>&1
    fi
    wait
    rm -rf "$work"
}
trap clean_up EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

export PYTHONDONTWRITEBYTECODE=1
host() {
    step "Python tests" python3 -W error -m unittest discover -s tests -t .
    step "Personal data" python3 scripts/scan_personal.py
    local script
    for script in install.sh scripts/*.sh container/*.sh; do step "Syntax of $script" bash -n "$script"; done
}
container() {
    step "Python tests in the container" in_container python3 -W error -m unittest discover -s tests -t .
}
# Only these two start Plasma, which needs more than one core: so two at most at the same time.
qml() {
    step "QML lint" in_container python3 scripts/lint_qml.py
    step "QML tests" in_container tests/qml/run.sh
    step "Install, update and remove" in_container container/install-test.sh
    step "The settings window" scripts/screenshot.sh --view settings --out build/check/settings.png
    # A saved height that is too large must not leave an empty area below.
    step "The drop-down fits short content" scripts/screenshot.sh --view popup --state claude-missing \
        --saved 504x760 --fits --out build/check/short.png
}
plasma() {
    step "The widget in a real panel" scripts/screenshot.sh --view popup --out build/check/popup.png
    # A new user's history comes so fast that an old, lower size of the window can win.
    rm -rf build/check/home
    step "A made-up home" python3 -m tests.support.small_home build/check/home
    local small=(scripts/screenshot.sh --view popup --state live --home build/check/home --screen 1280x1200 --fits)
    step "The drop-down fits a small history" "${small[@]}" --out build/check/small.png
    step "The drop-down ignores a saved height" "${small[@]}" --saved 504x240 --out build/check/saved.png
}

set -m  # a process group for each lane, so that clean_up reaches all of it
start host
if [ $quick = 0 ]; then
    if command -v "$engine" >/dev/null && "$engine" image inspect "$image" >/dev/null 2>&1; then
        start container
        start qml
        start plasma
    else
        echo "check: no image $image. Start $engine and run scripts/container-build.sh" >&2
        failed+=("container image")
    fi
fi
set +m

for i in "${!lanes[@]}"; do
    lane=${lanes[i]}
    wait "${pids[i]}" || failed+=("$lane stopped early, or could not write down a failure")
    cat "$work/$lane.log"
    [ ! -e "$work/$lane.failed" ] || while read -r name; do failed+=("$name"); done <"$work/$lane.failed"
done
pids=()

if [ ${#failed[@]} -gt 0 ]; then
    printf 'FAILED: %s\n' "${failed[@]}" >&2
    exit 1
fi
if [ $quick = 1 ]; then echo "Quick checks passed. The QML checks did not run."; else echo "All checks passed."; fi
