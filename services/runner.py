"""Run zero-AI scripts from ~/ai-ops/personal/scripts.

stdout and stderr are trimmed to the first 15 lines and the last 40 lines.
The process exit code is returned unchanged. Scripts are not launched through
a shell, and nothing under ~/ai-ops/work is read by the runner.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from services.paths import is_inside, is_inside_work, scripts_dir

HEAD_LINES = 15
TAIL_LINES = 40
MAX_CAPTURE_BYTES = 2_000_000
DEFAULT_TIMEOUT_SECONDS = 120


def trim_stream(text: str, head: int = HEAD_LINES, tail: int = TAIL_LINES) -> dict:
    """Keep the first `head` lines and the last `tail` lines of `text`."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    lines = text.splitlines()
    total = len(lines)
    if total <= head + tail:
        return {
            "text": text,
            "trimmed": False,
            "total_lines": total,
            "omitted_lines": 0,
        }
    omitted = total - head - tail
    kept = lines[:head] + [f"--- [{omitted} lines trimmed] ---"] + lines[-tail:]
    trimmed = "\n".join(kept)
    if text.endswith("\n"):
        trimmed += "\n"
    return {
        "text": trimmed,
        "trimmed": True,
        "total_lines": total,
        "omitted_lines": omitted,
    }


def list_scripts() -> list[dict[str, str]]:
    root = scripts_dir()
    if not root.is_dir() or root.is_symlink() or is_inside_work(root):
        return []
    items: list[dict[str, str]] = []
    try:
        entries = list(root.iterdir())
    except OSError:
        return []
    root_resolved = root.resolve()
    for entry in entries:
        if not entry.name.endswith(".py") or entry.name.startswith("."):
            continue
        if entry.name != Path(entry.name).name:
            continue
        if entry.is_symlink() or not entry.is_file():
            continue
        try:
            resolved = entry.resolve()
        except OSError:
            continue
        if not is_inside(resolved, root_resolved) or is_inside_work(resolved):
            continue
        items.append({"name": entry.name})
    items.sort(key=lambda item: item["name"].casefold())
    return items


def resolve_script(name: str) -> Path:
    if not isinstance(name, str) or name != Path(name).name or not name.endswith(".py") or name.startswith("."):
        raise ValueError("script name must be a .py file in the scripts folder")
    root = scripts_dir()
    if not root.is_dir() or is_inside_work(root):
        raise FileNotFoundError(name)
    candidate = root / name
    if candidate.is_symlink():
        raise ValueError("refusing to follow symlink")
    if not candidate.is_file():
        raise FileNotFoundError(name)
    resolved = candidate.resolve()
    if not is_inside(resolved, root.resolve()) or is_inside_work(resolved):
        raise ValueError("refusing to run a script outside the scripts folder")
    return candidate


def _decode(data: bytes | None) -> tuple[str, bool]:
    raw = data or b""
    capped = False
    if len(raw) > MAX_CAPTURE_BYTES:
        raw = raw[:MAX_CAPTURE_BYTES]
        capped = True
    return raw.decode("utf-8", errors="replace"), capped


def run_script(name: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> dict:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("timeout must be between 1 and 300 seconds")
    if timeout < 1 or timeout > 300:
        raise ValueError("timeout must be between 1 and 300 seconds")
    path = resolve_script(name)
    command = [sys.executable, str(path)]
    kwargs: dict = {
        "cwd": str(scripts_dir()),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    started = time.monotonic()
    timed_out = False
    proc = subprocess.Popen(command, **kwargs)
    try:
        out_bytes, err_bytes = proc.communicate(timeout=float(timeout))
        code: int | None = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        out_bytes, err_bytes = proc.communicate()
        code = None
    stdout, stdout_capped = _decode(out_bytes)
    stderr, stderr_capped = _decode(err_bytes)
    stdout_view = trim_stream(stdout)
    stderr_view = trim_stream(stderr)
    return {
        "name": path.name,
        "exit_code": code,
        "timed_out": timed_out,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "stdout": stdout_view["text"],
        "stderr": stderr_view["text"],
        "stdout_trimmed": bool(stdout_view["trimmed"] or stdout_capped),
        "stderr_trimmed": bool(stderr_view["trimmed"] or stderr_capped),
        "stdout_total_lines": stdout_view["total_lines"],
        "stderr_total_lines": stderr_view["total_lines"],
        "stdout_omitted_lines": stdout_view["omitted_lines"],
        "stderr_omitted_lines": stderr_view["omitted_lines"],
    }
