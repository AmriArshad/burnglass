"""Cost estimate: what the same tokens would cost on the API, at list price in standard mode.

The prices are in prices.json. docs/prices.md says what the estimate leaves out and how to
update the table.
"""

from __future__ import annotations

import json
from dataclasses import fields
from decimal import Decimal
from functools import cache
from pathlib import Path

from .contract import Cost, Tokens
from .models import on_bedrock, plain_id

TABLE = Path(__file__).with_name("prices.json")
TYPES = tuple(f.name for f in fields(Tokens))
MILLION = Decimal(1_000_000)


@cache
def _table() -> dict:
    # Decimal, because prices such as 0.1 have no exact float.
    return json.loads(TABLE.read_text(encoding="utf-8"), parse_float=Decimal)


@cache
def _prices_by_id() -> dict[str, list[dict]]:
    return {name: model["prices"] for model in _table()["models"] for name in model["ids"]}


def _price_for(model: str, day: str, band: int) -> dict | None:
    # Only whole ids that the table lists. A similar name can be a model with another price.
    prices = _prices_by_id().get(plain_id(model))
    if prices is None:
        return None
    # The oldest price has no "from", so it also covers earlier days.
    price = [price for price in prices if price.get("from", "") <= day][-1]
    over = price.get("over")  # the price of a longer prompt
    if over and band >= over["prompt"] and (over.get("bedrock", True) or not on_bedrock(model)):
        return over
    return price


def cost_of(model: str, tokens: Tokens, day: str, band: int) -> Cost | None:
    """The API list price on that day, or None when the model has no known price.

    All the tokens must be from replies in the same band, see contract.prompt_band.
    """
    try:
        price = _price_for(model, day, band)
        if price is None:
            return None
        usd = sum(getattr(tokens, name) * price[name] for name in TYPES)
        uncached = (tokens.total - tokens.output) * price["input"] + tokens.output * price["output"]
        return Cost(usd=float(usd / MILLION), cache_savings_usd=float((uncached - usd) / MILLION))
    except Exception:  # called for every row; price_table reports a table that cannot be read
        return None


def price_table() -> dict[str, str]:
    """{"date": "YYYY-MM-DD", "source": url} of the shipped prices. Raises when they are broken."""
    _prices_by_id()
    return {name: _table()[name] for name in ("date", "source")}
