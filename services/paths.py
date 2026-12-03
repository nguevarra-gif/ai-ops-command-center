"""Home-relative paths for ~/ai-ops and ~/.claude.

Tests relocate the root by setting HOME and USERPROFILE to a temporary
directory. Nothing here reads ~/ai-ops/work.
"""

from __future__ import annotations

import os
from pathlib import Path


def user_home() -> Path:
    """Return the active user home, honoring a temporary HOME in tests."""
    if os.name == "nt":
        value = os.environ.get("USERPROFILE") or os.environ.get("HOME")
    else:
        value = os.environ.get("HOME") or os.environ.get("USERPROFILE")
    if value:
        return Path(value)
    return Path.home()


def ai_ops_dir() -> Path:
    return user_home() / "ai-ops"


def work_dir() -> Path:
    return ai_ops_dir() / "work"


def personal_dir() -> Path:
    return ai_ops_dir() / "personal"


def inbox_dir() -> Path:
    return personal_dir() / "inbox"


def briefs_dir() -> Path:
    return personal_dir() / "briefs"


def prompts_dir() -> Path:
    return personal_dir() / "prompts"


def scripts_dir() -> Path:
    return personal_dir() / "scripts"


def workers_dir() -> Path:
    return personal_dir() / "workers"


def alerts_path() -> Path:
    return personal_dir() / "alerts.jsonl"


def config_path() -> Path:
    return ai_ops_dir() / "config.json"


def projects_path() -> Path:
    return ai_ops_dir() / "projects.json"


def claude_dir() -> Path:
    return user_home() / ".claude"


def display_path(path: Path) -> str:
    try:
        relative = path.resolve().relative_to(user_home().resolve())
    except (ValueError, OSError):
        try:
            relative = path.relative_to(user_home())
        except ValueError:
            return str(path)
    return "~/" + relative.as_posix()


def is_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
    except (ValueError, OSError):
        return False
    return True


def is_inside_work(path: Path) -> bool:
    """True when `path` is the air-gapped work directory or anything inside it."""
    return is_inside(path, work_dir())
