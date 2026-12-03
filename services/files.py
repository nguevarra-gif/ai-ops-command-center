"""Inbox, brief, and preset access.

File bytes under ~/ai-ops/work are never opened. Inbox entries are described
by name and size only. Brief previews read ~/ai-ops/personal/briefs.
"""

from __future__ import annotations

import re
from datetime import datetime

from pathlib import Path

from services.bootstrapper import template_for_spec
from services.guard import evaluate
from services.paths import briefs_dir, inbox_dir, is_inside, is_inside_work, prompts_dir

PRESET_SPEC = {
    "gemini-intern-gem.md": "~/ai-ops/personal/prompts/gemini-intern-gem.md",
    "grok-pool-shield.md": "~/ai-ops/personal/prompts/grok-pool-shield.md",
}


def _iter_safe_files(root: Path, suffix: str | None = None) -> list[Path]:
    if not root.is_dir() or root.is_symlink() or is_inside_work(root):
        return []
    found: list[Path] = []
    try:
        entries = list(root.iterdir())
    except OSError:
        return []
    root_resolved = root.resolve()
    for entry in entries:
        if entry.name.startswith(".") or entry.name != Path(entry.name).name:
            continue
        if suffix is not None and not entry.name.endswith(suffix):
            continue
        if entry.is_symlink() or not entry.is_file():
            continue
        try:
            resolved = entry.resolve()
        except OSError:
            continue
        if not is_inside(resolved, root_resolved) or is_inside_work(resolved):
            continue
        found.append(entry)
    found.sort(key=lambda path: path.name.casefold())
    return found


def list_inbox() -> list[dict]:
    items = []
    for path in _iter_safe_files(inbox_dir()):
        try:
            size = path.stat().st_size
        except OSError:
            continue
        items.append(
            {
                "name": path.name,
                "size_bytes": size,
                "estimated_tokens": size / 4,
            }
        )
    return items


def list_briefs() -> list[dict]:
    items = []
    for path in _iter_safe_files(briefs_dir(), suffix=".md"):
        try:
            size = path.stat().st_size
        except OSError:
            continue
        items.append({"name": path.name, "size_bytes": size})
    return items


def _named_file(root: Path, name: str, suffix: str | None = None) -> Path:
    if not isinstance(name, str) or name != Path(name).name or name in {"", ".", ".."} or name.startswith("."):
        raise ValueError("invalid file name")
    if suffix is not None and not name.endswith(suffix):
        raise ValueError("invalid file name")
    if not root.is_dir() or is_inside_work(root):
        raise FileNotFoundError(name)
    candidate = root / name
    if candidate.is_symlink():
        raise ValueError("refusing to follow symlink")
    if not candidate.is_file():
        raise FileNotFoundError(name)
    resolved = candidate.resolve()
    if not is_inside(resolved, root.resolve()) or is_inside_work(resolved):
        raise ValueError("refusing to read work files")
    return candidate


def read_brief(name: str) -> str:
    path = _named_file(briefs_dir(), name, suffix=".md")
    data = path.read_bytes()
    if len(data) > 200_000:
        data = data[:200_000]
        suffix_note = b"\n\n[preview truncated]\n"
        return data.decode("utf-8", errors="replace") + suffix_note.decode("utf-8")
    return data.decode("utf-8", errors="replace")


def clean_processed_inbox() -> list[str]:
    """Delete inbox files that already have a same-stem Markdown brief."""
    briefs = {path.stem.casefold() for path in _iter_safe_files(briefs_dir(), suffix=".md")}
    removed: list[str] = []
    for path in _iter_safe_files(inbox_dir()):
        if path.stem.casefold() not in briefs:
            continue
        if path.is_symlink() or is_inside_work(path):
            continue
        path.unlink()
        removed.append(path.name)
    return removed


def save_pasted_brief(text: str) -> dict:
    """Save Gemini (or any) clipboard text into personal/briefs. Work text is refused."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Clipboard is empty.")
    if len(text) > 200_000:
        raise ValueError("Brief is too long.")
    if evaluate(text)["block_copy"]:
        raise ValueError("This clipboard text contains a work path and was not saved into personal briefs.")
    root = briefs_dir()
    if not root.is_dir():
        root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink() or is_inside_work(root):
        raise ValueError("refusing to write briefs inside the work directory")
    title = ""
    for line in text.splitlines():
        cleaned = line.strip().lstrip("#").strip()
        if cleaned:
            title = cleaned
            break
    slug = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-").casefold()[:40] or "brief"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"{slug}-{stamp}.md"
    path = root / name
    if path.exists() or path.is_symlink():
        name = f"{slug}-{stamp}-2.md"
        path = root / name
    if path.is_symlink() or not is_inside(path, root) or is_inside_work(path):
        raise ValueError("refusing to write this brief")
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    return {"name": name, "bytes": path.stat().st_size}


def read_preset(filename: str) -> str:
    spec_path = PRESET_SPEC.get(filename)
    if spec_path is None:
        raise ValueError("unknown preset")
    root = prompts_dir()
    candidate = root / filename
    if (
        root.is_dir()
        and not root.is_symlink()
        and candidate.is_file()
        and not candidate.is_symlink()
        and not is_inside_work(candidate)
        and is_inside(candidate.resolve(), root.resolve())
    ):
        return candidate.read_text(encoding="utf-8")
    return template_for_spec(spec_path)
