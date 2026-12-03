"""Open the one tool a route needs, without a new pile of windows.

Employer Claude opens the selected project in the existing VS Code window
(`code --reuse-window`). Gemini and Grok open a browser tab to a fixed URL.
Prompt text and repository file contents are never put in the URL, and nothing
under ~/ai-ops/work is read.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import webbrowser
from pathlib import Path

from services.paths import is_inside_work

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


def launch_for_route(destination: str, projects: list[dict], *, enabled: bool, scope: str) -> dict:
    if not enabled:
        return {
            "launched": False,
            "target": None,
            "detail": "Automatic open is off. The prompt stays in this window.",
        }
    if destination == "claude":
        command = vscode_command()
        if command is None:
            return {
                "launched": False,
                "target": "vscode",
                "detail": (
                    "VS Code's `code` command was not found. On macOS open VS Code, "
                    "then Command Palette → Shell Command: Install 'code' command in PATH. "
                    "On Windows, re-run the VS Code installer and enable Add to PATH."
                ),
            }
        folders = _folders(projects, scope)
        if not folders:
            return {
                "launched": False,
                "target": "vscode",
                "detail": "Claude was selected, and no open project folder exists to hand to VS Code.",
            }
        _popen([*command, "--reuse-window", *folders])
        names = ", ".join(Path(folder).name for folder in folders)
        return {
            "launched": True,
            "target": "vscode",
            "paths": folders,
            "detail": f"Opened {names} in the existing VS Code window.",
        }
    if destination == "gemini":
        webbrowser.open(GEMINI_URL, new=2)
        return {
            "launched": True,
            "target": "browser",
            "url": GEMINI_URL,
            "detail": "Opened Gemini in a browser tab. Paste the copied prompt there. The prompt is not in the URL.",
        }
    if destination == "grok":
        webbrowser.open(GROK_URL, new=2)
        return {
            "launched": True,
            "target": "browser",
            "url": GROK_URL,
            "detail": "Opened Grok in a browser tab. Paste the copied prompt there. The prompt is not in the URL.",
        }
    return {"launched": False, "target": None, "detail": "No external tool for this route."}
