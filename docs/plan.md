# Burnglass plan

Written 1 January 2027. The lead agent keeps this file true: tick features, correct findings, and say how each finding was checked.

## What the owner asked for

- A KDE widget for the top bar that shows how much of the Claude limits is used, for the week and for the day.
- A click opens a drop-down with more detail: tokens, cost as an API estimate, limits, and a graph of tokens over time for 1 month, 90 days, 1 year and all time.
- Connecting an account should feel like it does in T3 Code: sign in once, and the rest is read for you.
- The T3 Code usage page is the starting point, but Burnglass needs its own look.
- The repo stays private until everything is done. Then it becomes public, so that other people can use it. The owner gives the yes for that step, and posts about it on X.

### The reference screen, in words

T3 Code's usage page has a period switch and a switch between cost, tokens and limits along the top. Below that, a big total with the session count sits beside a filled line graph of tokens per day. Then come a row of totals (processed, cached input, uncached input, output, cache savings), one stacked bar of token types with a legend, and a table of models with cost, share and tokens, each with a thin bar for its share. Take the information from it, not the look.

## The product

**Panel.** The 5-hour limit, the weekly limit and today's tokens. It must be readable at a glance, at the usual panel heights, in horizontal and vertical panels, and in light and dark themes. Claude plans have no daily limit, so "the day" is today's token count. Do not show a daily percentage.

**Drop-down.** In order of importance:

1. Limits: each meter that Claude Code reports, percent used, the time until it resets, and the age of the reading.
2. The history graph, with 1 month, 90 days, 1 year and all time, and a switch between tokens and estimated cost.
3. Totals for the chosen period, and the split by token type.
4. The breakdown by model.
5. One quiet line that says what is counted (see "What the graph can and cannot count").

**States to design, not only the normal one:** first run with no data, Claude Code not installed, not signed in, a stale reading, a limit that is nearly used, a limit that is reached, and a model with no known price.

**Look.** Its own identity, built on the hourglass and burn idea. The owner likes app designs that are bold, retro and playful, and the Catppuccin Mocha colours. Make the one number that matters most clearly the biggest. Separate things with space and thin lines, not boxes. The panel part follows the user's Plasma theme. Motion only where it helps.

## Findings

"Checked" was seen on 1 January 2027 while this plan was written. Everything else must be checked before code relies on it.

### Reading the limits

- **Main way.** `claude -p "/usage" --output-format stream-json --verbose` runs a local command. Checked with Claude Code 2.1.358: it ends in a few seconds, and reports 0 turns and 0 tokens.
- The [Agent SDK reference](https://code.claude.com/docs/en/agent-sdk/typescript) says that the assistant message in that output carries `usage_report`, with `rate_limits.limits`: rows with `kind` (such as `session`, `weekly_all`, `weekly_scoped`), `percent`, `resets_at`, `scope`, `severity` and `is_active`. It comes only when the user is signed in with a Claude plan. The docs call the shape experimental, so parse it defensively and fall back to "no reading". Not checked: the test machine had no plan sign-in, so the rows were never seen. **The first test on the owner's PC must confirm this.**
- Read in the same reference on 31 December 2026: a row also has `group`, and `scope` holds `model.display_name` or `surface.display_name`. `severity` is `normal`, `warning` or `critical` so far. `resets_at` is an ISO 8601 time or `null`. `rate_limits` or `limits` can be `null`, and the whole report is missing for API keys, `setup-token` logins and usage-based billing. The page asks clients to classify a row by `kind` and to keep the server's rows and order.
- **How feature 3 checked this**, on 31 December 2026 with the unmodified Claude Code 2.1.358 and the Agent SDK reference of that day. In a container without a network, `api.anthropic.com` pointed to a small stand-in server on the same machine, with a made-up sign-in and made-up rows. So the program's own behaviour was seen, with rows shaped as the reference says. Real rows from a real plan are still not seen.
- **Flags.** `--safe-mode --setting-sources user --no-session-persistence --strict-mcp-config`, in an empty folder. Checked: 0 turns, 0 tokens, no session file in `projects/`, and no hook ran. Without `--safe-mode`, user-level `SessionStart` and `SessionEnd` hooks do run. Worse, a user's own command or skill called `usage` then runs in place of the built-in one, and sends a request to a model at every reading. Safe mode stops both, and still uses the proxy and other `env` values from the user's settings. Not checked: hooks from an administrator's managed settings, which safe mode may keep.
- **Traffic.** Each run also makes Claude Code's own start-up requests and telemetry, as any session does. `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` stops them, but it also stops the request for the limits, so Burnglass does not set it. `DISABLE_TELEMETRY` leaves the limits working; that choice stays with the user. Burnglass sets `DISABLE_AUTOUPDATER`, so that an update is never stopped halfway.
- **Keys.** `claude -p` always uses `ANTHROPIC_API_KEY` ([authentication page](https://code.claude.com/docs/en/authentication)), but a normal session asks first. Checked: with the key set, a plan sign-in shows no limits. So Burnglass asks without the key first, and with it only when there is no other sign-in. It leaves the key alone when `ANTHROPIC_BASE_URL` is set.
- **Oldest version: 2.1.273.** Checked: 2.1.273 and 2.1.358 give the report. 2.1.200 and 2.1.272 answer without it. 2.1.168 does not know `--safe-mode`, and Burnglass never runs without that flag. Older ones get their own message, `claude_old`.
- **Age.** The [costs page](https://code.claude.com/docs/en/costs) says that the request for plan limits can itself be rate limited, and that Claude Code then shows a last-known reading of up to 60 minutes old. Checked, with answers 429 and 500: the *text* of the answer then repeats the old percentages without any note, but `usage_report` has `limits: null`, and after an hour `rate_limits: null`. So read only the report, never the text. The answer does not say why the limits are missing, so a rate limit normally shows as `no_report`. Also checked: when the last request was less than a minute ago, Claude Code repeats its answer in the report and does not say so. A reading can therefore be up to one minute older than its age says.
- Read slowly (every 5 minutes or more, and when the drop-down opens), back off after a failure, and always show the age.
- **Second way, optional.** The [status line](https://code.claude.com/docs/en/statusline) gets `rate_limits.five_hour` and `rate_limits.seven_day`, each with `used_percentage` and `resets_at`, after a session's first reply. It needs a change to the user's Claude Code settings, so it must be opt-in and must keep an existing status line.

### Signing in

- Anthropic's [legal page](https://code.claude.com/docs/en/legal-and-compliance), checked: third-party developers may not offer Claude.ai login in their own apps, and may not "collect, store, or intermediate Claude.ai credentials or session tokens". Sign-in must complete through Anthropic's own flow. The Claude Code and Anthropic names and logos may not be part of a product's name or logo.
- So the "Sign in" button opens a terminal with `claude auth login`, and `claude auth status --json` tells whether it worked (only as described below). Use only the signed-in yes or no and the plan type from that output, and never save the account's email address.
- Checked with 2.1.358 by feature 3: the output has `loggedIn` and, for a plan, `subscriptionType` (`max` in the test). Signed out it prints `loggedIn: false` and ends with exit code 1. API keys and `CLAUDE_CODE_OAUTH_TOKEN` count as signed in, without a `subscriptionType`. `/usage` itself does not say that nobody is signed in. It gives a plan name whether or not the login still works.
- **Reading must never sign the user out.** The access token lasts some hours, and the first `claude` after that renews it. The renewal token works once. So a `claude` that ends after the server took it, but before the new login is saved, leaves a used one behind, and the next `claude` deletes the login. Checked on 31 December 2026 with 2.1.358 and 2.1.273, a made-up expired login and a stand-in server that accepts each renewal token once:

  | What runs while the server renews | Login afterwards |
  | - | - |
  | `/usage`, answer after 3 or 25 seconds | saved |
  | `/usage`, answer after 40 seconds or never | lost: Claude Code itself gives up after 30 seconds |
  | `/usage`, stopped with SIGTERM, SIGHUP or SIGINT | lost: it ends 2 seconds later without saving |
  | `/usage`, stopped with SIGKILL | a used renewal token stays in the file |
  | `/usage`, and whoever reads its output is gone | saved |
  | Two `/usage` at the same time | saved: the second one waits for the first |
  | `claude auth status`, answer after 1 second or more (2.1.273) or 12 seconds or more (2.1.358) | lost: it does not wait long enough |
  | `claude auth status` with a proxy setting that leads nowhere | not touched: no renewal starts |

  The [changelog](https://code.claude.com/docs/en/changelog) has corrections for several of these cases. Not known: whether the real server forgives a used renewal token.
- **So Burnglass works like this.** `/usage` runs first, and `claude auth status` only after `/usage` ended by itself: when the plan name is unknown or a day old, after a forced reading, or when the answer has no report. It then runs without a network, through `--settings` too, because `env` in the user's settings wins over the environment. After a time-out, a crash or missing limits it does not run. `/usage` gets 180 seconds; with a server that never answers it ended by itself after 37. When Burnglass is stopped, `claude` goes on and ends by itself.
- **A restart of Plasma's shell does not reach `claude`.** The real unit `plasma-plasmashell.service` (6.7.5) has `KillMode=control-group`, so systemd ends everything that the shell had started. Proved on 1 January 2027 with systemd 261 as the first process of a container, a real user session, that unit with our reading as its program, the real Claude Code 2.1.358 and a made-up expired login. Started directly, a restart or a crash of the shell during the renewal signed the user out. So `scope.py` starts `claude` through `systemd-run --user --scope`: then the login was saved in both cases, and the next reading was good.
  - Checked there: environment, folder, arguments, output, exit code and the 180 seconds work as before, and no scope stays behind. Each start writes one line to the user's own log: "Started run-....scope - Burnglass asks Claude Code for its limits."
  - Without systemd, or when `systemd-run` fails or takes more than 10 seconds, `claude` starts directly, without this protection. It never starts twice: inside the scope it waits for a "go" from Burnglass first. Versions of systemd before 254 count as failed.
  - Not checked: the real shell in a real desktop session, and logging out, which still stops `claude`.
- **What remains.** (1) A server that needs more than 30 seconds for the renewal, or an answer that is lost on the way. (2) Logging out or shutting down in the moment of a renewal: the system stops `claude` too. (3) A `claude` that still renews after 180 seconds. Each can happen to any Claude Code session, but Burnglass starts `claude` often, so it is often the one that renews. (4) Managed settings that force a proxy would give `claude auth status` its network back.
- **How feature 9 checked the sign-in window**, on 1 January 2027: in the container with a real Konsole and a stand-in `claude`, from the click to the first reading. The real 2.1.358, without a network, prints an address, asks for a code, and ends with exit code 1 when the login fails. Not checked: a real sign-in, and terminals other than Konsole. Read in [KIO's source](https://github.com/KDE/kio/blob/master/src/gui/kterminallauncherjob.cpp), not in a document: how KDE chooses the terminal.
- **Open.** The unit file of Plasma's shell (`plasma-plasmashell.service`, 6.7.5) leaves `KillMode` at its default. So when the shell restarts or crashes under systemd, systemd should also stop what it had started: a `claude` that reads the limits too, not only when logging out. Not tried, because the container has no systemd. A scope of its own, as the sign-in window has, would prevent it.
- **For features 9 and 11:** do not run `claude auth status` or any other `claude` command yourself, and never stop one. After the sign-in terminal has closed, use `backend.checkLimitsNow()` once and read `setup` and `claude`.

### Reading the tokens

- Claude Code writes sessions to `~/.claude/projects/<project>/<session>.jsonl`, with subagents in `<session>/subagents/`. Respect `CLAUDE_CONFIG_DIR`.
- Each assistant line has `timestamp`, `requestId`, `message.id`, `message.model` and `message.usage`. One reply is written as several lines, and forked sessions repeat lines. Count each message and request once, with the highest value of each token field. Skip the model `<synthetic>`. T3 Code (MIT) solves the same problem, so its behaviour is a useful comparison.
- `usage` splits into input, cache read, cache write (5 minutes and 1 hour, which cost different amounts) and output, with thinking tokens inside output.
- Checked on 31 December 2026 in the logs that Claude Code 2.1.358 wrote on the test machine, by structure only: the fields above are right, every line of a reply had the same `usage` there but its own `timestamp`, and `cache_creation_input_tokens` was the sum of the two kinds in `cache_creation`. Not checked: a real forked session, and logs of older versions.
- Checked by running 2.1.358: `CLAUDE_CONFIG_DIR` is one folder. A comma, a colon or `~` in it is taken as part of the name. Without it, Claude Code uses `~/.claude`, also when `~/.config/claude` exists.
- `CLAUDE_CONFIG_DIR` is often set in a shell's start file only, and Plasma may not have it then. The widget would read `~/.claude` in that case. Until then the sign-in button signs in for `~/.claude` too, so the limits work and the tokens are counted in the wrong folder. Plasma's own way solves it: a file such as `~/.config/plasma-workspace/env/claude.sh` with `export CLAUDE_CONFIG_DIR=...`, then log out and in. Checked with `startplasma-wayland` 6.7.5: what it starts has the variable. So there is no "Claude folder" setting: the log reader, the `claude` command and the sign-in terminal must all use the same folder, and with this file they do. The README should say so.
- `usage` does not hold everything: tokens of an [advisor](https://platform.claude.com/docs/en/agents-and-tools/tool-use/advisor-tool), of a [compaction inside a request](https://platform.claude.com/docs/en/build-with-claude/compaction-threshold) and of a model that [another one took over from](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/server-side-fallback/pricing) are only in `usage.iterations`. Read in the API docs; not seen in a real log. T3 Code counts the advisor's too, but not the other two.
- The [sessions page](https://code.claude.com/docs/en/sessions) says that the log format is internal and can change with any release. Claude Code can also shorten a log after a compaction (`CLAUDE_CODE_TRANSCRIPT_LOCAL_GC`), so a file can be rewritten.
- Logs can be large. Remember how far each file was read, and read only what is new.
- Days follow the user's local time zone. Test the hours around midnight and daylight saving.

### Keeping the history

- Checked in the [settings reference](https://code.claude.com/docs/en/settings-reference): Claude Code deletes transcripts after 30 days by default (`cleanupPeriodDays`). Sessions from Claude Desktop are kept.
- So Burnglass keeps its own archive under `$XDG_DATA_HOME/burnglass`, as daily totals per model. A total never goes down because a log was deleted. Reading the same log twice must not count it twice.
- That needs more than daily totals: the archive also keeps a hash and the token counts of every reply, about 40 MB for a million (measured on 31 December 2026). [data.md](data.md) says why old ones are not dropped.
- Python's SQLite module can be a package of its own. Without it the widget shows its limits and says why there is no history. On Arch Linux it needs the package `sqlite`, which Arch lists as optional for `python` (read on its package page on 1 January 2027, not tried). `install.sh` stops when the module is missing.

### Importing T3 Code's history

- Possible, from its [source](https://github.com/pingdotgg/t3code), read on 1 January 2027: the server keeps `usage-scan-cache-v23.json` in its state folder (`userdata` under its base folder), with usage records that stay after Claude Code deletes the transcript. Its default is 92 days (`usageHistoryRetentionDays`), and it can be set to `unlimited`.
- The file is internal, compact and versioned (the name was `v23` that day), so support the versions that you can test and refuse others with a clear message. Not checked: a real file from a real install.
- Read again on 1 January 2027 at commit `ad49dc16b87e309e4b267507a85ca9fbbd06d311`, with the last commit of every version from 4 to 23: the file has one row per reply, with its time and the ids from Claude Code's log, so local days and prompt bands can be worked out. Since version 20 (December 2026) there is a second file, `.changes`, that an import must read too. The one-hour cache writes are marked since version 13 (November 2026). Burnglass reads 13 to 23; the stable releases 0.1.13 to 0.1.18 wrote 17, 18, 21 and 23. [data.md](data.md) has the details.
- **Not checked: a file that T3 Code's own code wrote.** The tests use files that were made by hand from its source. T3 Code's code was not run. The owner's real file is the first real test.
- Import only the Claude records, read only, once per file. Days that both sources cover must not be counted twice.

### What the graph can and cannot count

Local logs cover this computer only. Claude in the browser, on a phone, on another computer and in cloud sessions counts toward the limits but is not in the graph. The widget says so in one line.

### Cost estimate

The cost is what the same tokens would cost on the API at list price. It is not a bill. Ship a small price table with its date and [source](https://platform.claude.com/docs/en/about-claude/pricing), including cache prices. A model without a price shows its tokens and "no price", and the total says that it is partial.

Checked on 31 December 2026 against that page and Anthropic's release notes:

- Cache reads do not cost the same share of the input price on every model: 0.1, 0.05 or 0.025 times. Cache writes are 1.25 times (5 minutes) and 2 times (1 hour) on every model.
- Haiku 5.5 costs five times as much for a prompt of more than 100,000 tokens. So the archive keeps long and short prompts apart ("Prompt bands" in [data.md](data.md)).
- [prices.md](prices.md) lists everything that the estimate leaves out.

### Existing widgets

[Limit Rings](https://github.com/Flexomatic81/limit-rings) (MIT) and [claude-usage-kdewidget](https://github.com/Davidaprilio/claude-usage-kdewidget) (GPL) are reported to read the login token and call an undocumented endpoint. Burnglass does not. [plasma-prayer-times](https://github.com/AmriArshad/plasma-prayer-times) is the owner's own Plasma 6 widget: a Python script that prints JSON, with a QML front end. The same shape suits Burnglass.

### Installing

Checked on 1 January 2027 in the container, with Plasma 6.7.5 and a running panel:

- `kpackagetool6` replaces an installed widget by deleting the old version first. When the widget folder is a link, `--remove` deletes what the link points to. So `install.sh` moves the folders itself, and can put the old version back.
- A new widget is in the widget list at once. Only when Plasma read its widgets a few seconds before the installation, the list can still be the old one: closing it and opening it again some seconds later helped. `kpackagetool6 --install` is no different.
- After an update the old QML runs on until Plasma's shell starts again. After an uninstall the widget stays in the panel until the user removes it there. Neither `install.sh` nor `kpackagetool6` changes that.
- The icon of the widget list must be in the icon theme. `install.sh` puts it into the user's `hicolor` folder, and a running Plasma finds it there.
- Plasma accepts `metadata.json` with and without a licence field.

### Testing Plasma in the cloud

- Ubuntu 24.04 has Plasma 5.27, which is too old. The `kdeneon/plasma:user` Docker image is also 5.27.
- Checked by running it: the `ubuntu:26.10` Docker image with Plasma 6.7.5 from the Ubuntu archive runs a real plasmashell panel. KWin runs as a Wayland compositor inside a virtual X screen (Xvfb), which gives screenshots and mouse clicks. One picture takes 6 to 10 seconds. See `docs/development.md`.
- Checked in that panel: Plasma5Support's `executable` data source still runs a script asynchronously in Plasma 6.7, and passes a 400 kB document whole. A source name runs again only when it is new or was disconnected.
- Checked: the scripting call `showConfigurationInterface()` opens nothing there, so the test opens the settings window through the context menu. KWin's file capability must be removed for it to start in a container.
- Not checked: Plasma older than 6.7, a real graphics card, fractional scaling.
- The KDE neon and Arch package servers were blocked by the network settings that day.
- Only the owner can test Arch Linux with a real Wayland panel, a real signed-in Claude Code, and real history.

## Features, one pull request each

Agree the JSON between the Python side and the QML side in feature 1. After that, features in the same group can be built at the same time.

**Group A, first**

- [x] 1. **Base.** Folder layout, widget metadata (`com.github.amriarshad.burnglass`), the JSON contract in `docs/data.md`, a sample-data generator, `scripts/check.sh` (unit tests, QML lint, and a scan for personal data), and a container that shows the widget in real Plasma 6 and saves a screenshot.

**Group B, side by side**

- [x] 2. **Token reader.** Reads Claude Code's logs into daily totals per model. Includes duplicates, subagents, broken lines and partly written files.
- [x] 3. **Limit reader.** Reads the limits and the sign-in state through the `claude` command, with the age of the reading, back-off and clear error states.
- [x] 4. **Panel view.** Built on sample data, with every state in "The product".
- [x] 5. **Cost estimate.** The price table and the calculation.

**Group C, side by side after B**

- [x] 6. **History archive.** Lasting daily totals that survive deleted logs. Needs 2.
- [x] 7. **Drop-down: limits, totals and models.** Needs 3 and 5.
- [x] 8. **Drop-down: history graph.** 1 month, 90 days, 1 year and all time, tokens or cost, with the exact number on hover. Built on sample data, then joined to 6.

**Group D, side by side after C**

- [ ] 9. **Sign-in and first run.** The guided path from a new install to the first reading.
- [x] 10. **T3 Code import.** Needs 6.
- [x] 11. **Settings.** What the panel shows, how often to read, and the import.

**Group E, last**

- [ ] 12. **Ready for other people.** `install.sh`, update and uninstall, a README with screenshots from sample data, a licence, and a clean install in a fresh container by an agent that follows only the README.
- [ ] 13. **Whole-product review.** A fresh agent tests everything together, checks the login and privacy rules in the code, and scans the full git history for personal data.

Then stop and give the owner: the install steps for Arch Linux, screenshots of each view, and a short list of what only they can test. Problems that the owner finds become new pull requests.

## Waits for the owner

- Making the repo public, and any release.
- Everything on X. The owner posts it. Pictures for it use sample data.
