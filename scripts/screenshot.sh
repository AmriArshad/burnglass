#!/usr/bin/env bash
# Shows the widget in a real Plasma 6 panel inside the container and saves a picture.
# Fails when the widget's QML logs anything, so a clean run also means no QML errors.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)

usage() {
    cat <<'EOF'
Usage: scripts/screenshot.sh [options]

  --state NAME    sample state (default normal); see: python3 package/contents/code/main.py --help
                  "live" uses no sample data: a new, empty home folder, or --home
  --theme NAME    light or dark (default dark)
  --panel PLACE   top, bottom, left or right (default top); left and right are vertical
  --height N      thickness of the panel in pixels (default 36)
  --view NAME     panel, popup, tooltip or settings (default panel)
  --do STEPS      steps after it opened, places counted from its corner, for example
                  "click 100,40; hover 300,200; key Escape; wheel 5; wait 2"
  --crop          only the panel strip, or only what opened
  --screen WxH    size of the virtual screen (default 1280x900)
  --home DIR      with --state live: copied in as the home folder (made-up files only)
  --out FILE      default build/screenshots/<view>-<state>-<theme>-<panel>-<height>.png
  --fits          fail when the drop-down is lower or higher than its content, after the steps
  --saved WxH     the size that Plasma saved for the drop-down when it was last closed
  --log           print the session log
EOF
}

state=normal theme=dark panel=top height=36 view=panel steps="" crop=0 screen=1280x900 home="" out="" fits=0 saved="" show_log=0
while [ $# -gt 0 ]; do
    case $1 in
        --state) state=$2; shift ;;
        --theme) theme=$2; shift ;;
        --panel) panel=$2; shift ;;
        --height) height=$2; shift ;;
        --view) view=$2; shift ;;
        --do) steps=$2; shift ;;
        --screen) screen=$2; shift ;;
        --home) home=$(cd "$2" && pwd); shift ;;
        --out) out=$2; shift ;;
        --crop) crop=1 ;;
        --fits) fits=1 ;;
        --saved) saved=$2; shift ;;
        --log) show_log=1 ;;
        -h | --help) usage; exit ;;
        *) echo "screenshot: unknown option $1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done
[ -z "$home" ] || [ "$state" = live ] || { echo "screenshot: --home needs --state live" >&2; exit 2; }
out=${out:-$repo/build/screenshots/$view-$state-$theme-$panel-$height.png}

engine=${BURNGLASS_ENGINE:-docker}
image=${BURNGLASS_IMAGE:-burnglass-plasma:26.10}
"$engine" image inspect "$image" >/dev/null 2>&1 || {
    echo "screenshot: no image $image. Run scripts/container-build.sh, and check that $engine runs." >&2
    exit 1
}
# Test the state here: in the widget a wrong one would only be an error message on the screen.
[ "$state" = live ] || python3 "$repo/package/contents/code/main.py" snapshot --sample "$state" >/dev/null

work=$(mktemp -d)
name=burnglass-shot-$$-$RANDOM
trap '"$engine" rm -f "$name" >/dev/null 2>&1; rm -rf "$work"' EXIT

mounts=(-v "$repo:/src:ro")
[ -z "$home" ] || mounts+=(-v "$home:/home-in:ro")
status=0
"$engine" run --name "$name" --network none "${mounts[@]}" \
    -e STATE="${state/#live/}" -e THEME="$theme" -e PANEL="$panel" -e HEIGHT="$height" \
    -e VIEW="$view" -e DO="$steps" -e CROP="$crop" -e SCREEN="$screen" -e FITS="$fits" -e SAVED="$saved" \
    "$image" container/session.sh || status=$?
"$engine" cp -q "$name:/out/." "$work"
[ "$show_log" = 0 ] || cat "$work/session.log"
[ "$status" = 0 ] || { echo "screenshot: the session failed" >&2; exit 1; }

# Any line that names one of our files is an error or a forgotten console.log. The last
# patterns are errors that Plasma reports without the file. Two lines are not ours: the install
# message, and what Plasma's settings window logs for every widget (its own clock too).
if grep -nE 'burnglass/+contents/|burnglass.*(error|fail)|(error|fail).*burnglass|(Reference|Type|Syntax|Range)Error|is not a type|is not installed' \
    "$work/session.log" | grep -vE 'Successfully installed|/ui/config/.*Created graphical object was not placed' >&2; then
    echo "screenshot: the widget logged the lines above" >&2
    exit 1
fi
mkdir -p "$(dirname "$out")"
cp "$work/shot.png" "$out"
echo "$out"
