#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Runs inside the container: installs, updates and removes the widget with Plasma's real tools.
# tests/test_install.py has the other cases, with stand-ins for those tools.
set -euo pipefail

export HOME=/tmp/install-test
id=com.github.amriarshad.burnglass
widget=$HOME/.local/share/plasma/plasmoids/$id
mkdir -p "$HOME/.local/share/burnglass"
echo history >"$HOME/.local/share/burnglass/kept"
cp -R /src/package /src/install.sh "$HOME/"

fail() { echo "install-test: $*" >&2; exit 1; }
expect() { # words, command...
    local words=$1 said
    shift
    said=$("$@" 2>&1) || fail "$* ended with an error: $said"
    [[ $said = *"$words"* ]] || fail "$* did not say \"$words\", but: $said"
    [[ $said != *Note:* ]] || fail "the version of Plasma was not found"
}
listed() { kpackagetool6 --type Plasma/Applet --list | grep -qx "$id"; }

expect "is installed" "$HOME/install.sh"
listed || fail "Plasma does not list the widget after the installation"
expect "already installed" "$HOME/install.sh"
echo "// changed" >>"$HOME/package/contents/ui/main.qml"
expect "is updated" "$HOME/install.sh"
listed || fail "Plasma does not list the widget after the update"
grep -q "// changed" "$widget/contents/ui/main.qml" || fail "the update did not arrive"
expect "is removed" "$HOME/install.sh" --uninstall
! listed || fail "Plasma still lists the widget"
[ "$(cat "$HOME/.local/share/burnglass/kept")" = history ] || fail "the history is gone"
echo "install-test: passed"
