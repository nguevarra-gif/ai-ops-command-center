"""Read and update ~/ai-ops/config.json.

A missing file is created with defaults. An existing file is not replaced
wholesale: preference updates change only the keys they own and keep every
other key the user added.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlsplit

from services.paths import config_path

DEFAULT_PORT = 8765
DEFAULT_TOKEN_WARNING_THRESHOLD = 1500
DEFAULT_WORK_LEAK_KEYWORDS = [
    "ai-ops/work",
    "ai-ops\\work",
    "~/ai-ops/work",
]
DEFAULT_WORK_PATH_MARKERS = [
    "mobileapps_traxion",
    "ai-ops/work",
    "ai-ops\\work",
]

DEFAULT_LAUNCH_ON_ROUTE = True
DEFAULT_LAUNCH_SCOPE = "focused"
DEFAULT_AUTO_APPROVE = "edits"
DEFAULT_CODE_TOOL = "claude"
DEFAULT_AUTOMATE = False
DEFAULT_GROK_APP_NAME = "Grok Build"
DEFAULT_GROK_KEYSTROKE_PASTE = False
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
AUTO_APPROVE_MODES = ("off", "edits", "bypass")
LAUNCH_SCOPES = ("focused", "all")
CODE_TOOLS = ("claude", "antigravity")

DEFAULT_CONFIG: dict[str, Any] = {
    "port": DEFAULT_PORT,
    "token_warning_threshold": DEFAULT_TOKEN_WARNING_THRESHOLD,
    "work_leak_keywords": list(DEFAULT_WORK_LEAK_KEYWORDS),
    "work_path_markers": list(DEFAULT_WORK_PATH_MARKERS),
    "personal_path_markers": [],
    "launch_on_route": DEFAULT_LAUNCH_ON_ROUTE,
    "launch_scope": DEFAULT_LAUNCH_SCOPE,
    "auto_approve": DEFAULT_AUTO_APPROVE,
    "code_tool": DEFAULT_CODE_TOOL,
    "gemini_url": "",
    "antigravity_path": "",
    "automate": DEFAULT_AUTOMATE,
    "gemini_model": DEFAULT_GEMINI_MODEL,
    "grok_app_name": DEFAULT_GROK_APP_NAME,
    "grok_keystroke_paste": DEFAULT_GROK_KEYSTROKE_PASTE,
}


def default_config_bytes() -> bytes:
    return (json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _normalized(loaded: dict[str, Any] | None) -> dict[str, Any]:
    data = {
        "port": DEFAULT_PORT,
        "token_warning_threshold": DEFAULT_TOKEN_WARNING_THRESHOLD,
        "work_leak_keywords": list(DEFAULT_WORK_LEAK_KEYWORDS),
        "work_path_markers": list(DEFAULT_WORK_PATH_MARKERS),
        "personal_path_markers": [],
        "launch_on_route": DEFAULT_LAUNCH_ON_ROUTE,
        "launch_scope": DEFAULT_LAUNCH_SCOPE,
        "auto_approve": DEFAULT_AUTO_APPROVE,
        "code_tool": DEFAULT_CODE_TOOL,
        "gemini_url": "",
        "antigravity_path": "",
        "automate": DEFAULT_AUTOMATE,
        "gemini_model": DEFAULT_GEMINI_MODEL,
        "grok_app_name": DEFAULT_GROK_APP_NAME,
        "grok_keystroke_paste": DEFAULT_GROK_KEYSTROKE_PASTE,
    }
    if not isinstance(loaded, dict):
        return data
    port = loaded.get("port", data["port"])
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        port = data["port"]
    threshold = loaded.get("token_warning_threshold", data["token_warning_threshold"])
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or threshold <= 0:
        threshold = data["token_warning_threshold"]
    keywords = loaded.get("work_leak_keywords", data["work_leak_keywords"])
    if not isinstance(keywords, list) or not all(isinstance(item, str) for item in keywords):
        keywords = list(data["work_leak_keywords"])
    work_markers = _string_list(loaded.get("work_path_markers"), data["work_path_markers"])
    personal_markers = _string_list(loaded.get("personal_path_markers"), data["personal_path_markers"])
    launch = loaded.get("launch_on_route", data["launch_on_route"])
    if not isinstance(launch, bool):
        launch = data["launch_on_route"]
    scope = loaded.get("launch_scope", data["launch_scope"])
    if scope not in LAUNCH_SCOPES:
        scope = data["launch_scope"]
    approve = loaded.get("auto_approve", data["auto_approve"])
    if approve not in AUTO_APPROVE_MODES:
        approve = data["auto_approve"]
    code_tool = loaded.get("code_tool", data["code_tool"])
    if code_tool not in CODE_TOOLS:
        code_tool = data["code_tool"]
    gemini_url = loaded.get("gemini_url", "")
    if not isinstance(gemini_url, str) or _gemini_url_error(gemini_url):
        gemini_url = ""
    antigravity_path = loaded.get("antigravity_path", "")
    if not isinstance(antigravity_path, str) or "\x00" in antigravity_path or len(antigravity_path) > 500:
        antigravity_path = ""
    automate = loaded.get("automate", data["automate"])
    if not isinstance(automate, bool):
        automate = data["automate"]
    model = loaded.get("gemini_model", data["gemini_model"])
    if not isinstance(model, str) or not _model_ok(model):
        model = data["gemini_model"]
    app_name = loaded.get("grok_app_name", data["grok_app_name"])
    if not isinstance(app_name, str) or not app_name.strip() or len(app_name) > 80 or "\x00" in app_name:
        app_name = data["grok_app_name"]
    keystroke = loaded.get("grok_keystroke_paste", data["grok_keystroke_paste"])
    if not isinstance(keystroke, bool):
        keystroke = data["grok_keystroke_paste"]
    data.update(
        {
            "port": port,
            "token_warning_threshold": float(threshold) if not isinstance(threshold, int) else threshold,
            "work_leak_keywords": list(keywords),
            "work_path_markers": work_markers,
            "personal_path_markers": personal_markers,
            "launch_on_route": launch,
            "launch_scope": scope,
            "auto_approve": approve,
            "code_tool": code_tool,
            "gemini_url": gemini_url.strip(),
            "antigravity_path": antigravity_path.strip(),
            "automate": automate,
            "gemini_model": model.strip(),
            "grok_app_name": app_name.strip(),
            "grok_keystroke_paste": keystroke,
        }
    )
    return data


def _string_list(value: Any, fallback: list[str]) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        return list(fallback)
    return [item.strip() for item in value]


def _model_ok(value: str) -> bool:
    text = value.strip()
    return bool(text) and all(character.isalnum() or character in ".-_" for character in text)


def _gemini_url_error(value: str) -> str:
    """Return an error message, or an empty string when the URL is usable."""
    text = value.strip()
    if not text:
        return ""
    parsed = urlsplit(text)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or host != "gemini.google.com":
        return "Gemini URL must be an https://gemini.google.com link, such as a saved Gem."
    return ""


def validate_gemini_url(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Gemini URL must be an https://gemini.google.com link, such as a saved Gem.")
    error = _gemini_url_error(value)
    if error:
        raise ValueError(error)
    return value.strip()


def read_config_file() -> dict[str, Any] | None:
    """Return the raw JSON object, or None when the file is missing.

    Raises ValueError when the file exists but is not a JSON object. Callers
    that would rewrite the file must stop so a broken config is left untouched.
    """
    path = config_path()
    if path.is_symlink():
        raise ValueError("config.json is a symlink and was left untouched.")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError("config.json is not a file and was left untouched.")
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("config.json is invalid and was left untouched.") from exc
    if not isinstance(loaded, dict):
        raise ValueError("config.json is invalid and was left untouched.")
    return loaded


def load_config() -> dict[str, Any]:
    path = config_path()
    if path.is_symlink() or not path.is_file():
        return _normalized(None)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return _normalized(None)
    return _normalized(loaded if isinstance(loaded, dict) else None)


def save_config_updates(updates: dict[str, Any]) -> dict[str, Any]:
    """Merge `updates` into config.json without dropping unknown keys."""
    current = read_config_file()
    payload = dict(DEFAULT_CONFIG if current is None else current)
    payload.update(updates)
    if payload.get("permission_restore") is None:
        payload.pop("permission_restore", None)
    normalized = _normalized(payload)
    for key in (
        "port",
        "token_warning_threshold",
        "work_leak_keywords",
        "work_path_markers",
        "personal_path_markers",
        "launch_on_route",
        "launch_scope",
        "auto_approve",
        "code_tool",
        "gemini_url",
        "antigravity_path",
        "automate",
        "gemini_model",
        "grok_app_name",
        "grok_keystroke_paste",
    ):
        payload[key] = normalized[key]
    path = config_path()
    if path.is_symlink():
        raise ValueError("config.json is a symlink and was left untouched.")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    temp = path.with_name(path.name + ".ai-ops-tmp")
    if temp.exists() or temp.is_symlink():
        raise ValueError("temporary config file already exists; original left untouched")
    temp.write_bytes(data)
    os_replace(temp, path)
    return load_config()


def os_replace(source, destination) -> None:
    import os

    os.replace(source, destination)
