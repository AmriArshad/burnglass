#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Installs Burnglass for this user, or updates it. Needs no root and no network.
#   ./install.sh               install, or update when it is there already
#   ./install.sh --uninstall   remove it; the token history stays
set -euo pipefail

id=com.github.amriarshad.burnglass
# The folders that Plasma finds python3 in. A newer python3 that only the shell knows does not
# help the widget.
system_path=/usr/local/bin:/usr/bin:/bin

usage() {
    cat <<'EOF'
Usage: ./install.sh              install Burnglass for this user, or update it
       ./install.sh --uninstall  remove it; the token history stays

It works for your user only and needs no root rights.
EOF
}

say() { printf '%s\n' "$@"; }
die() {
    printf 'install: %s\n' "$@" >&2
    exit 1
}

exists() { [ -e "$1" ] || [ -L "$1" ]; }  # also a link that leads nowhere

# Everything that is missing, so that one run tells it all.
check_system() {
    local missing=() version python
    command -v plasmashell >/dev/null || missing+=("plasmashell was not found. Burnglass needs KDE Plasma 6.")
    command -v kpackagetool6 >/dev/null || missing+=("kpackagetool6 was not found. It is part of KDE Frameworks 6. The package is called kpackagetool6 on Debian and Ubuntu, and kpackage on Arch Linux.")
    if command -v plasmashell >/dev/null; then
        # "minimal" works without a screen, for example over SSH.
        version=$(QT_QPA_PLATFORM=minimal timeout 20 plasmashell --version 2>/dev/null 9<&- | grep -oE '[0-9]+(\.[0-9]+)+' | head -n 1) || true
        case $version in
            "") say "Note: the version of Plasma is not known. Burnglass needs Plasma 6." ;;
            [1-5].*) missing+=("This is Plasma $version. Burnglass needs Plasma 6.") ;;
        esac
    fi
    python=$(PATH=$system_path:$PATH && command -v python3) || true
    if [ -z "$python" ]; then
        missing+=("python3 was not found. Burnglass needs Python 3.11 or newer. Arch Linux has it in the package python.")
    elif ! "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
        missing+=("$python is too old. Burnglass needs Python 3.11 or newer.")
    elif ! "$python" -c 'import sqlite3' 2>/dev/null; then
        missing+=("$python has no SQLite, which the token history needs. Arch Linux: install the package sqlite. Elsewhere look for a package such as python3-sqlite3.")
    fi
    [ ${#missing[@]} = 0 ] || die "${missing[@]}" "Nothing was changed."
    python3=$python
}

# One line for the content of a folder, without what Python leaves there.
fingerprint() {
    (cd "$1" && find . -name __pycache__ -prune -o -type f -print0 | LC_ALL=C sort -z |
        xargs -0 sha256sum | sha256sum)
}

# The new version is copied and tried in a hidden folder beside the widget. Only then it takes
# the place of the old one, and the old one comes back when anything fails. kpackagetool6 is not
# used for this: it deletes the old version first, and when that is a link, what it points to.
work="" old="" placing=0
clean_up() {
    local status=$?
    trap '' INT TERM HUP
    if [ $status != 0 ] && [ -n "$work" ]; then
        if [ $placing = 1 ]; then rm -rf "$target"; fi
        if exists "$old"; then mv -T "$old" "$target"; fi
        if [ -f "$work/old-icon" ]; then
            mv -T "$work/old-icon" "$icon"
        elif [ $placing = 1 ] && [ -f "$icon" ]; then
            rm -f "$icon"
        fi
        say "install: it did not work, so everything is as it was before." >&2
    fi
    if [ -n "$work" ]; then rm -rf "$work"; fi
}

# One run at a time, or two of them would clean up each other's work. The lock is on the folder
# itself, so no file stays behind, and the system frees it when this script ends in any way.
wait_for_other_run() {
    mkdir -p "$data"
    exec 9<"$data"
    flock -w 60 9 || die "Another install.sh is still running. Try again when it is done."
}

# clean_up puts back what is called old-icon, so it gets that name only when it is complete.
save_icon() {
    if [ -f "$icon" ]; then
        cp "$icon" "$work/copy"
        mv -T "$work/copy" "$work/old-icon"
    fi
}

clean_up_at_the_end() {
    trap clean_up EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM HUP
}

# A run that could not clean up, for example when the power went out
clean_up_earlier() {
    local folder
    for folder in "$widgets"/.burnglass-install.*; do
        exists "$folder" || continue  # there is none
        # A link is a widget that --uninstall moved away. What it leads to is not ours.
        if [ ! -L "$folder" ] && exists "$folder/old" && ! exists "$target"; then mv -T "$folder/old" "$target"; fi
        rm -rf "$folder"
    done
}

install_widget() {
    local updating=0 version
    [ -f "$source/metadata.json" ] && [ -f "$source/contents/code/main.py" ] ||
        die "The folder package is missing beside install.sh. Run it from a full copy of Burnglass."
    check_system
    wait_for_other_run
    clean_up_earlier
    version=$(sed -n 's/.*"Version": *"\([^"]*\)".*/\1/p' "$source/metadata.json")
    if exists "$target"; then updating=1; fi

    if [ -d "$target" ] && [ -f "$icon" ] &&
        [ "$(cat "$source/contents/icons/burnglass.svg")" = "$(cat "$icon")" ] &&
        [ "$(fingerprint "$source")" = "$(fingerprint "$target")" ]; then
        say "Burnglass $version is already installed, and nothing has changed."
        return
    fi

    mkdir -p "$widgets"
    clean_up_at_the_end
    work=$(mktemp -d "$widgets/.burnglass-install.XXXXXX")
    old=$work/old
    cp -R "$source" "$work/new"
    cp "$source/contents/icons/burnglass.svg" "$work/icon"
    chmod -R u+w "$work/new"  # a copy of a read-only folder could not be cleaned up
    find "$work/new" -name __pycache__ -prune -exec rm -rf {} +
    PYTHONDONTWRITEBYTECODE=1 "$python3" "$work/new/contents/code/main.py" snapshot --sample normal >/dev/null ||
        die "The new version does not run on this computer."

    mkdir -p "$(dirname "$icon")"
    if [ $updating = 1 ]; then mv -T "$target" "$old"; fi
    save_icon
    placing=1
    mv -T "$work/new" "$target"
    kpackagetool6 --type Plasma/Applet --show "$id" >/dev/null 2>&1 9<&- ||
        die "Plasma does not accept the widget."
    mv -T "$work/icon" "$icon"

    if [ $updating = 1 ]; then
        say "Burnglass is updated to $version." "" \
            "If it is in your panel, the old version still runs there. Log out and in again to see the new one."
    else
        say "Burnglass $version is installed." "" \
            "Add it to your panel:" \
            "  1. Right-click the panel and choose \"Add or Manage Widgets…\"." \
            "  2. Search for Burnglass, and drag it to the panel. If it is not there," \
            "     close the list, wait a few seconds and open it again." \
            "  3. Choose \"Exit Edit Mode\". Before that, a click opens Plasma's panel settings." \
            "  4. Click Burnglass. It shows what to do next."
    fi
}

uninstall_widget() {
    if [ -d "$data" ]; then
        wait_for_other_run
        clean_up_earlier
    fi
    if exists "$target"; then
        # Only a name changes until the icon is gone, so this needs no space on a full disk.
        clean_up_at_the_end
        work=$widgets/.burnglass-install.removed
        old=$work
        mv -T "$target" "$old"
        trap '' INT TERM HUP  # without the icon there is no way back, so now it goes to the end
        rm -f "$icon"
        work=""
        rm -rf "$old"
        say "Burnglass is removed." "" \
            "If it is still in your panel: right-click the panel, choose \"Show Panel Configuration\"," \
            "move the pointer over Burnglass, and choose \"Remove\"."
    else
        rm -f "$icon"
        say "Burnglass is not installed."
    fi
    if [ -e "$data/burnglass" ]; then
        say "" "Your token history is still there, in case you come back:" "  $data/burnglass" \
            "To delete it too: rm -r $(printf %q "$data/burnglass")"
    fi
}

main() {
    local action=install_widget
    case ${1:-} in
        "") ;;
        --uninstall) action=uninstall_widget ;;
        -h | --help) usage; exit ;;
        *) usage >&2; exit 2 ;;
    esac
    [ $# -le 1 ] || { usage >&2; exit 2; }
    [ "$(id -u)" != 0 ] || die "Run this as your own user, without sudo. Burnglass is installed for one user."

    source=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/package
    # As Qt and Plasma do it: a relative XDG_DATA_HOME does not count.
    data=${XDG_DATA_HOME:-}
    [[ $data = /* ]] || data=${HOME:?}/.local/share
    widgets=$data/plasma/plasmoids
    target=$widgets/$id
    icon=$data/icons/hicolor/scalable/apps/$id.svg
    $action
}

# In one piece, so that an update of this file while it runs changes nothing.
main "$@"
exit
