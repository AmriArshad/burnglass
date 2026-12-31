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
| `import-t3` | Imports T3 Code's history, then prints as `snapshot` plus `import`. | may be slow |

| Option | Meaning |
| - | - |
| `--interval SECONDS` | Wanted time between limit readings, default 300. Also decides when a reading is stale. |
| `--opened` | For `limits`: the user just opened the drop-down, so a reading may come sooner. |
| `--path FILE` | For `import-t3`: the file. Without it, look in the usual place. |
| `--sample STATE` | Made-up data. Reads and writes nothing. |
| `--now SECONDS` | Only with `--sample`. The default is a fixed moment, so that screenshots are repeatable. |

**Exit codes.** `0`: a full document, also when it lists problems. `1`: a bug in Burnglass; the document has only `contract`, `command`, `generated_at` and `problems`. `2`: a wrong command line, no document. Every command must end by itself: anything that can hang needs its own time limit.

## The document

Times are whole Unix seconds. Days are `YYYY-MM-DD`. `null` means "not known", and is never the same as zero.

```jsonc
{
  "contract": 1,
  "command": "snapshot",
  "sample": null,              // or the sample state; the screen must then say "Sample data"
  "generated_at": 1799928000,
  "today": "2027-01-14",
  "setup": "ready",            // see below
  "claude": { "installed": true, "signed_in": true, "plan": "max" },  // each may be null
  "limits": {
    "status": "ok",            // none, ok, failed, no_plan
    "read_at": 1799927880,     // when these meters were read, not when we last tried
    "stale_at": 1799928780,    // from this moment on the reading is stale
    "next_try_at": 1799928180,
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
  "usage_today": { /* Totals */ "models": [ /* ModelTotals */ ] },
  "problems": [ { "source": "limits", "code": "claude_timeout", "message": "..." } ]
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

**ModelTotals** is Totals plus `"model": "claude-opus-4-1-20250805"` and `"name": "Opus 4.1"`, the most tokens first. A model without a price has `usd: null`.

**`history`**, only from the `history` command:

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

**`import`**, only from `import-t3`: `{ "days_added": 12, "first_day": "...", "last_day": "..." }`, or `null` when it failed. `problems` says why.

### `setup`

| Value | Meaning |
| - | - |
| `claude_missing` | Claude Code is not installed. |
| `signed_out` | Claude Code is not signed in. |
| `first_run` | Nothing is known to be wrong, but there is no reading and no history yet. |
| `ready` | There is a reading or some history. |

The first that is true wins. History and an old reading can exist in every state except `first_run`, so show them when they are there.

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

**Age and old readings.** Work out ages on the screen from `read_at` and `backend.now`, because they grow while no command runs. A reading is stale two intervals and five minutes after it was read. When `resets_at` has passed, the window has started again: the old percent is about the past, so do not show it as the current one (`Format.hasReset`).

### Problems

`message` is one plain English sentence that is safe to show. It never holds a path, a project name, an email address or text from a log. Choose behaviour by `code`:

| Source | Codes |
| - | - |
| `limits` | `claude_missing`, `signed_out`, `claude_timeout`, `claude_failed`, `no_report` (no usable limits in the answer), `rate_limited` |
| `tokens` | `log_unreadable` |
| `archive` | `archive_unreadable`, `archive_newer` (written by a newer Burnglass) |
| `import` | `import_not_found`, `import_unreadable`, `import_unsupported` |
| `backend` | `internal`; from QML itself: `python_missing`, `contract` |
| any | `not_built`, until its feature is done |

Problems from `limits` are saved, so every later command repeats them until a reading works. The others come once, from the command that hit them; `Backend.qml` keeps them until that command runs again.

## Local days

`days.local_day()` is the only place that turns a time into a day.

- A reply belongs to the day on the computer's own clock at the reply's `timestamp`, in the time zone that the computer has when Burnglass first reads the reply. Days of 23 and 25 hours need nothing special.
- That day is then fixed. Travelling to another time zone does not move old replies.
- A reply on several log lines gets the day of the first line that was read.
- `today` changes at local midnight. The next command brings the new day; the widget runs one at least every two minutes.

## Python modules

All in `package/contents/code/burnglass/`. The types are in `contract.py`. The signatures in the stubs are the interface: keep them, or change this file in the same pull request.

| Module | Owner | Interface |
| - | - | - |
| `contract.py`, `days.py`, `store.py`, `document.py`, `cli.py`, `sample.py` | feature 1 | shared; keep changes small |
| `tokens.py` | feature 2 | `scan(claude_dir, marks) -> ScanResult` |
| `limits.py` | feature 3 | `load(now) -> LimitState`, `refresh(now, interval, opened) -> LimitState` |
| `cost.py` | feature 5 | `cost_of(model, tokens, day) -> Cost or None`, `price_table() -> dict or None` |
| `archive.py` | feature 6 | `load_marks()`, `add(replies, marks)`, `add_import(source, file_id, usage)`, `daily() -> list[DayUsage]` |
| `t3import.py` | feature 10 | `import_history(path) -> dict` |

- **Failures.** Raise `BurnglassError(source, code, message)` when a part cannot do its work; the document then still shows the rest. For a small failure, such as one file that cannot be read, go on and return a `Problem`. `limits.refresh` does not raise: it saves the problem in the `LimitState` with the last good meters.
- **tokens.** `scan` returns every new or changed reply once. `Reply.key` must be the same in every file that repeats the reply: a short hash of `message.id` and `requestId`. `marks` is plain JSON that only `tokens.py` understands, and `{}` means "read everything".
- **archive.** `add` saves replies and marks together or not at all, so a crash can neither lose nor repeat a reply. A key that is already there keeps its day and gets the highest value of each token field (`Tokens.highest`). It must be safe to run while another command runs, because `scan` and `history` can overlap.
- **Imports.** `add_import` runs once per `file_id`. For each day and model it keeps the higher total of our own logs and the import, and never adds them.
- **limits.** `installed`, `signed_in` and `plan` go in; the account's email address never does. The server's `severity` words are `normal`, `warning` and `critical` today, and may change. `kind` values that are new must pass through.
- **Files.** Only under `store.data_dir()`, each written by one module: `limits.json` by `limits.py`, the archive by `archive.py`. Use `store.write_json` for JSON.

## QML

| File in `package/contents/ui/` | Owner |
| - | - |
| `main.qml`, `shared/`, `popup/PopupView.qml` | feature 1; feature 7 may change the drop-down's frame |
| `panel/PanelView.qml` | feature 4 |
| `popup/LimitsSection.qml`, `TotalsSection.qml`, `ModelsSection.qml` | feature 7 |
| `popup/HistorySection.qml` | feature 8 |
| `popup/SetupView.qml` | feature 9 |
| `config/ConfigGeneral.qml`, `../config/main.xml` | feature 11 |

Each view gets `required property Backend backend` and reads:

- `backend.reply`: the newest document, `null` until the first one
- `backend.history`: the `history` part, `null` until it has loaded
- `backend.problems`, `backend.running` (names of the running commands), `backend.importResult`
- `backend.now`: use this for every age. Sample data has its own fixed time.
- `backend.readLimits()`, `backend.loadHistory()`, `backend.importT3(path)`

`shared/Format.js` turns numbers and times into words. `shared/Mocha.qml` has the drop-down's colours, their meaning and the spacing; the panel must use `Kirigami.Theme` instead. The hidden setting `sampleState` turns on sample data.
