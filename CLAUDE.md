# Burnglass

A KDE Plasma 6 panel widget that shows Claude limits and token history. Read `docs/plan.md` before you start. It holds the scope, the findings and the list of features.

## How to work

You are the lead. Work like a team in a company, and continue until every feature in the plan is done.

1. Give each feature to its own subagent, with its own git worktree, branch (`feat/<name>`) and pull request to `main`. Run features side by side when the plan says that they do not depend on each other.
2. The subagent commits and pushes regularly. It opens the pull request when it is sure that the work is done.
3. A different subagent reviews the pull request. It did not write the code. It runs the code and `scripts/check.sh`, and writes its findings on the pull request.
4. The author corrects the findings. The reviewer looks again.
5. Merge into `main` (squash) when the review is clean and the checks pass on the newest `main`. You do the merge: the owner agreed to this for this project.
6. Tick the feature in `docs/plan.md` and start the next one.

Do not push features directly to `main`. All agents use one GitHub account, so GitHub cannot record an approval. A review comment that starts with `Review: clean` is the approval.

<!-- memory-bank: code rules (its show.sh looks for this line) -->
One pull request holds one feature, with one commit for each subtask. Small changes join it. Each pull request has: What, Why, Tested, Not tested. Add screenshots when the screen changes (link them as `https://github.com/…/blob/<commit>/<file>?raw=true`).

## Rules

- **Login:** never read, copy, store or send a Claude login, token or credentials file. Get limits only through the unmodified `claude` command. Do not call Anthropic's web endpoints.
- **Privacy:** never store or print prompt text, reply text or project names. Nothing about usage leaves the computer. No telemetry.
- **Public later:** other people will read this repo and its full history. Commit nothing personal: no real usage numbers, computer names, home paths, email addresses or private screenshots. Use made-up sample data everywhere.
- **Commit identity:** before the first commit, set `user.name` to `AmriArshad` and `user.email` to `69454043+AmriArshad@users.noreply.github.com` in the repo's git config.
- **Commits and pull requests:** no `Co-Authored-By` lines and no session links.
- **Names:** do not use the Claude Code or Anthropic name or logo in the product name, the icon or the artwork. Plain text such as "shows your Claude limits" is correct.
- **Tests:** each test must fail when the code it covers is wrong. When a bug gets past the checks, correct it, find out why the checks missed it, and add the smallest check that catches it.
- **Packages:** Python standard library and Plasma's own QML modules only. Ask the owner before you add another package.
- **No GitHub Actions** without the owner's yes. Checks run through `scripts/check.sh`.
- **Pushes:** git runs `scripts/check.sh --quick` before every push and stops the push if it fails. Put unfinished work that only needs saving on a branch that starts with `wip/`: there only the scan for personal data runs. Never use `--no-verify`. The full `scripts/check.sh` is still necessary before a merge.
- **Honest screens:** always show how old a limit reading is. Never show a guess as a fact.
- **Other widgets:** learn from them, but do not copy their code or their look.
- Before you show a screen, correct the spacing, the alignment and anything unfinished. Look at it in a light and a dark theme, and on a small panel.

## Stop and ask the owner

- Before the repo becomes public, and before a release.
- Before you write or post anything on X or another site.
- When a finding in the plan proves wrong and changes what the widget can do.
