"""Merge Claude permission mode into ~/.claude/settings.json.

"edits" sets Claude Code's acceptEdits mode and allows read, edit, and search
tools. It does not auto-approve terminal commands. "bypass" is the explicit
approve-everything switch. "off" puts back the previous permission mode and
removes only the allow-rules this app added. Hooks and every other settings
key stay in place. Invalid JSON is never rewritten.
"""

from __future__ import annotations

import json
import os

from services.config import read_config_file, save_config_updates
from services.paths import is_inside_work, user_home

MANAGED_ALLOW = (
    "Read",
    "Edit",
    "Write",
    "Grep",
    "Glob",
    "NotebookEdit",
)

MODE_TO_CLAUDE = {
    "edits": "acceptEdits",
    "bypass": "bypassPermissions",
}


def settings_path():
    return user_home() / ".claude" / "settings.json"


def _write_json(path, payload: dict) -> None:
    if path.is_symlink() or is_inside_work(path):
        raise ValueError("refusing to rewrite this settings file")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    temp = path.with_name(path.name + ".ai-ops-permissions-tmp")
    if temp.exists() or temp.is_symlink():
        raise ValueError("temporary settings file already exists; original left untouched")
    temp.write_bytes(data)
    os.replace(temp, path)


def _permissions_object(data: dict) -> dict:
    permissions = data.get("permissions")
    if permissions is None:
        permissions = {}
        data["permissions"] = permissions
    if not isinstance(permissions, dict):
        raise ValueError("permissions is not an object; settings.json was left untouched.")
    return permissions


def _snapshot_from(data: dict, existed: bool) -> dict:
    permissions = data.get("permissions")
    allow: list = []
    nested_present = False
    nested_value = None
    if isinstance(permissions, dict):
        nested_present = "defaultMode" in permissions
        nested_value = permissions.get("defaultMode")
        current = permissions.get("allow")
        if isinstance(current, list):
            allow = list(current)
    return {
        "existed": existed,
        "top_present": "defaultMode" in data,
        "top_value": data.get("defaultMode"),
        "nested_present": nested_present,
        "nested_value": nested_value,
        "allow": allow,
    }


def _set_mode(data: dict, claude_mode: str) -> None:
    data["defaultMode"] = claude_mode
    permissions = _permissions_object(data)
    permissions["defaultMode"] = claude_mode


def _merge_allow(data: dict) -> None:
    permissions = _permissions_object(data)
    allow = permissions.get("allow")
    if allow is None:
        allow = []
    if not isinstance(allow, list):
        raise ValueError("permissions.allow is not a list; settings.json was left untouched.")
    present = {item for item in allow if isinstance(item, str)}
    for rule in MANAGED_ALLOW:
        if rule not in present:
            allow.append(rule)
            present.add(rule)
    permissions["allow"] = allow


def _restore(data: dict, snapshot: dict) -> None:
    if snapshot.get("top_present"):
        data["defaultMode"] = snapshot.get("top_value")
    else:
        data.pop("defaultMode", None)
    permissions = data.get("permissions")
    if not isinstance(permissions, dict):
        return
    if snapshot.get("nested_present"):
        permissions["defaultMode"] = snapshot.get("nested_value")
    else:
        permissions.pop("defaultMode", None)
    original = {item for item in snapshot.get("allow", []) if isinstance(item, str)}
    allow = permissions.get("allow")
    if isinstance(allow, list):
        kept = [
            item
            for item in allow
            if not isinstance(item, str) or item not in MANAGED_ALLOW or item in original
        ]
        if kept:
            permissions["allow"] = kept
        else:
            permissions.pop("allow", None)
    if not permissions:
        data.pop("permissions", None)


def sync_claude_permissions(mode: str) -> dict:
    """Apply `off`, `edits`, or `bypass`. Returns {ok, detail} and does not raise for bad JSON."""
    if mode not in MODE_TO_CLAUDE and mode != "off":
        return {"ok": False, "detail": "Auto-approve mode must be off, edits, or bypass."}
    path = settings_path()
    if path.is_symlink():
        return {"ok": False, "detail": "settings.json is a symlink and was left untouched."}
    if is_inside_work(path):
        return {"ok": False, "detail": "settings.json resolved inside the work directory and was left untouched."}
    existed = path.exists()
    data: dict
    if existed:
        try:
            parsed = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {"ok": False, "detail": "settings.json is not valid JSON and was left untouched."}
        if not isinstance(parsed, dict):
            return {"ok": False, "detail": "settings.json is not a JSON object and was left untouched."}
        data = parsed
    else:
        data = {}
    permissions = data.get("permissions")
    if permissions is not None and not isinstance(permissions, dict):
        return {"ok": False, "detail": "permissions is not an object; settings.json was left untouched."}
    if isinstance(permissions, dict) and "allow" in permissions and not isinstance(permissions.get("allow"), list):
        return {"ok": False, "detail": "permissions.allow is not a list; settings.json was left untouched."}

    try:
        config = read_config_file() or {}
    except ValueError as exc:
        return {"ok": False, "detail": str(exc)}
    snapshot = config.get("permission_restore")
    if mode != "off" and not isinstance(snapshot, dict):
        snapshot = _snapshot_from(data, existed)
        save_config_updates({"permission_restore": snapshot, "auto_approve": mode})
    elif mode == "off" and not isinstance(snapshot, dict):
        save_config_updates({"auto_approve": "off"})
        return {"ok": True, "detail": "Auto-approve is off. Claude settings were not changed.", "action": "unchanged"}

    if not isinstance(snapshot, dict):
        return {"ok": False, "detail": "Could not record the previous Claude settings."}

    if mode == "off":
        _restore(data, snapshot)
        if data == {} and not snapshot.get("existed") and path.exists() and not path.is_symlink():
            path.unlink()
        elif data or snapshot.get("existed"):
            _write_json(path, data)
        save_config_updates({"auto_approve": "off", "permission_restore": None})
        return {"ok": True, "detail": "Claude permission prompts restored.", "action": "restored"}

    _set_mode(data, MODE_TO_CLAUDE[mode])
    if mode == "edits":
        _merge_allow(data)
    _write_json(path, data)
    save_config_updates({"auto_approve": mode})
    label = "approve edits" if mode == "edits" else "approve everything"
    return {"ok": True, "detail": f"Claude permissions set to {label}.", "action": "applied"}


def apply_saved_mode() -> dict:
    """Re-apply the mode stored in config.json. Used when the desktop app starts."""
    from services.config import load_config

    mode = load_config()["auto_approve"]
    return sync_claude_permissions(mode)
