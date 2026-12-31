"""Cost estimate (feature 5): API list prices.

Stub: it knows no prices, so every model shows "no price".
"""

from __future__ import annotations

from .contract import Cost, Tokens


def cost_of(model: str, tokens: Tokens, day: str) -> Cost | None:
    """The API list price on that day, or None when the model has no known price."""
    return None


def price_table() -> dict[str, str] | None:
    """{"date": "YYYY-MM-DD", "source": url} of the shipped prices, or None without a table."""
    return None
