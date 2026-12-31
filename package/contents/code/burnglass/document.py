"""Builds the JSON document from what the other modules know. No reading, no writing."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from .contract import CONTRACT_VERSION, Cost, DayUsage, LimitState, Meter, Problem, Tokens
from .days import add_days, day_range
from .models import plain_id

PriceOf = Callable[[str, Tokens, str, int], Cost | None]

NEAR_PERCENT = 80
PERIODS = {"30d": 30, "90d": 90, "365d": 365, "all": None}


def stale_after(interval: int) -> int:
    """Two missed readings and a little patience."""
    return 2 * interval + 300


def meter_level(meter: Meter) -> str:
    if meter.percent >= 100:
        return "reached"
    if meter.percent >= NEAR_PERCENT or meter.severity in ("warning", "critical"):
        return "near"
    return "normal"


def meter_label(meter: Meter) -> str:
    base = {"session": "5-hour limit", "weekly_all": "Weekly limit"}.get(meter.kind)
    if base is None:
        base = "Weekly limit" if meter.kind.startswith("weekly") else "Other limit"
    return f"{base}, {meter.scope}" if meter.scope else base


def model_name(model: str) -> str:
    """claude-opus-4-1-20250805 becomes Opus 4.1. Other names stay as they are."""
    parts = plain_id(model).split("-")
    if parts[0] != "claude" or len(parts) < 3 or not all(p.isalnum() for p in parts):
        return model
    if len(parts[-1]) == 8 and parts[-1].isdigit():
        parts.pop()
    words = [p.capitalize() for p in parts[1:] if not p.isdigit()]
    numbers = [p for p in parts[1:] if p.isdigit()]
    return " ".join(words + [".".join(numbers)] if numbers else words)


def totals(rows: Iterable[DayUsage], price_of: PriceOf) -> dict:
    """Tokens, replies and cost of some rows. The cost is partial when a price is missing."""
    tokens, replies, unpriced = Tokens(), 0, 0
    usd = savings = 0.0
    priced = False
    for row in rows:
        tokens += row.tokens
        replies += row.replies
        cost = price_of(row.model, row.tokens, row.day, row.band)
        if cost is None:
            unpriced += row.tokens.total
        else:
            priced = True
            usd += cost.usd
            savings += cost.cache_savings_usd
    known = priced or unpriced == 0
    return {
        "tokens": tokens.as_dict(),
        "replies": replies,
        "cost": {
            "usd": round(usd, 6) if known else None,
            "cache_savings_usd": round(savings, 6) if known else None,
            "partial": unpriced > 0,
            "unpriced_tokens": unpriced,
        },
    }


def by_model(rows: Iterable[DayUsage], price_of: PriceOf) -> list[dict]:
    """One entry per model, the most tokens first. Its ids on other platforms count as one."""
    groups: dict[str, list[DayUsage]] = {}
    for row in rows:
        groups.setdefault(plain_id(row.model), []).append(row)
    entries = [
        {"model": model, "name": model_name(model)} | totals(group, price_of)
        for model, group in groups.items()
    ]
    return sorted(entries, key=lambda e: (-e["tokens"]["total"], e["model"]))


def history(
    rows: list[DayUsage] | None, today: str, price_of: PriceOf, prices: dict | None
) -> dict | None:
    """None when nothing is known, which is not the same as an empty history."""
    if rows is None:
        return None
    first = min((row.day for row in rows), default=None)
    by_day: dict[str, list[DayUsage]] = {}
    for row in rows:
        by_day.setdefault(row.day, []).append(row)
    # A clock that was set back can leave rows after today. Keep them visible.
    last = max([today, *by_day])

    periods = {}
    for name, length in PERIODS.items():
        start = first if length is None else add_days(today, 1 - length)
        chosen = [row for row in rows if row.day >= start] if first else []
        periods[name] = {"from": start or today, "to": last} | totals(chosen, price_of)
        periods[name]["models"] = by_model(chosen, price_of)

    days = [
        {"day": day}
        | totals(by_day.get(day, []), price_of)
        | {"models": by_model(by_day.get(day, []), price_of)}
        for day in (day_range(first, last) if first else [])
    ]
    return {"first_day": first, "prices": prices, "periods": periods, "days": days}


def _setup(state: LimitState, has_tokens: bool, unreadable: bool) -> str:
    if state.installed is False:
        return "claude_missing"
    if state.signed_in is False:
        return "signed_out"
    if state.read_at is None and not has_tokens and not unreadable:
        return "first_run"
    return "ready"


def _stale_at(read: int | None, now: int, interval: int) -> int | None:
    if read is None:
        return None
    # A reading from the future means that the clock was set back. Its age is not known.
    return now if read > now else read + stale_after(interval)


def document(
    *,
    command: str,
    now: int,
    today: str,
    interval: int,
    state: LimitState,
    rows: list[DayUsage] | None,
    price_of: PriceOf,
    problems: Iterable[Problem] = (),
    command_problems: Iterable[Problem] = (),
    unreadable: bool = False,
    sample: str | None = None,
) -> dict:
    """The part of the document that every command prints.

    `rows` None means that the usage is not known. `unreadable` means that something saved
    could not be read, so this may look like a first run but is not one.
    """
    usage_today = None
    if rows is not None:
        today_rows = [row for row in rows if row.day == today]
        usage_today = totals(today_rows, price_of) | {"models": by_model(today_rows, price_of)}
    read = state.read_at
    return {
        "contract": CONTRACT_VERSION,
        "command": command,
        "sample": sample,
        "generated_at": now,
        "today": today,
        "setup": _setup(state, bool(rows), unreadable),
        "claude": {
            "installed": state.installed,
            "signed_in": state.signed_in,
            "plan": state.plan,
        },
        "limits": {
            "status": state.status,
            "read_at": read,
            "stale_at": _stale_at(read, now, interval),
            "next_try_at": state.next_try_at,
            "meters": [
                {
                    "kind": m.kind,
                    "group": m.group,
                    "scope": m.scope,
                    "label": meter_label(m),
                    "percent": m.percent,
                    "resets_at": m.resets_at,
                    "level": meter_level(m),
                    "active": m.active,
                }
                for m in state.meters
            ],
        },
        "usage_today": usage_today,
        "problems": [p.as_dict() for p in (*state.problems, *problems)],
        "command_problems": [p.as_dict() for p in command_problems],
    }
