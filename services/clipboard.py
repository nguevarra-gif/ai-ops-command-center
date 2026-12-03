"""Operating-system clipboard. The desktop window's JavaScript clipboard is not reliable on Windows.

Gemini and Grok do not provide a documented URL that prefills a prompt, so the
full prompt is copied here before the browser opens. Paste with Ctrl+V.
"""

from __future__ import annotations

import os
import shutil
import subprocess

TOAST = "Prompt copied. Paste with Ctrl+V."


def _run(command: list[str], data: str | None = None, *, decode: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        input=data,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=8,
        check=False,
    )


def copy_text(text: str) -> dict:
    """Copy `text` to the OS clipboard. Never raises."""
    if not isinstance(text, str) or text == "":
        return {"ok": False, "detail": "Nothing to copy."}
    try:
        if os.name == "nt":
            completed = _run(
                ["powershell", "-NoProfile", "-STA", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
                text,
            )
        elif shutil.which("pbcopy"):
            completed = _run(["pbcopy"], text)
        elif shutil.which("wl-copy"):
            completed = _run(["wl-copy"], text)
        elif shutil.which("xclip"):
            completed = _run(["xclip", "-selection", "clipboard"], text)
        else:
            return {"ok": False, "detail": "No clipboard tool was found. The prompt is shown below."}
        if completed.returncode != 0:
            return {"ok": False, "detail": "Clipboard copy failed. The prompt is shown below."}
    except (OSError, subprocess.TimeoutExpired):
        return {"ok": False, "detail": "Clipboard copy failed. The prompt is shown below."}
    return {"ok": True, "detail": TOAST}


def read_text() -> str:
    """Read the OS clipboard. Returns an empty string when it cannot be read."""
    try:
        if os.name == "nt":
            completed = _run(
                ["powershell", "-NoProfile", "-STA", "-Command", "Get-Clipboard -Raw"],
                decode=True,
            )
        elif shutil.which("pbpaste"):
            completed = _run(["pbpaste"])
        elif shutil.which("wl-paste"):
            completed = _run(["wl-paste", "--no-newline"])
        elif shutil.which("xclip"):
            completed = _run(["xclip", "-selection", "clipboard", "-o"])
        else:
            return ""
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if completed.returncode != 0:
        return ""
    return completed.stdout or ""
