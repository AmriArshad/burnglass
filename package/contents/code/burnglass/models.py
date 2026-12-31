"""The names of Claude models. Other platforms write the id of the same model differently."""

from __future__ import annotations

import re

_BEDROCK = re.compile(r"(?:[a-z-]+\.)?anthropic\.(claude-[a-z0-9-]+?)(?:-v\d+(?::\d+)?)?")
_GOOGLE = re.compile(r"(claude-[a-z0-9-]+)@(\d{8})")
_DATED = re.compile(r"(claude-[a-z0-9-]+)-\d{8}")
_LONG_CONTEXT = "[1m]"  # Claude Code's mark for the long context window


def plain_id(model: str) -> str:
    """The Claude API's id for the model. A name with an unknown shape stays as it is.

    us.anthropic.claude-x-20250805-v1:0 (Bedrock), claude-x@20250805 (Google Cloud) and
    claude-x-20250805[1m] all become claude-x-20250805.
    """
    model = model.removesuffix(_LONG_CONTEXT)
    if match := _BEDROCK.fullmatch(model):
        return match[1]
    if match := _GOOGLE.fullmatch(model):
        return f"{match[1]}-{match[2]}"
    return model


def on_bedrock(model: str) -> bool:
    return _BEDROCK.fullmatch(model.removesuffix(_LONG_CONTEXT)) is not None


def undated_id(model: str) -> str:
    """One id for all ids of a model: plain_id without the snapshot date.

    To join rows on the screen. Prices need plain_id, because a new snapshot can cost something
    else.
    """
    model = plain_id(model)
    match = _DATED.fullmatch(model)
    return match[1] if match else model
