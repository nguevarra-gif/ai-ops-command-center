"""Put a compiled prompt into the Grok Build desktop app. No API key is used.

Grok Build is the desktop app (the renamed Cursor Agents window). It does not
register grok://. The documented prefill is:

    cursor://anysphere.cursor-deeplink/prompt?text=...

The link is limited to 10,000 characters. A longer prompt is not placed in the
URL. On macOS, if the user turns on keystroke paste, the app is activated and
Cmd+V is sent. Otherwise the prompt stays on the clipboard for a manual paste.
"""

from __future__ import annotations

import subprocess
import sys
import webbrowser
from urllib.parse import quote

from services.guard import evaluate

DEEPLINK_PREFIX = "cursor://anysphere.cursor-deeplink/prompt?text="
DEEPLINK_LIMIT = 10000


def grok_deeplink(prompt: str) -> str | None:
    """Return a prefilled Grok Build link, or None when it would exceed the limit."""
    if not prompt.strip():
        return None
    if evaluate(prompt)["block_copy"]:
        return None
    url = DEEPLINK_PREFIX + quote(prompt, safe="")
    if len(url) > DEEPLINK_LIMIT:
        return None
    return url


def open_url(url: str) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(
            ["open", url],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return
    if sys.platform == "win32":
        import os

        os.startfile(url)  # type: ignore[attr-defined]
        return
    webbrowser.open(url, new=2)


def paste_into_app(app_name: str) -> bool:
    """Activate a macOS app and press Cmd+V. Requires Accessibility permission."""
    safe = "".join(character for character in app_name if character not in {'"', "\\", "\n", "\r"})
    if not safe:
        return False
    try:
        completed = subprocess.run(
            [
                "osascript",
                "-e",
                f'tell application "{safe}" to activate',
                "-e",
                "delay 0.6",
                "-e",
                'tell application "System Events" to keystroke "v" using command down',
            ],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0


def deliver_grok(prompt: str, *, keystroke: bool, app_name: str) -> dict:
    """Open Grok Build with the prompt filled in, without calling an API."""
    if not prompt.strip() or evaluate(prompt)["block_copy"]:
        return {
            "launched": False,
            "target": "grok-build",
            "mechanism": "blocked",
            "url": None,
            "detail": "Prompt was not sent to Grok because it contains a work path or is empty.",
        }
    link = grok_deeplink(prompt)
    if link:
        open_url(link)
        return {
            "launched": True,
            "target": "grok-build",
            "mechanism": "deeplink",
            "url": link,
            "detail": "Opened Grok Build with the prompt filled in. Review it, then send. No API key is used.",
        }
    if keystroke and sys.platform == "darwin" and paste_into_app(app_name):
        return {
            "launched": True,
            "target": "grok-build",
            "mechanism": "keystroke",
            "url": None,
            "detail": f"Prompt copied. {app_name} is frontmost and Cmd+V was sent.",
        }
    shortcut = "Cmd+V" if sys.platform == "darwin" else "Ctrl+V"
    return {
        "launched": False,
        "target": "grok-build",
        "mechanism": "clipboard",
        "url": None,
        "detail": f"Prompt copied. Paste with {shortcut}. The prompt is too long for a Grok Build link.",
    }
