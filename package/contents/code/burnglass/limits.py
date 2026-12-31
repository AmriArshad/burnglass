"""Limit reader (feature 3): limits and sign-in state, through the `claude` command only.

Stub: it reads nothing and says so. docs/data.md has the rules.
"""

from __future__ import annotations

from .contract import LimitState, Problem

_NOT_BUILT = LimitState(
    problems=(Problem("limits", "not_built", "Reading limits is not built yet."),)
)


def load(now: int) -> LimitState:
    """The state that the last refresh saved. Quick: starts no program."""
    return _NOT_BUILT


def refresh(now: int, interval: int, opened: bool, force: bool) -> LimitState:
    """Asks Claude Code when a reading is due, saves the result and returns it. Slow.

    `interval` is the wanted number of seconds between readings. `opened` means that the user
    just opened the drop-down, so a reading may come sooner. Back-off wins over both. `force`
    means that the user just signed in or asked for a reading: it wins over back-off.
    """
    return _NOT_BUILT
