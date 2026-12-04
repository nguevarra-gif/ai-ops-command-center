"""Trim a prompt before it is sent. This does not call an AI."""

from __future__ import annotations

import re

from services.guard import estimate_tokens

FILLER = (
    "please",
    "could you",
    "can you",
    "would you",
    "i want you to",
    "i just want",
    "just",
    "thanks",
    "thank you",
    "kindly",
    "basically",
    "actually",
)


def _strip_filler(text: str) -> str:
    cleaned = text
    for phrase in FILLER:
        cleaned = re.sub(rf"\b{re.escape(phrase)}\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r" *\n *", "\n", cleaned)
    return cleaned.strip()


def dedupe_lines(items: list[str]) -> list[str]:
    seen: set[str] = set()
    kept: list[str] = []
    for item in items:
        key = " ".join(item.split()).casefold()
        if not key or key in seen:
            continue
        seen.add(key)
        kept.append(" ".join(item.split()))
    return kept


def minimize_fields(
    *,
    goal: str,
    why: str,
    avoid: str,
    done_list: list[str],
    batch: list[str] | None,
    source_brief: str,
) -> dict:
    """Return trimmed fields and how many estimated tokens the trim removed."""
    before = "\n".join([goal, why, avoid, *done_list, *(batch or []), source_brief])
    before_tokens = estimate_tokens(before)
    edits = dedupe_lines([item for item in (batch or []) if isinstance(item, str)])
    checks = dedupe_lines([item for item in done_list if isinstance(item, str)])
    result = {
        "goal": _strip_filler(goal),
        "why": _strip_filler(why),
        "avoid": _strip_filler(avoid),
        "done_list": [_strip_filler(item) for item in checks],
        "batch": [_strip_filler(item) for item in edits],
        "source_brief": _strip_filler(source_brief) if source_brief else "",
    }
    after = "\n".join(
        [result["goal"], result["why"], result["avoid"], *result["done_list"], *result["batch"], result["source_brief"]]
    )
    after_tokens = estimate_tokens(after)
    result["tokens_before"] = before_tokens
    result["tokens_after"] = after_tokens
    result["tokens_saved"] = max(0, before_tokens - after_tokens)
    return result
