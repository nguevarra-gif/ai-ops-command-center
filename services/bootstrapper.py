"""Write the Section 6 templates onto disk without clobbering user files.

Missing files are created byte-for-byte from services/bootstrap_templates.
An existing ~/.claude/settings.json keeps every key it already has. Only the
hooks command for gate_bash.py is added, and only when it is absent. Invalid
JSON is left untouched.
"""

from __future__ import annotations

import copy
import json
import os
import stat
from pathlib import Path
from typing import Any

from services.config import default_config_bytes
from services.paths import (
    alerts_path,
    briefs_dir,
    claude_dir,
    config_path,
    display_path,
    inbox_dir,
    prompts_dir,
    scripts_dir,
    user_home,
    work_dir,
    workers_dir,
)

TEMPLATE_DIR = Path(__file__).resolve().parent / "bootstrap_templates"

MANIFEST: list[dict[str, Any]] = [
    {
        "id": "claude_md",
        "label": "CLAUDE.md",
        "spec_path": "~/.claude/CLAUDE.md",
        "dest": ".claude/CLAUDE.md",
        "template": "claude_CLAUDE.md",
        "kind": "verbatim",
        "executable": False,
    },
    {
        "id": "settings",
        "label": "settings.json",
        "spec_path": "~/.claude/settings.json",
        "dest": ".claude/settings.json",
        "template": "claude_settings.json",
        "kind": "settings",
        "executable": False,
    },
    {
        "id": "gate_bash",
        "label": "gate_bash.py",
        "spec_path": "~/.claude/hooks/gate_bash.py",
        "dest": ".claude/hooks/gate_bash.py",
        "template": "claude_hooks_gate_bash.py",
        "kind": "verbatim",
        "executable": True,
    },
    {
        "id": "run_trimmed",
        "label": "run_trimmed.py",
        "spec_path": "~/.claude/hooks/run_trimmed.py",
        "dest": ".claude/hooks/run_trimmed.py",
        "template": "claude_hooks_run_trimmed.py",
        "kind": "verbatim",
        "executable": True,
    },
    {
        "id": "codebase_scout",
        "label": "codebase-scout.md",
        "spec_path": "~/.claude/agents/codebase-scout.md",
        "dest": ".claude/agents/codebase-scout.md",
        "template": "claude_agents_codebase-scout.md",
        "kind": "verbatim",
        "executable": False,
    },
    {
        "id": "pr_review",
        "label": "pr-review/SKILL.md",
        "spec_path": "~/.claude/skills/pr-review/SKILL.md",
        "dest": ".claude/skills/pr-review/SKILL.md",
        "template": "claude_skills_pr-review_SKILL.md",
        "kind": "verbatim",
        "executable": False,
    },
    {
        "id": "schema_api",
        "label": "schema-api/SKILL.md",
        "spec_path": "~/.claude/skills/schema-api/SKILL.md",
        "dest": ".claude/skills/schema-api/SKILL.md",
        "template": "claude_skills_schema-api_SKILL.md",
        "kind": "verbatim",
        "executable": False,
    },
    {
        "id": "doorbell",
        "label": "doorbell.js",
        "spec_path": "~/ai-ops/personal/workers/doorbell.js",
        "dest": "ai-ops/personal/workers/doorbell.js",
        "template": "ai-ops_workers_doorbell.js",
        "kind": "verbatim",
        "executable": False,
    },
    {
        "id": "gemini_prompt",
        "label": "gemini-intern-gem.md",
        "spec_path": "~/ai-ops/personal/prompts/gemini-intern-gem.md",
        "dest": "ai-ops/personal/prompts/gemini-intern-gem.md",
        "template": "ai-ops_prompts_gemini-intern-gem.md",
        "kind": "verbatim",
        "executable": False,
    },
    {
        "id": "grok_prompt",
        "label": "grok-pool-shield.md",
        "spec_path": "~/ai-ops/personal/prompts/grok-pool-shield.md",
        "dest": "ai-ops/personal/prompts/grok-pool-shield.md",
        "template": "ai-ops_prompts_grok-pool-shield.md",
        "kind": "verbatim",
        "executable": False,
    },
]


def managed_directories() -> list[Path]:
    home = user_home()
    return [
        work_dir(),
        inbox_dir(),
        briefs_dir(),
        prompts_dir(),
        scripts_dir(),
        workers_dir(),
        claude_dir(),
        home / ".claude" / "agents",
        home / ".claude" / "hooks",
        home / ".claude" / "skills" / "pr-review",
        home / ".claude" / "skills" / "schema-api",
    ]


def ensure_directories() -> None:
    """Create the directory tree, default config, and empty alerts log.

    Existing files are not modified. The ten Section 6 templates are not
    written here; Install / Repair does that.
    """
    for directory in managed_directories():
        directory.mkdir(parents=True, exist_ok=True)
    config = config_path()
    if not config.exists() and not config.is_symlink():
        _write_exclusive(config, default_config_bytes())
    alerts = alerts_path()
    if not alerts.exists() and not alerts.is_symlink():
        _write_exclusive(alerts, b"")


def read_template_bytes(template_name: str) -> bytes:
    if template_name != Path(template_name).name or template_name in {"", ".", ".."}:
        raise FileNotFoundError(template_name)
    path = TEMPLATE_DIR / template_name
    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(template_name)
    if path.resolve().parent != TEMPLATE_DIR.resolve():
        raise FileNotFoundError(template_name)
    return path.read_bytes()


def template_for_spec(spec_path: str) -> str:
    for item in MANIFEST:
        if item["spec_path"] == spec_path:
            return read_template_bytes(item["template"]).decode("utf-8")
    raise KeyError(spec_path)


def hook_command() -> str:
    payload = json.loads(read_template_bytes("claude_settings.json").decode("utf-8"))
    return payload["hooks"]["PreToolUse"][0]["hooks"][0]["command"]


def template_hooks() -> dict[str, Any]:
    payload = json.loads(read_template_bytes("claude_settings.json").decode("utf-8"))
    return copy.deepcopy(payload["hooks"])


def hook_present(data: dict[str, Any], command: str | None = None) -> bool:
    expected = command or hook_command()
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return False
    pre = hooks.get("PreToolUse")
    if not isinstance(pre, list):
        return False
    for entry in pre:
        if not isinstance(entry, dict) or entry.get("matcher") != "Bash":
            continue
        inner = entry.get("hooks")
        if not isinstance(inner, list):
            continue
        for hook in inner:
            if (
                isinstance(hook, dict)
                and hook.get("type") == "command"
                and hook.get("command") == expected
            ):
                return True
    return False


def merge_settings(existing: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Return a merged settings object and either 'unchanged' or 'merged'.

    Raises TypeError when the existing hooks shape cannot be updated without
    destroying user data. The caller must leave the file bytes alone in that case.
    """
    if not isinstance(existing, dict):
        raise TypeError("settings root is not an object")
    command = hook_command()
    result = copy.deepcopy(existing)
    incoming = template_hooks()
    hooks = result.get("hooks", None)
    if hooks is None:
        result["hooks"] = incoming
        return result, "merged"
    if not isinstance(hooks, dict):
        raise TypeError("hooks is not an object")
    pre = hooks.get("PreToolUse", None)
    if pre is None:
        hooks["PreToolUse"] = incoming["PreToolUse"]
        return result, "merged"
    if not isinstance(pre, list):
        raise TypeError("PreToolUse is not a list")
    for entry in pre:
        if not isinstance(entry, dict) or entry.get("matcher") != "Bash":
            continue
        inner = entry.get("hooks", None)
        if inner is None:
            entry["hooks"] = [{"type": "command", "command": command}]
            return result, "merged"
        if not isinstance(inner, list):
            raise TypeError("Bash hooks is not a list")
        for hook in inner:
            if (
                isinstance(hook, dict)
                and hook.get("type") == "command"
                and hook.get("command") == command
            ):
                return result, "unchanged"
        inner.append({"type": "command", "command": command})
        return result, "merged"
    pre.append(copy.deepcopy(incoming["PreToolUse"][0]))
    return result, "merged"


def _write_exclusive(path: Path, data: bytes) -> bool:
    """Create `path` with `data`. Return False if something is already there."""
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        fd = os.open(path, flags, 0o644)
    except FileExistsError:
        return False
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    except Exception:
        try:
            path.unlink()
        except OSError:
            pass
        raise
    return True


def _make_executable(path: Path) -> None:
    if os.name == "nt":
        return
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _result(item: dict[str, Any], action: str, detail: str) -> dict[str, str]:
    dest = user_home() / item["dest"]
    return {
        "id": item["id"],
        "label": item["label"],
        "path": display_path(dest),
        "action": action,
        "detail": detail,
    }


def _install_verbatim(item: dict[str, Any], template: bytes) -> dict[str, str]:
    dest = user_home() / item["dest"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        return _result(item, "skipped", "symlink left untouched")
    if not dest.exists():
        created = _write_exclusive(dest, template)
        if not created:
            return _install_verbatim(item, template)
        if item["executable"]:
            _make_executable(dest)
        return _result(item, "written", "created from the Section 6 template")
    try:
        current = dest.read_bytes()
    except OSError as exc:
        return _result(item, "error", f"could not read existing file ({exc.__class__.__name__})")
    if current == template:
        if item["executable"]:
            _make_executable(dest)
        return _result(item, "unchanged", "already matches the template")
    return _result(item, "skipped", "existing user file preserved")


def _install_settings(item: dict[str, Any], template: bytes) -> dict[str, str]:
    dest = user_home() / item["dest"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        return _result(item, "skipped", "symlink left untouched")
    if not dest.exists():
        created = _write_exclusive(dest, template)
        if not created:
            return _install_settings(item, template)
        return _result(item, "written", "created from the Section 6 template")
    try:
        raw = dest.read_bytes()
    except OSError as exc:
        return _result(item, "error", f"could not read existing file ({exc.__class__.__name__})")
    if raw == template:
        return _result(item, "unchanged", "already matches the template")
    try:
        parsed = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError):
        return _result(item, "error", "existing settings.json is not valid JSON and was left untouched")
    try:
        merged, action = merge_settings(parsed)
    except TypeError as exc:
        return _result(item, "error", f"{exc}; file left untouched")
    if action == "unchanged":
        return _result(item, "unchanged", "hooks already present; file bytes preserved")
    encoded = (json.dumps(merged, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    temp = dest.with_name(dest.name + ".ai-ops-tmp")
    if temp.exists() or temp.is_symlink():
        return _result(item, "error", "temporary settings file already exists; original left untouched")
    temp.write_bytes(encoded)
    os.replace(temp, dest)
    return _result(item, "merged", "hooks key merged; other settings preserved")


def install_missing() -> dict[str, Any]:
    """Create directories and write any missing Section 6 files.

    Existing non-settings files are never overwritten. settings.json is merged
    only when the gate_bash hook is missing.
    """
    ensure_directories()
    results = []
    for item in MANIFEST:
        template = read_template_bytes(item["template"])
        if item["kind"] == "settings":
            results.append(_install_settings(item, template))
        else:
            results.append(_install_verbatim(item, template))
    return {"results": results}


def _executable_ok(path: Path, required: bool) -> bool:
    if not required or os.name == "nt":
        return True
    try:
        return bool(path.stat().st_mode & stat.S_IXUSR)
    except OSError:
        return False


def file_status(item: dict[str, Any]) -> dict[str, Any]:
    dest = user_home() / item["dest"]
    base = {
        "id": item["id"],
        "label": item["label"],
        "path": "~/" + item["dest"].replace("\\", "/"),
        "kind": item["kind"],
    }
    if dest.is_symlink():
        return {**base, "badge": "amber", "state": "symlink"}
    if not dest.exists():
        return {**base, "badge": "amber", "state": "missing"}
    template = read_template_bytes(item["template"])
    try:
        raw = dest.read_bytes()
    except OSError:
        return {**base, "badge": "amber", "state": "unreadable"}
    if item["kind"] == "settings":
        if raw == template:
            return {**base, "badge": "green", "state": "verbatim"}
        try:
            parsed = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeError, json.JSONDecodeError):
            return {**base, "badge": "amber", "state": "invalid_json"}
        if not isinstance(parsed, dict):
            return {**base, "badge": "amber", "state": "invalid_json"}
        try:
            present = hook_present(parsed)
        except TypeError:
            present = False
        if present:
            return {**base, "badge": "green", "state": "merged"}
        return {**base, "badge": "amber", "state": "hook_missing"}
    if raw == template:
        if item["executable"] and not _executable_ok(dest, True):
            return {**base, "badge": "amber", "state": "needs_chmod"}
        return {**base, "badge": "green", "state": "verbatim"}
    return {**base, "badge": "amber", "state": "drift"}


def health_report() -> dict[str, Any]:
    from services.config import load_config

    work = work_dir()
    config = load_config()
    files = [file_status(item) for item in MANIFEST]
    return {
        "host": "127.0.0.1",
        "port": config["port"],
        "webhook_path": "/webhook/doorbell",
        "token_warning_threshold": config["token_warning_threshold"],
        "work": {
            "path": "~/ai-ops/work",
            "exists": work.is_dir(),
            "contents_read": False,
        },
        "files": files,
        "ready": all(item["badge"] == "green" for item in files),
    }


def doorbell_script() -> str:
    """Return the verbatim Cloudflare worker, ignoring any local edits."""
    return read_template_bytes("ai-ops_workers_doorbell.js").decode("utf-8")
