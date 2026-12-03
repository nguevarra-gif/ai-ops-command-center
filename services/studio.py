"""Compile the 4-part prompt and the Gemini / Grok copy payloads.

Personal prompts list inbox file names and sizes. They do not include file
bytes, and they never include anything from ~/ai-ops/work.
"""

from __future__ import annotations

from services.files import list_inbox, read_preset


def _required(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required.")
    if len(value) > 100_000:
        raise ValueError(f"{label} is too long.")
    return value.strip()


def compile_prompt(
    *,
    goal: str,
    why: str,
    avoid: str,
    done_list: list[str],
    batch: list[str] | None = None,
    source_brief: str = "",
) -> str:
    """Merge the structured builder and the batch queue into one single-pass prompt."""
    goal_text = _required(goal, "Goal")
    why_text = _required(why, "Why / Context")
    avoid_text = _required(avoid, "Avoid")
    if not isinstance(done_list, list):
        raise ValueError("Done List must contain 3 to 5 checks.")
    checks: list[str] = []
    for item in done_list:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("Every Done List item must be non-empty text.")
        if len(item) > 2_000:
            raise ValueError("A Done List item is too long.")
        checks.append(item.strip())
    if not 3 <= len(checks) <= 5:
        raise ValueError("Done List must contain 3 to 5 checks.")
    edits: list[str] = []
    for item in batch or []:
        if not isinstance(item, str):
            raise ValueError("Batch edits must be text.")
        if not item.strip():
            continue
        if len(item) > 20_000:
            raise ValueError("A batch edit is too long.")
        edits.append(item.strip())
    if len(edits) > 50:
        raise ValueError("Batch queue is limited to 50 edits.")
    sections = [
        "# GOAL\n" + goal_text,
        "# WHY / CONTEXT\n" + why_text,
        "# AVOID\n" + avoid_text,
        "# DONE LIST\n" + "\n".join(f"{index}. [ ] {item}" for index, item in enumerate(checks, start=1)),
    ]
    if isinstance(source_brief, str) and source_brief.strip():
        if len(source_brief) > 200_000:
            raise ValueError("Source brief is too long.")
        sections.append("# SOURCE BRIEF\n" + source_brief.strip())
    if edits:
        numbered = "\n".join(f"{index}. {item}" for index, item in enumerate(edits, start=1))
        sections.append(
            "# BATCHED EDITS\n"
            "Apply every edit below in one single pass. Do not stop between items.\n\n"
            + numbered
        )
    sections.append(
        "# CLOSE\n"
        "Before concluding, grade every Done List item as [PASS] or [FAIL] "
        "and fix every [FAIL] in the same turn."
    )
    return "\n\n".join(sections) + "\n"


def gemini_intern_prompt(names: list[str] | None = None) -> str:
    """Preset plus inbox filenames. File contents are not read."""
    preset = read_preset("gemini-intern-gem.md").rstrip()
    available = list_inbox()
    if names is not None:
        if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            raise ValueError("File names must be a list of strings.")
        wanted = list(dict.fromkeys(names))
        by_name = {item["name"]: item for item in available}
        missing = [name for name in wanted if name not in by_name]
        if missing:
            raise ValueError("One or more inbox files are not available.")
        selected = [by_name[name] for name in wanted]
    else:
        selected = available
    lines = [
        preset,
        "",
        "## FILES TO COMPRESS",
        "Attach the personal inbox files listed below. Compress only those attachments.",
        "Do not ask for or include anything from a work workspace.",
        "",
    ]
    if not selected:
        lines.append("(No inbox files selected. Attach the raw personal files before running this prompt.)")
    else:
        for item in selected:
            lines.append(
                f"- {item['name']} ({item['size_bytes']} bytes, about {item['estimated_tokens']:.0f} tokens by size)"
            )
    lines.extend(
        [
            "",
            "Produce one Markdown brief under 400 words using the required sections.",
            "",
        ]
    )
    return "\n".join(lines)


def grok_delta_prompt(alert: dict) -> str:
    shield = read_preset("grok-pool-shield.md").rstrip()
    lines = [
        shield,
        "",
        "# PAGE CHANGE DELTA",
        "A monitored page changed. Using only the preview below, say what appears to have changed",
        "and the smallest useful next step. Do not browse other pages. Do not request work files.",
        "",
        f"- Event: {alert.get('event', '')}",
        f"- URL: {alert.get('url', '')}",
        f"- Selector: {alert.get('selector', '')}",
        f"- Detected at: {alert.get('detected_at', '')}",
        f"- Preview: {alert.get('preview', '')}",
        "",
        "If the analysis is non-trivial, score a 3-point Done List as [PASS] or [FAIL].",
        "",
    ]
    return "\n".join(lines)
