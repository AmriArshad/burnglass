# The data contract

How the Python backend and the QML front end talk to each other, and how the Python modules talk to each other. The shape is version **1** (`contract`). Adding a field keeps the version. Removing or changing one raises it, in `contract.py` and in `Backend.qml` together.

See real documents at any time:

```sh
python3 package/contents/code/main.py history --sample normal | python3 -m json.tool | less
```

## Commands

`python3 package/contents/code/main.py COMMAND [options]` prints one JSON document.

| Command | What it does | Speed |
| - | - | - |
| `snapshot` | Prints what is saved. Starts no program and reads no logs. | quick |
| `scan` | Reads new log lines into the archive, then prints as `snapshot`. | slow the first time, then quick |
| `limits` | Asks Claude Code for the limits if a reading is due, then prints as `snapshot`. | seconds |
| `history` | `snapshot` plus the `history` part for the graph and totals. | quick, about 400 kB for a year |
| `sign-in` | Opens the user's terminal with `claude auth login`, waits until that ended, then prints as `snapshot` plus `sign_in`. Reads no limits. | as long as the user needs, an hour at most |
| `import-t3` | Imports T3 Code's history, then prints as `snapshot` plus `import`. | may be slow |

| Option | Meaning |
| - | - |
| `--interval SECONDS` | Wanted time between limit readings, default 300. Also decides when a reading is stale. |
| `--opened` | For `limits`: the user just opened the drop-down, so a reading may come sooner. Back-off still wins. |
| `--force` | For `limits`: read now, also during back-off. Only right after a sign-in, or when the user presses a button for it. |
| `--path FILE` | For `import-t3`: the file. Without it, look in the usual place. |
| `--sample STATE` | Made-up data. Reads and writes nothing. |
| `--now SECONDS` | Only with `--sample`. The default is a fixed moment, so that screenshots are repeatable. |

**Exit codes.** `0`: a full document, also when a part failed and the document lists the problem. `1`: no part could answer, because of a bug in Burnglass (`internal`) or a Python older than 3.11 (`python_old`); only `contract` and `problems` are sure to be there. `2`: a wrong command line, no document. Every command must end by itself: anything that can hang needs its own time limit.

## The document

Times are whole Unix seconds. Days are `YYYY-MM-DD`. `null` means "not known", and is never the same as zero: show a dash or say so, never `0`.

```jsonc
{
  "contract": 1,
  "command": "snapshot",
  "sample": null,              // or the sample state; the screen must then say "Sample data"
  "generated_at": 1799928000,
  "today": "2027-01-14",
  "setup": "ready",            // see below
  "claude": { "installed": true, "signed_in": true, "plan": "max" },  // each may be null
  "sign_in_open": false,       // true while a window of "Sign in" is open, from any widget
  "limits": {
    "status": "ok",            // none, ok, failed, no_plan; see below
    "read_at": 1799927880,     // when these meters were read, not when we last tried
    "stale_at": 1799928780,    // from this moment on the reading is stale
    "next_try_at": 1799928180, // when the next reading is due, back-off included; or null
    "meters": [ {
      "kind": "session",       // the server's word: session, weekly_all, weekly_scoped, or new ones
      "group": "session",
      "scope": null,           // display name of a model or surface, for example "Opus"
      "label": "5-hour limit",
      "percent": 42,
      "resets_at": 1799935980, // or null
      "level": "normal",       // normal, near (80% or a server warning), reached (100%)
      "active": true           // the meter that Claude Code would show if it could show one
    } ]
  },
  // null when not known: nothing was ever scanned, or the archive cannot be read
  "usage_today": { /* Totals */ "models": [ /* ModelTotals */ ] },
  "problems": [ { "source": "limits", "code": "claude_timeout", "message": "..." } ],
  "command_problems": []       // the same shape; see "Problems"
}
```

**Totals**

```jsonc
{
  "tokens": {                  // the types do not overlap; total is their sum
    "input": 0, "cache_read": 0, "cache_write_5m": 0, "cache_write_1h": 0,
    "output": 0,               // thinking tokens are part of output
    "total": 0
  },
  "replies": 0,                // replies from Claude. There is no session count: sessions
                               // cross days, so daily counts of them cannot be added up
  "cost": {
    "usd": 1.5,                // null when tokens exist and none of them has a price
    "cache_savings_usd": 4.2,  // the same tokens without a cache, minus usd; null as usd
    "partial": false,          // true: usd leaves out unpriced_tokens, so it is a lower bound
    "unpriced_tokens": 0
  }
}
```

**ModelTotals** is Totals plus `"model": "claude-opus-4-1"` and `"name": "Opus 4.1"`, the most tokens first. `model` is the Claude API's id without the date of the snapshot. All ids of a model are one entry: with and without a date, with `[1m]`, and the forms on Bedrock and Google Cloud (`models.py`). A model without a price has `usd: null`.

**`history`**, only from the `history` command. It is `null` in the same cases as `usage_today`. A history that was read and is empty has `first_day: null` and no `days`.

```jsonc
"history": {
  "first_day": "2025-12-11",   // null without any history
  "prices": { "date": "2027-01-01", "source": "https://..." },  // or null
  "periods": {                 // "30d", "90d", "365d" and "all"
    "30d": { "from": "2026-12-16", "to": "2027-01-14", /* Totals */ "models": [ /* ModelTotals */ ] }
  },
  "days": [ { "day": "2025-12-11", /* Totals */ "models": [ /* ModelTotals */ ] } ]
}
```

- "1 month" on the screen is `30d`: today and the 29 days before it. In the same way, 90 days and 1 year (365 days) include today.
- `days` runs from `first_day` to today without gaps; a day without use has zeros. When `first_day` is later than a period's `from`, the period is not complete, and the screen should say so.

**`import`**, only from `import-t3`: `{ "days_added": 12, "first_day": "...", "last_day": "..." }`, or `null` when it failed. `command_problems` says why. Importing the same file again gives `days_added: 0` and the same two days. The days are those with Claude replies in the file, also when our own logs already had them.

**`sign_in`**, only from `sign-in`: `{ "result": "done", "command": "~/.local/bin/claude auth login" }`, or `null` with sample data and after an error of ours. `command` is what the user can type instead; it may name a folder of theirs, so show it only to them and save it nowhere.

| `result` | Meaning |
| - | - |
| `done`, `failed` | The login command ended with exit code 0, or with another one (also when the window was closed). Only the next reading says whether somebody is signed in. |
| `no_terminal` | No terminal was found, or none showed a window in 30 seconds. |
| `no_claude` | Claude Code is not installed any more. `command` is `null`. |
| `waiting` | The window is still open after an hour. It stays open; the normal readings notice a later sign-in. |

### `setup`

| Value | Meaning |
| - | - |
| `claude_missing` | Claude Code is not installed. |
| `signed_out` | Claude Code is not signed in. |
| `first_run` | There is no reading and no history yet, and everything that was saved could be read. |
| `ready` | Anything else. Usually there is a reading or some history. When saved files cannot be read, `problems` says so. |

The first that is true wins. History and an old reading can exist in every state except `first_run`, so show them when they are there.

### `limits.status`

It says how the last try to read the limits ended.

| Value | When | `meters` and `read_at` |
| - | - | - |
| `none` | No try has ended yet. | empty, `null` |
| `ok` | Claude Code gave its limits. An empty list is possible: the server reported no meters. | from this try |
| `no_plan` | Claude Code answered and is signed in, but the sign-in check names no Claude plan and the answer has no usage report. API keys and `setup-token` logins are like this. It is an answer, not a problem: `problems` stays empty. | empty, `null` |
| `failed` | Any other end. `problems` says why: not installed, signed out, no answer, or `no_report` when there is a plan but the answer has no limits that can be used. | **the last good ones stay** |

After a failure or a sign-out the last good meters stay, with their own `read_at`. The screen shows them with their age, and `stale_at` and `resets_at` work as always. When `limits.json` itself cannot be read, `status` is `failed` without meters.

### Every state in the plan

| State | How the screen knows | Sample |
| - | - | - |
| Normal | `setup: ready`, every `level: normal` | `normal` |
| First run, no data | `setup: first_run` | `first-run` |
| Claude Code missing | `setup: claude_missing` | `claude-missing` |
| Not signed in | `setup: signed_out` | `signed-out` |
| Stale reading | `now >= limits.stale_at` | `stale` |
| Nearly used | a meter with `level: near` | `near` |
| Reached | a meter with `level: reached` | `reached` |
| Model without a price | that model has `cost.usd: null`, the total has `partial: true` | `no-price` |
| Signed in, no plan limits | `limits.status: no_plan` | `no-plan` |
| Saved history cannot be read | `usage_today: null` and a problem from `archive` | `unreadable` |

**Age and old readings.** Work out ages on the screen from `read_at` and `backend.now`, because they grow while no command runs. A reading is stale two intervals and five minutes after it was read. When `resets_at` has passed, the window has started again: the old percent is about the past, so do not show it as the current one (`Format.hasReset`). A `read_at` in the future means that the clock was set back: `stale_at` is then now, and `Format.age` says that the time is not known.

### Problems

`message` is one plain English sentence that is safe to show. It never holds a path, a project name, an email address or text from a log. Choose behaviour by `code`:

| Source | Codes |
| - | - |
| `limits` | `limits_unreadable` (our own saved file), `claude_missing`, `signed_out`, `claude_old` (older than 2.1.273: only an update helps), `claude_timeout`, `claude_failed`, `no_report` (no usable limits in the answer; also the usual sign of a rate limit, because Claude Code does not say why), `rate_limited` (only when the answer says so) |
| `tokens` | `log_unreadable`, `bad_date` (some replies have an impossible date and are not counted) |
| `archive` | `archive_unreadable`, `archive_newer` (written by a newer Burnglass), `archive_not_saved` (full disk or no permission), `archive_busy` (another process kept it locked for 20 seconds), `sqlite_missing` (some systems package Python's SQLite module apart) |
| `import` | `import_not_found`, `import_unreadable` (no permission, or not a file), `import_damaged` (also half-written files, and files that are not JSON), `import_not_t3` (JSON from something else), `import_unsupported` (the message says whether the version is too new or too old), `import_too_large` (over 2 GB, or over 64 MB for one log), `import_empty` (no Claude replies in it), `bad_date` (the import worked, but some replies have an impossible date and are not counted) |
| `backend` | `python_old`; from QML itself: `python_missing`, `contract` |
| any | `internal`: a bug in that part |
| any | `not_built`, until its feature is done |

There are two lists, because they end in different ways:

- `problems` is about what is saved: the limits, the archive, the prices. Every command prints all of it, so a new reply replaces the old list.
- `command_problems` is about the work of this one command: reading the logs, or an import. It stays on the screen until the same command runs again.

`backend.problems` joins them, and adds what stopped a command from answering at all.

## Local days

`days.local_day()` is the only place that turns a time into a day.

- A reply belongs to the day on the computer's own clock at the reply's `timestamp`, in the time zone that the computer has when Burnglass first reads the reply. Days of 23 and 25 hours need nothing special.
- That day is then fixed. Travelling to another time zone does not move old replies.
- A reply on several log lines gets the day of the earliest line in the scan that first finds it.
- `today` changes at local midnight. The next command brings the new day; the widget runs one at least every two minutes.
- **Impossible days.** A reply before 2023 or later than tomorrow comes from a wrong clock (`days.plausible`). `tokens.py` and `t3import.py` leave such replies out and report `bad_date`. "Later than tomorrow" can also mean that the clock is wrong now, so `tokens.py` reads such a log again when the clock gets near that day. `cli.py` also leaves such rows out of every document, so that one of them can never stretch the graph over fifty years.

## How replies are counted

The rules of `tokens.py`:

- **Files.** Every `*.jsonl` below `projects/` in Claude Code's folder: sessions, forks and subagents at any depth, also behind links. `CLAUDE_CONFIG_DIR` names that folder. It is always one folder: Claude Code takes a comma or a colon as part of the name.
- **One reply, many lines.** Lines with the same message, request and model are one reply, with the highest value of each token field. `scan` gives a reply again whenever it reads another line of it, with what the new lines say. The archive must keep the highest of both.
- **Cache writes.** The split into 5 minutes and 1 hour comes from `cache_creation`. What only the total `cache_creation_input_tokens` has, as in old logs, counts as 5 minutes, because that is the API's default. The number of tokens is right in any case; the cost estimate would be too low if they were 1-hour writes.
- **Work outside `usage`.** The API leaves some tokens out of `usage` and lists them only in `usage.iterations`. An advisor's tokens count as a reply of the advisor's model. A compaction inside a request counts with its reply. When a model stops halfway and another one takes over, the first one's tokens count under its own name if it wrote output. Without output they are left out, because the log does not say whether that try was charged.
- **Not counted.** The model `<synthetic>`, lines without a model or tokens, broken lines, and lines above 32 MB, which no reply can reach. A subagent's total in the main session's log is a repeat of the subagent's own log.
- **Marks.** For each file, under a hash of its path: how far it was read, its size and time, a hash of the last 1,024 bytes before that point, and the day to read it again if a date was impossible. When those bytes changed, the file is read again from the start. A last line without a line break is counted if it is complete, and read again next time.
- **Problems.** `log_unreadable` when a file or folder cannot be read; its mark stays, so nothing is lost when it can be read again. `bad_date` for as long as a log exists with a reply that is left out for its date. The mark of that log has the first future day among them; on the day before it, the log is read again from the start. A clock that was behind therefore loses nothing.

## How the history is kept

The rules of `archive.py`. Everything is in one SQLite file, `history.sqlite3`, that only the user can read. A copy of that file is a full backup, as long as no scan runs and there is no `history.sqlite3-journal` beside it.

- **What is in it.** For every reply that was ever counted: the hash from `tokens.py`, the day, the model and the token counts. The sums per day, model and band. The marks. The days from imports, and a hash per imported file. No text, path or project name.
- **No reply is ever dropped or folded into a sum.** Logs can come back, from a backup or another disk, and only the hash tells that they were counted before. The price is space: about 40 bytes per reply, so about 40 MB for a million.
- **All or nothing.** `add` and `add_import` are one transaction each. After a crash, a kill or a full disk, the file is as it was before.
- **Several processes.** One writes at a time and the others wait, 20 seconds at most (`archive_busy`). Reading waits only for the short moment in which a writer saves. When two scans overlap, the older marks can win; the next scan then reads some lines again, which changes nothing.
- **A file that cannot be used** is never changed, replaced or deleted: damaged, from another program, or from a newer Burnglass. Scans then stop too, so nothing is lost: the marks stay where they are, and Claude Code keeps its logs for 30 days. An empty file is what a first scan that was cut off leaves, and counts as no file.
- **Versions.** `PRAGMA user_version` is the version of the tables. An older file is brought up to date at its first use, in the same transaction (`_STEPS`).
- **A deleted archive** starts again from the logs that are still there. This also works when it is deleted during a scan: marks from another archive are not saved.
- **Imports** stay apart from our own replies, and `daily` compares the two each time it is called, because our own logs can still grow. For one day and one model it takes all rows from the side with more tokens, over all bands and types together, and our own when they are equal. It never mixes: the two sides describe the same replies, so a band from one and a band from the other would count some twice. The bands on the screen are therefore those of the winning side, and when the winner changes from an import to our own logs, the cost can move in both directions while the total only grows. "One model" means all its ids (`undated_id`), because another program can write them differently. Two imports are compared in the same way.
- **Speed**, measured with a million replies over three years and 3,000 marks, on a computer with a fast disk: `daily` 0.04 seconds (0.08 with an import), `add` with 20 new replies under 0.01, the first `add` of the whole million 11 seconds and about 550 MB of memory.

## How T3 Code's history is read

The rules of `t3import.py`. The plan names the commit whose source this was read from.

- **Place.** `userdata/usage-scan-cache-v23.json` in `T3CODE_HOME`, or else in `~/.t3`; the number is the version. The desktop app and the server, stable and nightly, use the same folder. T3 Code's own development server uses `dev` in place of `userdata`; that one only with `--path`. Plasma may not have a `T3CODE_HOME` that is set in a shell's start file.
- **Two files.** From version 20 on, small updates go to a second file with `.changes` after the name. Both are read, whichever one was chosen. All replies of both count: what the second one replaces or drops was used all the same.
- **Several versions in the folder.** They are joined. The newest must be readable. Older ones that are not are skipped, as T3 Code does.
- **Shape.** One JSON object. `files` has an entry per log: the program in `p`, rows in `r`, and in `t` the rows of a last line without a line break. `models` and `version` come after it. A row is one reply: `[time in ms, index in models, session, input, cache read, cache write, output, thinking, key, cost, speed, ...]`, with the one-hour part of the cache writes at index 13. Thinking is part of output. In version 23 a row `[path, start, count]` says that a fork repeats rows of a log before it; those are skipped.
- **Versions 13 to 23.** Before 13 the one-hour writes are not marked, and before 12 T3 Code kept the first line of a reply, whose output is too low. Updating T3 Code brings an old file up to date. A newer version is refused until someone has read what changed.
- **Only Claude Code's logs**, `p` is `claude`. Claude models in other programs are left out, because our own reader does not count them either.
- **One reply.** Rows with the same key and model are one, with the highest counts and the earliest time. Cache writes are split into 5 minutes and 1 hour only after that, because a copy can lack the one-hour mark (see `Reply.key` below). An advisor's calls in one reply are joined per model. So days, prompt bands and counts come out as from our own logs.
- **All or nothing.** One broken row refuses the file. Impossible dates are the only thing that is left out.
- **Once per file.** `file_id` is a hash of the content. It also has the day when a date was left out, so that the file counts in full after the clock is set right.
- **Not joined with our own replies by `Reply.key`**, although the ids for it are in the file. T3 Code keeps old rows when it updates a file, so rows from before version 13 can lack the one-hour part. The highest value of each field would then count the same write as 5 minutes and as 1 hour. T3 Code also names another model than we do when one took over from another. Days are compared instead ("Imports" above).
- **Known gap.** The day is worked out in the time zone of the moment of the import. After a move to another time zone, a reply near midnight can be on one day in our own logs and on the next in the import, and count on both.
- **Private.** The file has paths, session ids and message ids. None of them leaves the module.
- **Speed**, measured with a made-up file of a million replies (132 MB): 13 seconds and about 530 MB of memory.

## How the sign-in window works

The rules of `signin.py`. The script `sign_in_window.py` is its other half, and runs inside the terminal.

- **Which terminal.** As KDE's own programs do it (KIO's `KTerminalLauncherJob`): the one chosen in the system settings (`TerminalService`, then `TerminalApplication`, asked with `kreadconfig6`), then Konsole. After that `xdg-terminal-exec` and other known ones. One that ends with an error before its window is there makes room for the next. One that is only slow does not, or there could be two windows.
- **No shell.** Programs start from a list of words. Only the path of a private folder goes through the terminal; the rest is in a file there, because some terminals change words, and a terminal that is open already has its own environment.
- **The same folder.** The login gets the `CLAUDE_CONFIG_DIR` that the readings have, or none. The lock lies in the widget's own data folder too, whatever `XDG_DATA_HOME` the terminal has.
- **Noticing the end.** A named pipe in the private folder. Nothing is asked again and again, and no file of Claude Code is looked at. The widget then runs `limits --force` once.
- **Readings wait, but not for ever.** The window holds the lock `sign-in` while the login runs (`store.signing_in`). For the first 15 minutes `limits.refresh` asks nothing and returns what is saved. This holds for every widget, and after a restart of Plasma's shell. After that the window counts as forgotten, and readings go on beside it. `--force` never waits: a login has just ended, or the user asked. The wait is only care: in the review's test a reading beside a login did no harm. A reading that runs already when the login starts is not stopped.
- **Saying so.** Each reply has `sign_in_open`. When nobody asked Claude Code, the screen says that a window is still open, and not what Claude Code "says".
- **The private folder** is gone as soon as the window has read it, so nothing stays when Plasma's shell ends in the middle.
- **Two widgets.** The one with the window reads the limits when the login ends. The other shows that reading with its next command, two minutes later at most.
- **Ctrl+C** reaches the login, and our side waits for its end. When the window is closed, the system tells only our side, which still waits. Claude Code 2.1.358 then ends by itself at once. A login that goes on all the same is waited for, an hour at most.
- **After a restart of the shell** in the middle of a login, the login goes on, but nobody waits for its end. The window then says that the limits come with the next reading.
- **Own scope.** The terminal starts through `scope.py`. Without that, a restart of Plasma's shell would end the terminal too, with all other tabs that the user opened in it.

## Python modules

All in `package/contents/code/burnglass/`. The types are in `contract.py`. The signatures in the stubs are the interface: keep them, or change this file in the same pull request.

| Module | Owner | Interface |
| - | - | - |
| `contract.py`, `days.py`, `store.py`, `document.py`, `cli.py`, `sample.py` | feature 1 | shared; keep changes small |
| `tokens.py` | feature 2 | `scan(claude_dir, marks) -> ScanResult` |
| `scope.py` | feature 3 | `start(command, description, **options) -> Popen`: a program that a restart of Plasma's shell does not end |
| `limits.py` | feature 3 | `load(now) -> LimitState`, `refresh(now, interval, opened, force) -> LimitState` |
| `models.py` | feature 5 | `plain_id(model) -> str`, `undated_id(model) -> str`, `on_bedrock(model) -> bool` |
| `cost.py` | feature 5 | `cost_of(model, tokens, day, band) -> Cost or None`, `price_table() -> dict` |
| `archive.py` | feature 6 | `load_marks()`, `add(replies, marks)`, `add_import(source, file_id, usage)`, `daily() -> list[DayUsage] or None` |
| `signin.py` | feature 9 | `open_window() -> dict`, the `sign_in` part; `window(folder)` for `sign_in_window.py` |
| `t3import.py` | feature 10 | `import_history(path) -> dict`, the `import` part, plus `problems` that `cli.py` moves to `command_problems` |

- **Failures.** Raise `BurnglassError(source, code, message)` when a part cannot do its work; the document then still shows the rest. `cli.py` guards each call, also against bugs, which it reports as `internal`. When `limits.refresh` fails in this way, the problem is a command problem, and the document shows what `limits.load` returns. One exception: `cost_of` is called for every row and must never raise. It must return `None` instead. For a small failure, such as one file that cannot be read, go on and return a `Problem`. `limits.refresh` should not raise for a failed reading: it saves the problem in the `LimitState` with the last good meters.
- **tokens.** `scan` returns every new or changed reply once. `Reply.key` is the same in every file that repeats the reply: a short hash of `message.id`, `requestId`, the model and what the model did. `marks` is plain JSON that only `tokens.py` understands, and `{}` means "read everything". See "How replies are counted".
- **archive.** `add` saves replies and marks together or not at all, so a crash can neither lose nor repeat a reply. A key that is already there keeps its day and gets the highest value of each token field (`Tokens.highest`). It must be safe to run while another command runs, because `scan` and `history` can overlap.
  It works out the band after it has merged a reply's repeats. When a later line raises the tokens of a reply over a limit, the whole reply moves to the higher band.
  `daily` gives one row per day, model and band. Model ids stay as the log wrote them: the price can depend on the platform, and `document.py` joins the ids of one model.
  `daily` returns `None` until a scan or an import was saved, and `[]` when one was saved and found nothing.
- **Imports.** `add_import` runs once per `file_id`. For each day and model it keeps the higher total of our own logs and the import, and never adds them. An import that has only daily totals uses band `0`, the lowest price. `file_id` must change when the file's content does, for example a hash of it; the archive keeps only a hash of `source` and `file_id`. Rows for the same day, model and band are added up.
- **Prompt bands.** Some prices are higher when the prompt of one reply is over 100,000 or 200,000 tokens. `contract.prompt_band(tokens)` gives the band of one reply: `0`, `100000` or `200000`, the largest of these that the prompt is over. The prompt is input, cache reads and cache writes together, and exactly 100,000 is still band `0`. A sum of replies has no band, so work it out per reply and keep the bands apart when you add up.
- **cost.** List price in standard mode. All tokens in one call must be from the same band. [prices.md](prices.md) says what that leaves out and how to update the table. `price_table` raises when the table cannot be read, so that the document says so.
- **limits.** `installed`, `signed_in` and `plan` go in; the account's email address never does. The server's `severity` words are `normal`, `warning` and `critical` today, and may change. `kind` values that are new must pass through.
- **Two widgets.** Each panel can have its own widget, and all of them run the same commands. `limits.py` must hold `store.locked("limits")` while it checks whether a reading is due, runs `claude` and writes `limits.json`. The second one then finds a fresh reading and does not run `claude` again. `load` needs no lock, because files are replaced in one step.
- **When to read.** The widget runs `limits` when `next_try_at` has passed, so every try must save a new one: after a good reading `read_at` plus the interval, after a failure the end of the back-off. A back-off lasts one hour at most, because the widget does not believe a longer wait than that or the interval. A `read_at` or `next_try_at` that a wrong clock put too far ahead must not stop a reading.
- **Back-off.** One interval, then two, four and so on, one hour at most. A missing or signed-out Claude Code is checked at every interval, because there is no login to ask a server with. `--opened` can bring the next reading forward to one minute after a good one, not less: Claude Code repeats its own answer for a minute. After `claude_missing` and `claude_old` it reads at once, because the user may come back from installing it.
- **A reading's time** is the moment before Claude Code was asked. The numbers can be up to one minute older, for the same reason.
- **Time limit.** `limits` takes at most 185 seconds when Claude Code hangs while it is asked. Otherwise up to three short checks follow: `--version` when the answer names no version, and `auth status` twice when an API key is set and there is no sign-in. Each normally takes less than a second and has its own limit of 60 seconds, plus 5 to end it. A check that reaches its limit is the last one, so the longest case is a little over 6 minutes (180 + 60 + 60 + 65 seconds). Waiting for another widget's reading comes on top.
- **Never damage the sign-in.** Only `limits.py` runs `claude`, except the terminal for `claude auth login`. No other part runs `claude auth status` or stops a `claude`: that can sign the user out while the login is being renewed. "Reading must never sign the user out" in `docs/plan.md` has the reasons.
- **After a failure** `signed_in` and `plan` stay as they were last known, unless the answer said something new. The plan name is asked again once a day and with `--force`.
- **After a sign-in.** `force` skips the interval and the back-off, and checks the sign-in state too. It does not skip the lock of the readings, but it does not wait for an open sign-in window.
- **Files.** Only under `store.data_dir()`, each written by one module: `limits.json` and the folder `empty` (where `claude` runs) by `limits.py`, `history.sqlite3` by `archive.py`. Use `store.write_json` for JSON.

## QML

| File in `package/contents/ui/` | Owner |
| - | - |
| `main.qml`, `shared/`, `popup/PopupView.qml` | feature 1; feature 7 may change the drop-down's frame |
| `panel/` | feature 4 |
| `popup/LimitsSection.qml`, `LimitRow.qml`, `TextButton.qml`, `TotalsSection.qml`, `ModelsSection.qml` | feature 7 |
| `popup/HistorySection.qml`, `HistoryGraph.qml`, `ChoiceRow.qml`, `History.js` | feature 8 |
| `popup/SetupView.qml`, `popup/SetupButton.qml` | feature 9 |
| `config/ConfigGeneral.qml`, `../config/main.xml` | feature 11 |

The drop-down's views get `required property Backend backend`. The panel view and the tooltip get their words from `panel/PanelSummary.qml`, which `main.qml` makes. Both read:

- `backend.reply`: the newest document, `null` until the first one
- `backend.history`: the `history` part. `null` until it has loaded, and also when it is not known; `backend.historyLoaded` tells the two apart
- `backend.problems`, `backend.running` (names of the running commands), `backend.importResult`
- `backend.now`: use this for every age. Sample data has its own fixed time.
- `backend.loadHistory()`, `backend.importT3(path)`
- `backend.signIn()`: runs `sign-in`, and `checkLimitsNow()` when the login ended. `backend.signInResult` is the `sign_in` part, `null` while it runs
- `backend.checkLimitsNow()`: `limits --force`, for right after a sign-in and for a "try again" button. When a reading is running, this one follows it.

**Text from outside.** Model names, scope names and labels come from Claude Code's files and server. Every `Text` or label that shows them must set `textFormat: Text.PlainText`, or QML may treat them as markup.

**Settings.** `config/main.xml` has the entries, and `config/ConfigGeneral.qml` needs a `cfg_X` and a `cfg_XDefault` for each. Plasma saves them on Apply; `main.qml` passes them on.

- The settings window is another QML context and cannot reach the widget's backend. It has a `Backend` of its own with `automatic: false`, which runs nothing by itself: no scans, and never `claude`.
- Only the import runs there, at once and without Apply. The widget gets no signal. It finds the new days in the archive with its next scan, at most two minutes later, and each time the drop-down opens.
- An import goes on when its window is closed (checked in Plasma 6.7.5), but then nobody sees its result. Starting it again is harmless.

`shared/Format.js` turns numbers and times into words. `shared/Mocha.qml` has the drop-down's colours, their meaning and the spacing; the panel must use `Kirigami.Theme` instead. [design.md](design.md) says how screens look, and which shared parts to use. The hidden setting `sampleState` turns on sample data.
