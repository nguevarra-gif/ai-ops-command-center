from __future__ import annotations

from services.guard import evaluate, estimate_tokens


def test_token_estimate_is_chars_over_four():
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("abcde") == 1.25


def test_threshold_flags_only_when_estimate_exceeds_1500():
    at_limit = evaluate("a" * (1500 * 4), threshold=1500, keywords=[])
    assert at_limit["estimated_tokens"] == 1500
    assert at_limit["over_threshold"] is False
    assert at_limit["block_copy"] is False
    over = evaluate("a" * (1500 * 4 + 4), threshold=1500, keywords=[])
    assert over["estimated_tokens"] == 1501
    assert over["over_threshold"] is True
    assert over["warnings"]
    assert over["block_copy"] is False


def test_work_keyword_blocks_copy_without_matching_longer_token():
    leaked = evaluate("see ~/ai-ops/work/secret.py", threshold=1500, keywords=["~/ai-ops/work"])
    assert leaked["block_copy"] is True
    assert leaked["leaks"]
    safe = evaluate("notes live in ai-ops/workspace", threshold=1500, keywords=["ai-ops/work"])
    assert safe["block_copy"] is False
    assert safe["leaks"] == []


def test_work_path_is_case_insensitive(home):
    work = home / "ai-ops" / "work"
    leaked = evaluate(f"path {work}/Secret.TXT".upper(), threshold=1500, keywords=[])
    assert leaked["block_copy"] is True


def test_config_keyword_is_honored(home):
    config = home / "ai-ops"
    config.mkdir(parents=True)
    (config / "config.json").write_text(
        '{"port": 8765, "token_warning_threshold": 20, "work_leak_keywords": ["PROJECT_X"]}\n',
        encoding="utf-8",
    )
    flagged = evaluate("x" * 84, threshold=None, keywords=None)
    assert flagged["threshold"] == 20
    assert flagged["over_threshold"] is True
    blocked = evaluate("ship PROJECT_X tomorrow", threshold=1500, keywords=None)
    assert blocked["block_copy"] is True
