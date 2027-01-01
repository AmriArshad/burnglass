# Working on Burnglass

The layout, the data and who owns which file are in [data.md](data.md).

## Once per computer

You need git, Python 3.11 or newer, and Docker (or Podman with `BURNGLASS_ENGINE=podman`, not tested).

```sh
scripts/container-build.sh
```

This builds `burnglass-plasma:26.10`: Ubuntu 26.10 with Plasma 6.7, about 2 GB. The script lists settings for a proxy, a private CA and another mirror.

## Checks

```sh
scripts/check.sh           # everything; needed before a merge
scripts/check.sh --quick   # Python tests and the personal data scan; no container
```

A missing tool is a failure, not a skip. The checks run in four lanes side by side, so the whole takes about a minute, and the output of a lane appears when the lane is done. At most two lanes start Plasma. `tests/test_check.py` makes sure that every step can still fail the script: add new steps there too. `check.sh` also runs the widget in a real panel, and fails when its QML logs anything, `console.log` included.

- Python tests are in `tests/test_*.py`. `tests/support/log_tree.py` writes a made-up Claude Code folder and knows the right totals for it.
- QML tests are in `tests/qml/tst_*.qml`.
- The personal data scan covers files and their names, the history, commit messages, tags and the notes inside PNG pictures. It tells you where a match is, not what it is. Commit first and it is in the history, so run the quick checks before a commit. It cannot see what a picture shows.
- Tests with the real `claude` command run only in a container, never directly on your computer: there they could use or damage your own sign-in. The tests in `tests/` use a made-up `claude`.

## Before you commit and push

Commits are public, so the scan accepts only addresses that GitHub gives you to hide your own. You find yours on GitHub under Settings, Emails:

```sh
git config user.email "NUMBER+NAME@users.noreply.github.com"
```

Do not add `Co-Authored-By` lines. The scan refuses them, because they often hold a real address.

`scripts/check.sh` turns on a git hook for this folder. It runs the quick checks before every push and stops the push when they fail. On a branch whose name starts with `wip/` it runs only the scan.

## The installer

`install.sh` copies `package/` and the icon into the user's home folder. To try a change in your own panel, run it again and restart the shell: `systemctl --user restart plasma-plasmashell`. `tests/test_install.py` runs it with stand-ins for Plasma's programs, and `container/install-test.sh` with the real ones.

## Licence

Burnglass is `GPL-3.0-or-later`, chosen by the owner on 1 January 2027. New programs, which are files that start with `#!`, name it in their second line; `tests/test_licence.py` checks that. Code from other projects can only come in when its licence fits the GPL, and its notice must come with it. The colours in `Mocha.qml` are values from Catppuccin's palette (MIT), not code.

## Screenshots

```sh
scripts/screenshot.sh --view popup --state near --theme light --crop
scripts/screenshot.sh --panel left --height 48 --state stale
scripts/screenshot.sh --view popup --do "hover 200,150"
scripts/screenshot.sh --state live --home some/made-up/home --view popup
scripts/screenshot.sh --help
```

Each run installs the widget with `install.sh`, starts KWin (Wayland) and plasmashell on a virtual screen with only our widget in the panel, and takes 6 to 10 seconds. Pictures go to `build/screenshots/`, which git ignores. The container has no network.

`--fits` fails when the drop-down is lower or higher than its content, and `--saved 504x240` starts with a size that Plasma saved earlier. `python3 -m tests.support.small_home FOLDER` writes the home of a new user, whose history loads much faster than the sample data.

`--home` copies a folder in as the home folder, for example with made-up logs in `.claude/projects/`. A fake `claude` command in `.local/bin/` is only found if the code looks there, because that folder is not in the container's `PATH`, and may be missing from Plasma's `PATH` on a real computer.

The image has no terminal, so "Sign in" shows the command to copy. To see the real window, build another image on top of it with the package `konsole`, and name it in `BURNGLASS_IMAGE`.
