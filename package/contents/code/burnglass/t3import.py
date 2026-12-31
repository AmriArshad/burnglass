"""T3 Code import (feature 10): its usage cache to daily totals, read only.

Stub: it refuses and says so.
"""

from __future__ import annotations

from pathlib import Path

from .contract import BurnglassError


def import_history(path: Path | None) -> dict[str, int | str | None]:
    """Imports through archive.add_import(). None means: look in the usual place.

    Returns {"days_added": int, "first_day": day or None, "last_day": day or None}.
    """
    raise BurnglassError("import", "not_built", "The T3 Code import is not built yet.")
