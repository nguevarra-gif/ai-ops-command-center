"""Open the one tool a route needs, without a new pile of windows.

Employer Claude and Google Antigravity open the selected project in the
existing IDE window and a handoff note in the temp directory. Gemini and Grok
open a browser tab. Gemini ignores prompt query strings, so the prompt is
never placed in the URL. Nothing under ~/ai-ops/work is read.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import webbrowser
from pathlib import Path

from services.paths import is_inside_work, user_home

GEMINI_URL = "https://gemini.google.com/app"
GROK_URL = "https://grok.com/"


def vscode_command() -> list[str] | None:
    found = shutil.which("code")
    if found:
        return [found]
    candidates: list[Path] = []
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA")
        program = os.environ.get("ProgramFiles")
        program_x86 = os.environ.get("ProgramFiles(x86)")
        if local:
            candidates.append(Path(local) / "Programs" / "Microsoft VS Code" / "bin" / "code.cmd")
        if program:
            candidates.append(Path(program) / "Microsoft VS Code" / "bin" / "code.cmd")
        if program_x86:
            candidates.append(Path(program_x86) / "Microsoft VS Code" / "bin" / "code.cmd")
    else:
        candidates.extend(
            [
                Path("/opt/homebrew/bin/code"),
                Path("/usr/local/bin/code"),
                Path("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"),
            ]
        )
    for candidate in candidates:
        if candidate.is_file():
            return [str(candidate)]
    return None


def _popen(command: list[str]) -> None:
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(command, **kwargs)


def _folders(projects: list[dict], scope: str) -> list[str]:
    open_projects = [project for project in projects if project.get("open") and project.get("path")]
    if scope == "all":
        chosen = open_projects
    else:
        focused = [project for project in open_projects if project.get("focused")]
        chosen = focused or open_projects[:1]
    folders: list[str] = []
    for project in chosen:
        path = Path(str(project["path"]))
        try:
            if path.is_dir() and not path.is_symlink():
                folders.append(str(path))
            elif path.is_symlink() and path.is_dir() and not is_inside_work(path.resolve()):
                folders.append(str(path))
            elif path.is_symlink() and path.is_dir() and is_inside_work(path.resolve()):
                # Work projects may be symlinks. Opening the path in VS Code is the
                # local editor handoff; the app still does not read the files.
                folders.append(str(path))
        except OSError:
            continue
    return folders


def antigravity_candidates(platform: str | None = None, environ: dict | None = None, home: Path | None = None) -> list[Path]:
    """Default Antigravity IDE locations. The agent app is the fallback."""
    system = platform or os.name
    env = environ if environ is not None else os.environ
    root = home or user_home()
    candidates: list[Path] = []
    for name in ("antigravity-ide", "agy-ide"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    if system == "nt":
        local = env.get("LOCALAPPDATA")
        program = env.get("ProgramFiles")
        program_x86 = env.get("ProgramFiles(x86)")
        bases = [Path(value) for value in (local, program, program_x86) if value]
        for base in bases:
            candidates.append(base / "Programs" / "Antigravity IDE" / "Antigravity IDE.exe")
            candidates.append(base / "Programs" / "Antigravity IDE" / "bin" / "antigravity-ide.cmd")
            candidates.append(base / "Programs" / "Antigravity" / "Antigravity.exe")
    else:
        apps = [
            Path("/Applications/Antigravity IDE.app"),
            root / "Applications" / "Antigravity IDE.app",
            Path("/Applications/Antigravity.app"),
            root / "Applications" / "Antigravity.app",
        ]
        for app in apps:
            candidates.append(app)
            candidates.append(app / "Contents" / "Resources" / "app" / "bin" / "antigravity-ide")
        candidates.append(Path("/usr/bin/antigravity-ide"))
    return candidates


def _command_for(path: Path) -> list[str]:
    if path.suffix.casefold() == ".app" or path.name.endswith(".app"):
        return ["open", "-a", str(path), "--args"]
    return [str(path)]


def antigravity_command(configured: str = "") -> list[str] | None:
    if configured.strip():
        path = Path(configured.strip()).expanduser()
        if path.is_file() or (path.suffix.casefold() == ".app" and path.is_dir()):
            return _command_for(path)
        return None
    for candidate in antigravity_candidates():
        if candidate.is_file() or (candidate.suffix.casefold() == ".app" and candidate.is_dir()):
            return _command_for(candidate)
    return None


def gemini_page(configured: str) -> str:
    text = configured.strip()
    return text or GEMINI_URL


def write_handoff_file(text: str) -> str | None:
    """Write the prompt outside the work and personal trees so an IDE can open it."""
    if not text:
        return None
    directory = Path(tempfile.gettempdir())
    try:
        if is_inside_work(directory):
            return None
    except OSError:
        return None
    path = directory / "ai-ops-handoff.md"
    if path.is_symlink() or is_inside_work(path):
        return None
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    return str(path)


def _open_code_tool(command: list[str] | None, folders: list[str], prompt: str, missing: str) -> dict:
    if command is None:
        return {"launched": False, "target": "editor", "detail": missing, "prompt_file": None}
    if not folders:
        return {
            "launched": False,
            "target": "editor",
            "detail": "No open project folder exists to hand to the editor.",
            "prompt_file": None,
        }
    prompt_file = write_handoff_file(prompt)
    args = [*command, "--reuse-window", *folders]
    if prompt_file:
        args.append(prompt_file)
    _popen(args)
    names = ", ".join(Path(folder).name for folder in folders)
    return {
        "launched": True,
        "target": "editor",
        "paths": folders,
        "prompt_file": prompt_file,
        "detail": f"Opened {names} in the existing editor window. The prompt is in an editor tab and on the clipboard.",
    }


def launch_for_route(
    destination: str,
    projects: list[dict],
    *,
    enabled: bool,
    scope: str,
    prompt: str = "",
    gemini_url: str = "",
    antigravity_path: str = "",
    grok_keystroke: bool = False,
    grok_app_name: str = "Grok Build",
) -> dict:
    if not enabled:
        return {
            "launched": False,
            "target": None,
            "detail": "Automatic open is off. The prompt stays in this window.",
            "prompt_file": None,
        }
    if destination == "script":
        return {
            "launched": False,
            "target": None,
            "url": None,
            "prompt_file": None,
            "detail": "No model is opened. Put a zero-AI script in personal/scripts.",
        }
    folders = _folders(projects, scope)
    if destination == "claude":
        result = _open_code_tool(
            vscode_command(),
            folders,
            prompt,
            (
                "VS Code's `code` command was not found. On macOS open VS Code, "
                "then Command Palette → Shell Command: Install 'code' command in PATH. "
                "On Windows, re-run the VS Code installer and enable Add to PATH."
            ),
        )
        result["target"] = "vscode"
        return result
    if destination == "antigravity":
        result = _open_code_tool(
            antigravity_command(antigravity_path),
            folders,
            prompt,
            (
                "Google Antigravity was not found. Set antigravity_path in Settings "
                "to Antigravity IDE.exe on Windows or Antigravity IDE.app on macOS."
            ),
        )
        result["target"] = "antigravity"
        return result
    if destination == "gemini":
        url = gemini_page(gemini_url)
        webbrowser.open(url, new=2)
        return {
            "launched": True,
            "target": "browser",
            "url": url,
            "prompt_file": None,
            "detail": "Opened Gemini in a browser tab. The prompt is not in the URL.",
        }
    if destination == "grok":
        from services.grok_handoff import deliver_grok

        return deliver_grok(prompt, keystroke=grok_keystroke, app_name=grok_app_name or "Grok Build")
    return {"launched": False, "target": None, "detail": "No external tool for this route.", "prompt_file": None}
