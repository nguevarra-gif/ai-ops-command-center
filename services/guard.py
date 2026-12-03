"""Token estimate and work-leak guard for personal prompts.

Estimated tokens are `character count / 4`. A compiled prompt that exceeds the
configured threshold (default 1,500) is flagged before clipboard copy. If the
text contains a work keyword or the absolute ~/ai-ops/work path, copy is blocked.

This module never reads files inside ~/ai-ops/work.
"""

from __future__ import annotations

from services.config import load_config
from services.paths import work_dir

# Path markers for the air gap. Config can add keywords; these stay active so
# deleting them from config.json cannot let a work path into a personal prompt.
CORE_WORK_MARKERS = (
    "ai-ops/work",
    "ai-ops\\work",
    "~/ai-ops/work",
)


def estimate_tokens(text: str) -> float:
    """Return the spec estimate: character count divided by 4."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    return len(text) / 4


def keyword_in_text(text: str, keyword: str) -> bool:
    """Case-insensitive substring match that does not fire on a longer token.

    `ai-ops/work` matches `ai-ops/work/secret.py` and does not match
    `ai-ops/workspace`.
    """
    if not keyword:
        return False
    haystack = text.casefold()
    needle = keyword.casefold()
    start = 0
    while True:
        index = haystack.find(needle, start)
        if index < 0:
            return False
        end = index + len(needle)
        if end >= len(haystack) or not haystack[end].isalnum():
            return True
        start = index + 1


def active_keywords(configured: list[str] | None = None) -> list[str]:
    """Config keywords, the core work markers, and the resolved work path."""
    if configured is None:
        configured = list(load_config()["work_leak_keywords"])
    ordered: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        if not value:
            return
        folded = value.casefold()
        if folded in seen:
            return
        seen.add(folded)
        ordered.append(value)

    for item in configured:
        if isinstance(item, str):
            add(item)
    for marker in CORE_WORK_MARKERS:
        add(marker)
    work = work_dir()
    add(str(work))
    add(work.as_posix())
    add(str(work).replace("/", "\\"))
    return ordered


def evaluate(
    text: str,
    *,
    threshold: float | None = None,
    keywords: list[str] | None = None,
) -> dict:
    """Flag oversized prompts and block text that contains work data.

    `block_copy` is true only for keyword leakage. `over_threshold` is the
    token warning and does not by itself block the copy.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if threshold is None or keywords is None:
        config = load_config()
        if threshold is None:
            threshold = config["token_warning_threshold"]
        if keywords is None:
            keywords = list(config["work_leak_keywords"])
    threshold_value = float(threshold)
    if threshold_value <= 0:
        raise ValueError("token threshold must be positive")
    leaks = [keyword for keyword in active_keywords(keywords) if keyword_in_text(text, keyword)]
    estimated = estimate_tokens(text)
    over = estimated > threshold_value
    warnings: list[str] = []
    if leaks:
        warnings.append("Work data detected in this personal prompt. Copy is blocked.")
    if over:
        warnings.append(
            f"Estimated tokens {estimated:.2f} exceed the {threshold_value:.0f} token warning threshold."
        )
    return {
        "estimated_tokens": estimated,
        "threshold": threshold_value,
        "over_threshold": over,
        "leaks": leaks,
        "block_copy": bool(leaks),
        "warnings": warnings,
    }
