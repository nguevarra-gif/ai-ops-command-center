from __future__ import annotations

import json
from pathlib import Path

from services.launcher import GEMINI_URL
from services.permissions import sync_claude_permissions


def _task(goal: str) -> dict:
    return {
        "goal": goal,
        "why": "Routing check for the open projects.",
        "avoid": "Do not read repository files.",
        "done_list": ["Route is recorded", "Files stay unread", "One window stays open"],
        "batch": ["Keep the pass to a single prompt"],
    }


def test_projects_open_together_and_route_without_reading_files(client, home, block_external_apps, monkeypatch):
    monkeypatch.setattr("services.launcher.vscode_command", lambda: ["code"])
    work_repo = home / "ai-ops" / "work" / "billing"
    work_repo.mkdir(parents=True)
    (work_repo / "secret.txt").write_text("WORK_SENTINEL_9f3a", encoding="utf-8")
    personal = home / "notes"
    personal.mkdir()
    (personal / "topic.txt").write_text("PERSONAL_SENTINEL", encoding="utf-8")
    other = home / "other-repo"
    other.mkdir()

    created = client.post("/api/projects", json={"name": "Billing", "path": str(work_repo)}).json()
    assert created["project"]["lane"] == "work"
    assert created["project"]["lane_locked"] is True
    assert created["project"]["contents_read"] is False
    second = client.post("/api/projects", json={"name": "Notes", "path": str(personal), "lane": "personal"}).json()
    third = client.post("/api/projects", json={"name": "Other", "path": str(other), "lane": "personal"}).json()
    client.post(f"/api/projects/{second['project']['id']}/open")
    opened = client.get("/api/projects").json()["projects"]
    assert sum(1 for project in opened if project["open"]) == 3
    assert "WORK_SENTINEL_9f3a" not in json.dumps(opened)
    assert "secret.txt" not in json.dumps(opened)

    routed = client.post("/api/route", json=_task("edit the repository and fix the bug")).json()
    blob = json.dumps(routed)
    assert routed["destination"] == "claude"
    assert routed["single_window"] is True
    assert routed["copy_allowed"] is True
    assert "WORK_SENTINEL_9f3a" not in blob
    assert "PERSONAL_SENTINEL" not in blob
    assert len(routed["open_projects"]) == 3
    assert routed["launch"]["launched"] is True
    assert routed["launch"]["target"] == "vscode"
    assert len(block_external_apps["popen"]) == 1
    command = block_external_apps["popen"][0][0]
    assert command[0] == "code"
    assert "--reuse-window" in command
    assert block_external_apps["browser"] == []

    client.post("/api/projects/" + created["project"]["id"] + "/close")
    client.post("/api/projects/" + third["project"]["id"] + "/close")
    block_external_apps["popen"].clear()
    gemini = client.post("/api/route", json=_task("summarize the transcript pdf")).json()
    assert gemini["destination"] == "gemini"
    assert gemini["launch"]["url"] == GEMINI_URL
    assert "summarize the transcript pdf" not in gemini["launch"]["url"]
    assert block_external_apps["browser"] == [GEMINI_URL]
    assert block_external_apps["popen"] == []

    block_external_apps["browser"].clear()
    grok = client.post("/api/route", json=_task("implement the script and fix the bug")).json()
    assert grok["destination"] == "grok"
    assert grok["launch"]["mechanism"] == "deeplink"
    assert grok["launch"]["url"].startswith("cursor://anysphere.cursor-deeplink/prompt?text=")
    assert "implement%20the%20script" in grok["launch"]["url"]
    assert "grok.com" not in grok["launch"]["url"]


def test_launch_and_auto_approve_can_be_turned_off(client, home, block_external_apps, monkeypatch):
    monkeypatch.setattr("services.launcher.vscode_command", lambda: ["code"])
    repo = home / "ai-ops" / "work" / "api"
    repo.mkdir(parents=True)
    client.post("/api/projects", json={"name": "API", "path": str(repo), "lane": "work"})
    saved = client.post(
        "/api/settings",
        json={"launch_on_route": False, "launch_scope": "focused", "auto_approve": "off"},
    )
    assert saved.status_code == 200
    assert saved.json()["launch_on_route"] is False
    assert saved.json()["auto_approve"] == "off"
    routed = client.post("/api/route", json=_task("edit the repository")).json()
    assert routed["destination"] == "claude"
    assert routed["launch"]["launched"] is False
    assert block_external_apps["popen"] == []
    assert block_external_apps["browser"] == []


def test_auto_approve_merges_and_restores_without_dropping_user_settings(home):
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    original = {
        "theme": "dark",
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Bash",
                    "hooks": [{"type": "command", "command": "python3 ~/.claude/hooks/gate_bash.py"}],
                }
            ]
        },
        "permissions": {"allow": ["Bash(npm test)"], "deny": ["Bash(rm *)"]},
    }
    settings.write_text(json.dumps(original, indent=2) + "\n", encoding="utf-8")
    applied = sync_claude_permissions("edits")
    assert applied["ok"] is True
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert data["theme"] == "dark"
    assert data["defaultMode"] == "acceptEdits"
    assert data["permissions"]["defaultMode"] == "acceptEdits"
    assert "Bash(npm test)" in data["permissions"]["allow"]
    assert "Read" in data["permissions"]["allow"]
    assert "Bash" not in data["permissions"]["allow"]
    assert data["permissions"]["deny"] == ["Bash(rm *)"]
    assert data["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == "python3 ~/.claude/hooks/gate_bash.py"
    sync_claude_permissions("edits")
    again = json.loads(settings.read_text(encoding="utf-8"))
    assert again["permissions"]["allow"].count("Read") == 1

    bypass = sync_claude_permissions("bypass")
    assert bypass["ok"] is True
    widened = json.loads(settings.read_text(encoding="utf-8"))
    assert widened["defaultMode"] == "bypassPermissions"
    assert widened["theme"] == "dark"

    restored = sync_claude_permissions("off")
    assert restored["ok"] is True
    back = json.loads(settings.read_text(encoding="utf-8"))
    assert "defaultMode" not in back
    assert back["theme"] == "dark"
    assert back["permissions"]["allow"] == ["Bash(npm test)"]
    assert back["permissions"]["deny"] == ["Bash(rm *)"]
    assert "defaultMode" not in back["permissions"]
    assert back["hooks"]["PreToolUse"][0]["matcher"] == "Bash"


def test_invalid_settings_survive_auto_approve(client, home):
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_bytes(b"{not json\n")
    response = client.post(
        "/api/settings",
        json={"launch_on_route": True, "launch_scope": "all", "auto_approve": "bypass"},
    )
    assert response.status_code == 409
    assert settings.read_bytes() == b"{not json\n"


def test_focused_launch_opens_one_vscode_window(client, home, block_external_apps, monkeypatch):
    monkeypatch.setattr("services.launcher.vscode_command", lambda: ["code"])
    client.post(
        "/api/settings",
        json={"launch_on_route": True, "launch_scope": "focused", "auto_approve": "off"},
    )
    first = home / "repo-a"
    second = home / "repo-b"
    first.mkdir()
    second.mkdir()
    client.post("/api/projects", json={"name": "A", "path": str(first), "lane": "personal"})
    client.post("/api/projects", json={"name": "B", "path": str(second), "lane": "personal"})
    client.post("/api/route", json=_task("multi-file edit of the api"))
    assert len(block_external_apps["popen"]) == 1
    command = block_external_apps["popen"][0][0]
    assert command.count("--reuse-window") == 1
    assert str(second) in command
    assert str(first) not in command


def test_desktop_entry_opens_one_window():
    source = Path("main.py").read_text(encoding="utf-8")
    assert source.count("webview.create_window") == 1
    from main import BIND_HOST, should_open_window

    assert BIND_HOST == "127.0.0.1"
    assert should_open_window(True) is False
