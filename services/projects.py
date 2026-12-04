"""Saved repositories for the one-window prompt desk.

Paths and lanes are stored in ~/ai-ops/projects.json. Adding, selecting, or
opening a project never reads the files inside it, and never opens another
desktop window. A path inside ~/ai-ops/work, or a path that contains that
directory, is locked to the work lane.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import threading
from pathlib import Path

from services.paths import is_inside, is_inside_work, projects_path, work_dir

_LOCK = threading.Lock()


def _candidate(path: Path) -> Path:
    try:
        if path.exists():
            return path.resolve()
    except OSError:
        pass
    return path.absolute()


def infer_lane(path: Path) -> tuple[str, str]:
    """Guess work or personal from the path. Unsure paths default to work."""
    if location_is_work(path):
        return "work", "inside ~/ai-ops/work"
    from services.config import load_config

    text = str(path).replace("\\", "/").casefold()
    config = load_config()
    for marker in config.get("personal_path_markers") or []:
        if marker and str(marker).casefold() in text:
            return "personal", f"path matches {marker}"
    for marker in config.get("work_path_markers") or []:
        if marker and str(marker).casefold() in text:
            return "work", f"path matches {marker}"
    return "work", "defaulted to work because this path is not a known personal path"


def location_is_work(path: Path) -> bool:
    """True when `path` is inside the work air gap or contains it."""
    work = work_dir()
    candidate = _candidate(path)
    work_abs = work.absolute()
    if is_inside(candidate, work_abs) or is_inside(work_abs, candidate):
        return True
    parts = [part.casefold() for part in candidate.parts]
    for index in range(len(parts) - 1):
        if parts[index] == "ai-ops" and parts[index + 1] == "work":
            return True
    return False


def normalize_project_path(raw: str) -> Path:
    if not isinstance(raw, str) or "\x00" in raw or not raw.strip():
        raise ValueError("Project path is required.")
    expanded = Path(raw.strip()).expanduser()
    if not expanded.is_absolute():
        raise ValueError("Project path must be absolute, or start with ~.")
    try:
        if expanded.exists() and not expanded.is_dir():
            raise ValueError("Project path must be a directory.")
    except OSError as exc:
        raise ValueError("Project path could not be checked.") from exc
    return expanded


def load_projects() -> list[dict]:
    path = projects_path()
    if not path.exists():
        return []
    if path.is_symlink() or is_inside_work(path):
        raise ValueError("projects.json cannot be read from the work directory.")
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("projects.json is invalid and was left untouched.") from exc
    if not isinstance(loaded, dict) or not isinstance(loaded.get("projects"), list):
        raise ValueError("projects.json is invalid and was left untouched.")
    projects: list[dict] = []
    for item in loaded["projects"]:
        if not isinstance(item, dict):
            raise ValueError("projects.json is invalid and was left untouched.")
        projects.append(item)
    return projects


def _save(projects: list[dict]) -> None:
    path = projects_path()
    if is_inside_work(path) or path.is_symlink():
        raise ValueError("refusing to write projects inside the work directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"projects": projects}
    data = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    temp = path.with_name(path.name + ".ai-ops-tmp")
    if temp.exists() or temp.is_symlink():
        raise ValueError("temporary projects file already exists; original left untouched")
    temp.write_bytes(data)
    os.replace(temp, path)


def _public(record: dict) -> dict:
    path = Path(str(record.get("path", "")))
    try:
        exists = path.is_dir()
    except OSError:
        exists = False
    lane = "work" if record.get("lane") == "work" or location_is_work(path) else "personal"
    return {
        "id": str(record.get("id", "")),
        "name": str(record.get("name", "")),
        "path": str(record.get("path", "")),
        "lane": lane,
        "lane_reason": str(record.get("lane_reason") or infer_lane(path)[1]),
        "lane_locked": location_is_work(path),
        "open": bool(record.get("open")),
        "focused": bool(record.get("focused")),
        "exists": exists,
        "contents_read": False,
    }


def list_public() -> list[dict]:
    with _LOCK:
        projects = load_projects()
    return [_public(item) for item in projects]


def _same_folder(left: str, right: str) -> bool:
    """Compare two saved paths after resolving them, ignoring case only where the OS does."""
    first = str(_candidate(Path(left)))
    second = str(_candidate(Path(right)))
    if sys.platform in {"darwin", "win32"}:
        return first.casefold() == second.casefold()
    return first == second


def _require_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Project name is required.")
    cleaned = " ".join(name.split())
    if len(cleaned) > 80:
        raise ValueError("Project name must be 80 characters or fewer.")
    return cleaned


def add_project(name: str, path: str, lane: str | None = None) -> dict:
    cleaned_name = _require_name(name)
    folder = normalize_project_path(path)
    if lane not in {None, "", "auto", "work", "personal"}:
        raise ValueError("Lane must be auto, work, or personal.")
    inferred, inferred_reason = infer_lane(folder)
    locked = location_is_work(folder)
    if locked or lane in {None, "", "auto"}:
        chosen = inferred
        reason = inferred_reason
    else:
        chosen = lane
        reason = "you set this lane"
    record = {
        "id": secrets.token_hex(8),
        "name": cleaned_name,
        "path": str(folder),
        "lane": chosen,
        "lane_reason": reason,
        "open": True,
        "focused": True,
    }
    with _LOCK:
        projects = load_projects()
        for current in projects:
            if _same_folder(str(current.get("path", "")), record["path"]):
                raise ValueError(
                    f"That repository path is already added as \"{current.get('name', '')}\". "
                    "Select it from the list instead."
                )
        for current in projects:
            current["focused"] = False
        projects.append(record)
        _save(projects)
    return _public(record)


def _mutate(project_id: str, change) -> dict:
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("Unknown project.")
    with _LOCK:
        projects = load_projects()
        match = next((item for item in projects if item.get("id") == project_id), None)
        if match is None:
            raise FileNotFoundError(project_id)
        change(projects, match)
        _save(projects)
        return _public(match)


def open_project(project_id: str) -> dict:
    """Open a project in the current window and select it. Others stay open."""

    def change(projects: list[dict], match: dict) -> None:
        for item in projects:
            item["focused"] = False
        match["open"] = True
        match["focused"] = True

    return _mutate(project_id, change)


def close_project(project_id: str) -> dict:
    """Drop a project from the open set without deleting it or opening a window."""

    def change(projects: list[dict], match: dict) -> None:
        was_focused = bool(match.get("focused"))
        match["open"] = False
        match["focused"] = False
        if was_focused:
            for item in projects:
                if item is not match and item.get("open"):
                    item["focused"] = True
                    break

    return _mutate(project_id, change)


def remove_project(project_id: str) -> dict:
    removed: dict | None = None

    def change(projects: list[dict], match: dict) -> None:
        nonlocal removed
        was_focused = bool(match.get("focused"))
        projects.remove(match)
        removed = match
        if was_focused:
            for item in projects:
                if item.get("open"):
                    item["focused"] = True
                    break

    _mutate(project_id, change)
    if removed is None:
        raise FileNotFoundError(project_id)
    return _public(removed)
