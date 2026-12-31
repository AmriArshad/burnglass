#!/usr/bin/env bash
# Runs inside the container: starts Plasma on a virtual screen with only our widget in the
# panel, and saves a screenshot to /out. Called by scripts/screenshot.sh, which sets the
# variables. The repo is mounted read-only at /src.
set -euo pipefail

: "${STATE:?}" "${THEME:?}" "${HEIGHT:?}" "${PANEL:?}" "${VIEW:?}" "${SCREEN:=1280x900}"
id=com.github.amriarshad.burnglass
log=/out/session.log
export HOME=/tmp/home XDG_RUNTIME_DIR=/tmp/runtime XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true
export KDE_SESSION_VERSION=6 XDG_CONFIG_DIRS=/etc/xdg LIBGL_ALWAYS_SOFTWARE=1
export QT_LOGGING_RULES="qml=true;js=true" QT_FORCE_STDERR_LOGGING=1
mkdir -p -m 700 "$XDG_RUNTIME_DIR"
mkdir -p "$HOME/.config"

fail() {
    echo "session: $*" >&2
    tail -n 40 "$log" >&2 || true
    exit 1
}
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
kpackagetool6 --type Plasma/Applet --install /src/package >"$log" 2>&1 || fail "the widget did not install"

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
wallpaperplugin=org.kde.color

[Containments][1][Wallpaper][org.kde.color][General]
Color=110,120,140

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
cat >"$HOME/.config/plasmashellrc" <<EOF
[PlasmaViews][Panel 2]
floating=0

[PlasmaViews][Panel 2][Defaults]
thickness=$HEIGHT
EOF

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
# Waits until two pictures in a row are the same.
settle() {
    local last="" now tries=60
    while [ $tries -gt 0 ]; do
        shoot /tmp/now.png
        now=$(identify -format '%#' /tmp/now.png)
        [ "$now" = "$last" ] && return
        last=$now
        tries=$((tries - 1))
        sleep 0.7
    done
    fail "the screen did not come to rest"
}
sleep 4
settle
shoot /out/shot.png
kill -0 $shell || fail "plasmashell stopped"
