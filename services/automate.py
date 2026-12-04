"""Run a routed task in this window.

Gemini uses the Generative Language API and the local GEMINI_API_KEY.
Grok uses the `grok` command when it is installed, otherwise the xAI API.
Claude uses `claude --print`. Antigravity uses `agy` when that command exists.
Work files are never read. Gemini and Grok are not called when the prompt
contains a work path.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from services.files import save_pasted_brief
from services.launcher import _folders
from services.paths import is_inside_work, user_home

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROK_ENDPOINT = "https://api.x.ai/v1/responses"
CLI_TIMEOUT_SECONDS = 180
API_TIMEOUT_SECONDS = 120


def secret(name: str) -> str:
    """Read a secret from the environment or a local .env. Never log the value."""
    current = os.environ.get(name, "").strip()
    if current:
        return current
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return ""
    for path in (Path.cwd() / ".env", user_home() / "ai-ops" / ".env"):
        value = _env_value(path, name)
        if value:
            return value
    return ""


def _env_value(path: Path, name: str) -> str:
    if path.is_symlink() or not path.is_file() or is_inside_work(path):
        return ""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return ""
    prefix = name + "="
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or not stripped.startswith(prefix):
            continue
        value = stripped[len(prefix):].strip().strip('"').strip("'")
        if "\x00" not in value:
            return value
    return ""


def _redact(text: str, secrets: list[str]) -> str:
    cleaned = text
    for value in secrets:
        if value:
            cleaned = cleaned.replace(value, "[redacted]")
    return cleaned


def _post_json(url: str, payload: dict, headers: dict[str, str], timeout: int) -> dict:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _working_directory(destination: str, projects: list[dict]) -> str | None:
    folders = _folders(projects, "focused")
    if not folders:
        return None
    folder = Path(folders[0])
    if destination in {"gemini", "grok"} and is_inside_work(folder):
        return None
    return str(folder)


def _run_process(command: list[str], prompt: str, cwd: str | None) -> dict:
    kwargs: dict = {
        "input": prompt,
        "text": True,
        "capture_output": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": CLI_TIMEOUT_SECONDS,
    }
    if cwd:
        kwargs["cwd"] = cwd
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        completed = subprocess.run(command, **kwargs)
    except subprocess.TimeoutExpired:
        return {"ran": False, "output": "", "detail": "The local command timed out before it finished."}
    except OSError as exc:
        return {"ran": False, "output": "", "detail": f"The local command could not start ({exc.__class__.__name__})."}
    output = (completed.stdout or "").strip()
    error = (completed.stderr or "").strip()
    if completed.returncode != 0 and not output:
        tail = error[-1200:] if error else f"exit code {completed.returncode}"
        return {"ran": False, "output": "", "detail": tail}
    if error and output:
        output = output + "\n\n[tool log]\n" + error[-2000:]
    return {"ran": bool(output), "output": output, "detail": "Finished in this window."}


def run_gemini(prompt: str, api_key: str, model: str) -> dict:
    url = GEMINI_ENDPOINT.format(model=model)
    try:
        payload = _post_json(
            url,
            {"contents": [{"parts": [{"text": prompt}]}]},
            {"Content-Type": "application/json", "x-goog-api-key": api_key},
            API_TIMEOUT_SECONDS,
        )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return {"ran": False, "output": "", "detail": _redact(body or f"Gemini returned HTTP {exc.code}.", [api_key])[:1200]}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {"ran": False, "output": "", "detail": _redact(str(exc), [api_key])}
    parts = []
    for candidate in payload.get("candidates") or []:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            if isinstance(part, dict) and part.get("text"):
                parts.append(str(part["text"]))
    text = "\n".join(parts).strip()
    if not text:
        return {"ran": False, "output": "", "detail": "Gemini returned no text."}
    return {"ran": True, "output": text, "detail": "Gemini finished in this window. The reply is saved under personal/briefs."}


def run_grok_api(prompt: str, api_key: str) -> dict:
    try:
        payload = _post_json(
            GROK_ENDPOINT,
            {"model": "grok-4.7", "input": prompt},
            {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
            API_TIMEOUT_SECONDS,
        )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return {"ran": False, "output": "", "detail": _redact(body or f"Grok returned HTTP {exc.code}.", [api_key])[:1200]}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {"ran": False, "output": "", "detail": _redact(str(exc), [api_key])}
    text = str(payload.get("output_text") or "").strip()
    if not text:
        chunks = []
        for item in payload.get("output") or []:
            if isinstance(item, dict):
                chunks.append(str(item.get("text") or item.get("content") or ""))
            elif isinstance(item, str):
                chunks.append(item)
        text = "\n".join(chunk for chunk in chunks if chunk).strip()
    if not text:
        return {"ran": False, "output": "", "detail": "Grok returned no text."}
    return {"ran": True, "output": text, "detail": "Grok finished in this window."}


def execute(destination: str, prompt: str, projects: list[dict], prefs: dict) -> dict:
    """Run the destination. External apps are not opened here."""
    if destination in {"gemini", "grok"}:
        from services.guard import evaluate

        if evaluate(prompt)["block_copy"]:
            return {
                "ran": False,
                "output": "",
                "detail": "Stopped. This prompt contains a work path, so it was not sent to Gemini or Grok.",
            }
    cwd = _working_directory(destination, projects)
    if destination == "gemini":
        api_key = secret("GEMINI_API_KEY")
        if not api_key:
            return {
                "ran": False,
                "output": "",
                "detail": "Gemini did not run. Put GEMINI_API_KEY in .env next to the app or in ~/ai-ops/.env.",
            }
        result = run_gemini(prompt, api_key, str(prefs.get("gemini_model") or "gemini-3.5-flash"))
        if result["ran"]:
            try:
                saved = save_pasted_brief(result["output"])
                result["saved_brief"] = saved["name"]
            except ValueError as exc:
                result["detail"] = f"Gemini finished in this window. The reply was not saved ({exc})."
        result["engine"] = "gemini-api"
        return result
    if destination == "grok":
        grok = shutil.which("grok")
        if grok:
            result = _run_process(
                [grok, "--no-auto-update", "--no-alt-screen", "--output-format", "plain", "-p", "Carry out the task that follows."],
                prompt,
                cwd,
            )
            result["engine"] = "grok-cli"
            if result["ran"]:
                result["detail"] = "Grok finished in this window."
            return result
        api_key = secret("XAI_API_KEY") or secret("GROK_API_KEY")
        if api_key:
            result = run_grok_api(prompt, api_key)
            result["engine"] = "grok-api"
            return result
        return {
            "ran": False,
            "output": "",
            "detail": "Grok did not run. Install the grok command, or put XAI_API_KEY in .env.",
        }
    if destination == "claude":
        claude = shutil.which("claude")
        if not claude:
            return {
                "ran": False,
                "output": "",
                "detail": "Claude did not run. Install the Claude Code CLI so `claude` is on PATH.",
            }
        mode = {"edits": "acceptEdits", "bypass": "bypassPermissions"}.get(str(prefs.get("auto_approve")), "acceptEdits")
        result = _run_process([claude, "--print", "--permission-mode", mode], prompt, cwd)
        result["engine"] = "claude-cli"
        if result["ran"]:
            result["detail"] = "Claude finished in this window."
        return result
    if destination == "antigravity":
        agy = shutil.which("agy")
        if not agy:
            return {
                "ran": False,
                "output": "",
                "detail": "Antigravity did not run. Install the agy command and leave it on PATH.",
            }
        result = _run_process([agy, "-p", "Carry out the task that follows."], prompt, cwd)
        result["engine"] = "agy-cli"
        if result["ran"]:
            result["detail"] = "Antigravity finished in this window."
        return result
    return {"ran": False, "output": "", "detail": "This route has no local runner."}
