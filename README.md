# Burnglass

A KDE Plasma 6 panel widget that shows how much of your Claude limits you have used. One click opens your token history. The name is token **burn** plus an hour**glass** counting down to the next reset.

![The panel with the open drop-down](docs/screenshots/overview.png)

*All pictures on this page show made-up data.*

> **Status:** new, and not yet tested on many computers. It was built and tested with Plasma 6.7 in a container. If something does not work, please open an [issue](https://github.com/AmriArshad/burnglass/issues).

## What it shows

- **In the panel:** your 5-hour limit, your weekly limit and the tokens that you used today on this computer. Claude plans have no daily limit, so there is no daily percentage.
- **In the drop-down:** when each limit resets, a graph of tokens or estimated cost for 1 month, 90 days, 1 year or all time, the split by token type, and the split by model.
- **How old each reading is.** An old reading turns grey and says its age.

Claude Code deletes its session logs after 30 days by default. Burnglass keeps its own history, so the graph goes on growing.

![The panel: normal, nearly used, used up, old reading, not signed in, first reading, no Claude Code, Claude Code too old, no plan limits, and no token count](docs/screenshots/panel-states.png)

## What you need

- KDE Plasma 6. It was only tested with 6.7.
- Python 3.11 or newer, with its SQLite module. Burnglass uses no other Python packages.
- [Claude Code](https://code.claude.com/docs/en/setup) 2.1.273 or newer, signed in with a Claude plan. You can also install it later: the widget tells you when it is missing. With an API key there are no plan limits to show, but your tokens are still counted.

## Install

### 1. Get the packages

**Arch Linux.** Python's SQLite module needs the package `sqlite`, which Arch does not install together with Python. These steps were not yet tried on a real Arch Linux.

```sh
sudo pacman -S --needed git python sqlite kpackage
```

**Debian, Ubuntu and others based on them**, if they have Plasma 6:

```sh
sudo apt install git python3 kpackagetool6
```

**Other systems.** You need the commands `git`, `python3` and `kpackagetool6`. The last one is part of KDE Frameworks 6, so most Plasma systems have it already. The installer in the next step says what is missing.

### 2. Install the widget

Run this as your own user, without `sudo`:

```sh
git clone https://github.com/AmriArshad/burnglass.git
cd burnglass
./install.sh
```

The installer needs no network. It puts the widget and its icon into your home folder, below `~/.local/share`. It does not touch Claude Code's files or settings. Keep the `burnglass` folder for updates.

### 3. Add it to your panel

1. Right-click the panel and choose "Add or Manage Widgets…". Older versions of Plasma say "Add Widgets…".
2. Search for Burnglass and drag it to the panel. If it is not in the list, close the list, wait a few seconds and open it again.
3. Choose "Exit Edit Mode". Before that, a click on the widget opens Plasma's panel settings.
4. Click the widget.

![Burnglass in the widget list](docs/screenshots/widget-list.png)

## The first run

The drop-down shows the next step, one at a time:

1. **Claude Code is missing or too old:** a button opens the page that says how to install or update it. When that is done, open the drop-down again. If it is still open, click "Check again".
2. **Not signed in:** the "Sign in" button opens a terminal with `claude auth login`. This is Claude Code's own sign-in, and you finish it in your browser. If no terminal opens, the drop-down shows the command, so that you can run it yourself. You need this only once. If you already use Claude Code, you are probably signed in, and this step does not appear.
3. **The first reading:** the limits appear after a few seconds. If you have many Claude Code logs, the history can take a minute the first time.

![The setup steps in the drop-down](docs/screenshots/setup.png)

## Update

```sh
cd burnglass
git pull
./install.sh
```

If Burnglass is in your panel, log out and in again afterwards. Until then the old version runs there. The installer does not restart anything by itself. Your history and your settings stay.

If an update does not work, the installer puts the old version back.

## Uninstall

1. Right-click the panel, choose "Show Panel Configuration", move the pointer over Burnglass, and choose "Remove".
2. In the `burnglass` folder, run:

   ```sh
   ./install.sh --uninstall
   ```

Your token history stays in `~/.local/share/burnglass`, in case you come back. To delete it for good:

```sh
rm -r ~/.local/share/burnglass
```

If you set `XDG_DATA_HOME`, the folder is there instead. The uninstaller prints the right place.

## Settings

Right-click the widget and choose "Configure Burnglass…".

![The settings window, in a light and a dark theme](docs/screenshots/settings.png)

- **Show in the panel:** the 5-hour limit, the weekly limit, today's tokens and the hourglass. One of them always stays on. A limit that you turn off still appears when it is nearly used.
- **Read the limits every:** 5 minutes to 1 hour.
- **T3 Code history:** see below.

### Import your history from T3 Code

[T3 Code](https://github.com/pingdotgg/t3code) can remember usage whose logs Claude Code has deleted. "Import" adds that usage to your history. "Choose File…" is for a file in an unusual place.

- Only the usage of Claude Code is imported. T3 Code's files are not changed.
- When both sources know a day, Burnglass takes the larger count for each model and never adds the two. You can import again at any time.
- T3 Code's file is not made for other programs, and its format changes often. Burnglass reads versions 13 to 23 of it and refuses others. This was tested with files made by hand from T3 Code's source, not yet with a file from a real installation.

## How it works

### The limits

Burnglass asks Claude Code: it runs `claude -p "/usage"` in the background. This uses no tokens. It happens every 5 minutes, or as often as you choose, and when you open the drop-down. After a failure it waits longer, up to one hour.

Claude Code sends the request to Anthropic, as it does when you type `/usage` yourself. Burnglass itself never contacts Anthropic or any other server.

### The tokens

Burnglass reads the logs that Claude Code writes on this computer, every two minutes.

| Counted | Not counted |
| - | - |
| Claude Code on this computer, also when another program such as T3 Code runs it | Claude in the browser and on a phone |
| Its subagents | Claude Code on other computers and in the cloud |
| Input, cache reads, cache writes and output. Thinking is part of output. | Logs that were deleted before you installed Burnglass, unless you import them from T3 Code |

Your **limits** count all of it, so they can rise while the graph does not.

### The cost

The cost is an **estimate**: what the same tokens would cost on the Claude API at list price. It is not a bill, and it is not what you pay for your plan. Some things are left out, such as web searches and the higher price of fast mode. A model without a known price shows "no price", and the total then has a `≥` in front of it. [docs/prices.md](docs/prices.md) lists the sources and everything that is left out.

## Your data and your sign-in

- **Your login stays with Claude Code.** Burnglass never reads, copies, stores or sends it. It does not open the file with your login.
- **Your usage stays on your computer.** Burnglass sends nothing anywhere and has no telemetry. Claude Code makes its own normal connections when Burnglass starts it, as in any session.
- **What is stored** is in `~/.local/share/burnglass`, and only your user can read it:
  - `history.sqlite3` is your history: token counts, days, model names, and short codes (hashes) that stop a reply from counting twice and remember how far each log was read. Copy this file to make a backup.
  - `limits.json` has the last reading of your limits: the percentages, when they reset, when they were read, the name of your plan, whether you are signed in, and why the last reading failed if it did.
- **What is never stored:** your prompts, Claude's replies, the names of your projects and your email address. Burnglass does read the logs to count the tokens, and they contain your conversations.

**One small risk that remains.** Claude Code renews your sign-in every few hours, and often does so while Burnglass asks it for the limits. If it is cut off in exactly that moment, you may have to sign in again: for example by a shutdown, by a lost connection, or because Burnglass stops a reading that still hangs after three minutes. [docs/plan.md](docs/plan.md#signing-in) has the details.

## When something is wrong

**The installer says that Python has no SQLite.** On Arch Linux, install the package `sqlite`. On other systems, look for a package with a name such as `python3-sqlite3`. Then run the installer again.

**"Claude Code is too old"** Burnglass needs version 2.1.273 or newer. `claude --version` shows yours. [Update Claude Code](https://code.claude.com/docs/en/setup#update-claude-code), then open the drop-down again or click "Check again".

**The graph is empty or the limits are those of another account, and you use `CLAUDE_CONFIG_DIR`.** If you set that variable only in a file of your shell, such as `~/.bashrc` or `~/.zshrc`, then Plasma does not know it, and Burnglass looks in `~/.claude`. Give it to Plasma too:

1. Make the folder:

   ```sh
   mkdir -p ~/.config/plasma-workspace/env
   ```

2. Make the file `~/.config/plasma-workspace/env/claude.sh` with this line, and your own folder in it:

   ```sh
   export CLAUDE_CONFIG_DIR="$HOME/my-claude-folder"
   ```

3. Log out and in again.

**"The saved token history could not be read."** The history file is damaged. Burnglass never changes or deletes such a file, and counts nothing new until you move it away by hand:

```sh
mkdir ~/burnglass-damaged
mv ~/.local/share/burnglass/history.sqlite3* ~/burnglass-damaged/
```

If you have a backup, copy it to `~/.local/share/burnglass/history.sqlite3`. Without one, Burnglass starts again from the logs that Claude Code still has, normally those of the last 30 days. Do not wait longer than that, or those days are lost too.

**"The token history was written by a newer Burnglass. Update Burnglass."** An older version does not touch a history from a newer one. See [Update](#update).

**"Claude Code answered without the limits."** This is often a pause that Anthropic's server asks for. The last reading stays, with its age, and Burnglass tries again by itself. If you see it often, choose a longer time between readings in the settings.

**"Burnglass was updated. Log out and in to finish."** Do that. Your data is safe. This appears only after some updates, when the old version in your panel no longer understands the new files. Log out and in after every other update too.

## Development

[docs/development.md](docs/development.md) shows how to build and test Burnglass. [docs/data.md](docs/data.md) explains how it is put together, and [docs/design.md](docs/design.md) how it looks and why.

## Licence

Copyright (C) 2026-2027 AmriArshad

Burnglass is free software under the [GNU General Public License](LICENSE), version 3 or, if you prefer, any later version (`GPL-3.0-or-later`). You may use, study, change and share it. If you share it, changed or not, you must do so under the same licence and include the source code. It comes without any warranty.

## Credits

- The colours of the drop-down are from [Catppuccin](https://catppuccin.com) Mocha (MIT).
- Burnglass contains no code from T3 Code. Its source was read to learn the format of its usage file.

Burnglass is an independent project. It is not made, endorsed or supported by Anthropic or KDE. Claude is a trademark of Anthropic.
