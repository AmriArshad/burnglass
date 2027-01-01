#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Runs inside the container: starts Plasma on a virtual screen with only our widget in the
# panel, and saves a screenshot to /out. Called by scripts/screenshot.sh, which sets the
# variables. The repo is mounted read-only at /src.
set -euo pipefail

: "${STATE?}" "${THEME:?}" "${HEIGHT:?}" "${PANEL:?}" "${VIEW:?}" "${SCREEN:=1280x900}" "${CROP:=0}" "${FITS:=0}" "${SAVED:=}"
# D-Bus and the services it starts are noisy. Keep that out of the way, but keep our own errors.
if [ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ]; then
    exec 3>&2
    exec dbus-run-session -- "$0" 2>/out/services.log
fi

id=com.github.amriarshad.burnglass
log=/out/session.log
export HOME=/tmp/home XDG_RUNTIME_DIR=/tmp/runtime XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true
export KDE_SESSION_VERSION=6 XDG_CONFIG_DIRS=/etc/xdg LIBGL_ALWAYS_SOFTWARE=1
export QT_LOGGING_RULES="qml=true;js=true" QT_FORCE_STDERR_LOGGING=1
# With the file name, so that screenshot.sh can tell which messages are ours.
export QT_MESSAGE_PATTERN="%{category}: %{file}:%{line} %{message}"
mkdir -p -m 700 "$XDG_RUNTIME_DIR"
[ -d /home-in ] && cp -r /home-in "$HOME"
mkdir -p "$HOME/.config"

fail() {
    trap - ERR
    echo "session: $*" >&3
    tail -n 40 "$log" >&3 || true
    exit 1
}
trap 'fail "stopped at line $LINENO"' ERR
wait_for() { # seconds, text, command...
    local tries=$(($1 * 5)) what=$2
    shift 2
    until "$@" >/dev/null 2>&1; do
        tries=$((tries - 1))
        [ "$tries" -gt 0 ] || fail "timed out waiting for $what"
        sleep 0.2
    done
}

# A real install, as a user does it.
/src/install.sh >"$log" 2>&1 || fail "the widget did not install"

case $THEME in
    light) scheme=BreezeLight look=org.kde.breeze.desktop ;;
    dark) scheme=BreezeDark look=org.kde.breezedark.desktop ;;
    *) fail "unknown theme $THEME" ;;
esac
cp "/usr/share/color-schemes/$scheme.colors" "$HOME/.config/kdeglobals"
kwriteconfig6 --file kdeglobals --group General --key ColorScheme "$scheme"
kwriteconfig6 --file kdeglobals --group KDE --key LookAndFeelPackage "$look"
kwriteconfig6 --file kdeglobals --group KDE --key AnimationDurationFactor 0
kwriteconfig6 --file kwalletrc --group Wallet --key Enabled false

# location: 3 top, 4 bottom, 5 left, 6 right. formfactor: 2 horizontal, 3 vertical.
case $PANEL in
    top) location=3 formfactor=2 ;;
    bottom) location=4 formfactor=2 ;;
    left) location=5 formfactor=3 ;;
    right) location=6 formfactor=3 ;;
    *) fail "unknown panel position $PANEL" ;;
esac
cat >"$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc" <<EOF
[Containments][1]
activityId=
formfactor=0
immutability=1
lastScreen=0
location=0
plugin=org.kde.desktopcontainment
wallpaperplugin=org.kde.image

[Containments][2]
activityId=
formfactor=$formfactor
immutability=1
lastScreen=0
location=$location
plugin=org.kde.panel
wallpaperplugin=org.kde.image

[Containments][2][Applets][3]
immutability=1
plugin=$id

[Containments][2][Applets][3][Configuration][General]
sampleState=$STATE

[Containments][2][General]
AppletOrder=3
EOF
if [ -n "$SAVED" ]; then
    printf '\n[Containments][2][Applets][3][Configuration]\npopupWidth=%s\npopupHeight=%s\n' \
        "${SAVED%x*}" "${SAVED#*x}" >>"$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc"
fi
convert -size "$SCREEN" xc:'#6e788c' /tmp/plain.png

cat >"$HOME/.config/plasmashellrc" <<EOF
[PlasmaViews][Panel 2]
floating=0

[PlasmaViews][Panel 2][Defaults]
thickness=$HEIGHT
EOF

# Writes down which of its commands the widget runs.
mkdir -p /tmp/bin
printf '#!/bin/sh\necho "$2" >>/out/commands\nexec /usr/bin/python3 "$@"\n' >/tmp/bin/python3
chmod +x /tmp/bin/python3
export PATH=/tmp/bin:$PATH

export DISPLAY=:99
Xvfb :99 -screen 0 "${SCREEN}x24" -nolisten tcp >>"$log" 2>&1 &
wait_for 10 "the virtual screen" xdpyinfo
QT_QPA_PLATFORM='' kwin_wayland --x11-display :99 --width "${SCREEN%x*}" --height "${SCREEN#*x}" \
    --socket wayland-test --no-lockscreen --no-global-shortcuts >>"$log" 2>&1 &
wait_for 20 "kwin" test -S "$XDG_RUNTIME_DIR/wayland-test"
export WAYLAND_DISPLAY=wayland-test QT_QPA_PLATFORM=wayland
# Services that D-Bus starts, such as the activity manager, need the same variables.
dbus-update-activation-environment --all >>"$log" 2>&1
plasmashell --no-respawn >>"$log" 2>&1 &
shell=$!
wait_for 40 "plasmashell" qdbus6 org.kde.plasmashell /PlasmaShell

shoot() { import -window root "$1"; }
# Waits until three pictures in a row are the same.
settle() {
    local last="" now same=0 tries=40
    while [ $tries -gt 0 ]; do
        shoot /tmp/now.png
        now=$(identify -format '%#' /tmp/now.png)
        if [ "$now" = "$last" ]; then same=$((same + 1)); else same=0; fi
        [ $same -ge 2 ] && return
        last=$now
        tries=$((tries - 1))
        sleep 0.5
    done
    fail "the screen did not come to rest"
}
script() { qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "$1"; }
# The box around everything outside the panel that differs between two pictures: WxH+X+Y.
changed() {
    convert "$1" "$2" -fill black -draw "rectangle $bar" -compose difference -composite \
        -threshold 0 -trim -format '%wx%h%O' info: 2>/dev/null
}

wait_for 20 "the widget in the panel" bash -c '
    qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript \
        "print(panels().map(p => p.widgets().map(w => w.type)))" | grep -qx "$0"' "$id"
script 'desktops().forEach(d => { d.wallpaperPlugin = "org.kde.image";
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", "file:///tmp/plain.png"); d.reloadConfig(); })' >>"$log" 2>&1
xdotool mousemove $((${SCREEN%x*} / 2)) $((${SCREEN#*x} - 200))
sleep 3
settle
shoot /tmp/before.png

width=${SCREEN%x*} height=${SCREEN#*x} half=$((HEIGHT / 2))
case $PANEL in
    top) spot="30 $half" strip="560x$HEIGHT+0+0" bar="0,0 $width,$((HEIGHT - 1))" ;;
    bottom) spot="30 $((height - half))" strip="560x$HEIGHT+0+$((height - HEIGHT))" bar="0,$((height - HEIGHT)) $width,$height" ;;
    left) spot="$half 20" strip="${HEIGHT}x400+0+0" bar="0,0 $((HEIGHT - 1)),$height" ;;
    right) spot="$((width - half)) 20" strip="${HEIGHT}x400+$((width - HEIGHT))+0" bar="$((width - HEIGHT)),0 $width,$height" ;;
esac

case $VIEW in
    panel) box=$strip ;;
    popup) xdotool mousemove $spot click 1 ;;
    tooltip) xdotool mousemove $spot && sleep 0.2 && xdotool mousemove_relative 3 1 && sleep 2 ;;
    settings) # the first entry of the context menu
        xdotool mousemove $spot click 3
        sleep 1
        settle
        menu=$(changed /tmp/before.png /tmp/now.png)
        xdotool mousemove $(($(cut -d+ -f2 <<<"$menu") + 60)) $(($(cut -d+ -f3 <<<"$menu") + 18)) click 1
        sleep 2 ;;
    *) fail "unknown view $VIEW" ;;
esac
if [ "$VIEW" != panel ]; then
    sleep 1.5
    settle
    box=$(changed /tmp/before.png /tmp/now.png)
    [[ $box =~ ^[0-9]{2,}x[0-9]{2,}\+[0-9]+\+[0-9]+$ ]] || fail "nothing opened for --view $VIEW"
    echo "session: $VIEW is at $box" >>"$log"
fi
# Without it the drop-down says "Loading" for ever, and looks finished to everything else here.
if [ "$VIEW" = popup ]; then
    grep -qx history /out/commands || fail "the drop-down opened, but never asked for the history"
fi

# Extra steps, separated by ";", with places counted from the corner of what opened:
#   click X,Y   hover X,Y   key NAME   wheel N (down when positive)   wait SECONDS
if [ -n "${DO:-}" ]; then
    left=$(cut -d+ -f2 <<<"$box") top=$(cut -d+ -f3 <<<"$box")
    while read -r verb value; do
        case $verb in
            "") continue ;;
            click | hover)
                xdotool mousemove $((left + ${value%,*} - 2)) $((top + ${value#*,}))
                sleep 0.1
                xdotool mousemove $((left + ${value%,*})) $((top + ${value#*,}))
                [ "$verb" = hover ] || xdotool click 1
                ;;
            key) xdotool key "$value" ;;
            wheel) if [ "$value" -gt 0 ]; then xdotool click --repeat "$value" 5
                else xdotool click --repeat "${value#-}" 4; fi ;;
            wait) sleep "$value" ;;
            *) fail "unknown step: $verb" ;;
        esac
        sleep 0.4
    done < <(tr ';' '\n' <<<"$DO" | sed 's/^ *//')
    sleep 0.6
    settle
fi

shoot /out/shot.png
if [ "$FITS" = 1 ]; then
    box=$(changed /tmp/before.png /out/shot.png)
    [[ $box =~ ^[0-9]{3,}x[0-9]{3,}\+ ]] || fail "the drop-down is not open"
    echo "session: at the end the drop-down is at $box" >>"$log"
    # The scroll bar stands in the right margin, where nothing else has its colour.
    right=$(($(cut -d+ -f2 <<<"$box") + ${box%%x*}))
    bar=$(convert /out/shot.png -crop "12x$(cut -d+ -f1 <<<"${box#*x}")+$((right - 18))+$(cut -d+ -f3 <<<"$box")" \
        +repage -fill black +opaque '#585b70' -fill white -opaque '#585b70' -format '%[fx:int(mean*w*h)]' info:)
    [ "$bar" -lt 50 ] || fail "the drop-down is too low for its content ($box)"
    # Below the last line of text there is only the margin. The edge of the window is left out.
    inside=$((${box%%x*} - 30))x$(($(cut -d+ -f1 <<<"${box#*x}") - 12))
    convert /out/shot.png -crop "$inside+$((right - ${box%%x*} + 15))+$(($(cut -d+ -f3 <<<"$box") + 6))" +repage /tmp/inside.png
    used=$(convert /tmp/inside.png -bordercolor '#1e1e2e' -border 1 -fuzz 3% -trim -format '%[fx:page.y+h]' info:)
    [ $((${inside#*x} - used)) -lt 40 ] || fail "the drop-down has an empty area below its content ($box)"
fi
if [ "$CROP" = 1 ]; then
    convert /out/shot.png -crop "$box" +repage /out/crop.png
    mv /out/crop.png /out/shot.png
fi
kill -0 $shell || fail "plasmashell stopped"
