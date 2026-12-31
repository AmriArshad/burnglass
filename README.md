# Burnglass

A KDE Plasma 6 panel widget that shows how much of your Claude limits you have used, with your full token history one click away. The name is token **burn** plus an hour**glass** counting down to the next reset.

> **Status:** being built. There is nothing to install yet. The plan is in [docs/plan.md](docs/plan.md), and [docs/development.md](docs/development.md) shows how to build and test it.

## What it will do

- **In the panel:** your 5-hour limit, your weekly limit and today's tokens.
- **On click:** when each limit resets, tokens, an API cost estimate, a breakdown by model, and a graph for 1 month, 90 days, 1 year or all time.
- **History that lasts:** Claude Code deletes old session logs after 30 days by default. Burnglass keeps its own daily totals, so the graph keeps growing.

## How it treats your account and data

- You sign in through Claude Code itself. Burnglass never reads, copies or sends your login.
- Everything is worked out on your computer, and none of it leaves it.
- It stores numbers only, never your prompts or Claude's replies.

## Requirements (planned)

- KDE Plasma 6
- Python 3.11 or newer, standard library only
- Claude Code, signed in with a Claude plan

---

Burnglass is an independent project. It is not made, endorsed or supported by Anthropic.
