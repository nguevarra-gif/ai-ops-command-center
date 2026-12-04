from __future__ import annotations

import json
from pathlib import Path

from services.launcher import GEMINI_URL, antigravity_candidates


def _task(goal: str) -> dict:
    return {
        "goal": goal,
        "why": "Handoff check.",
        "avoid": "Do not read repository files.",
        "done_list": ["Prompt is copied", "URL stays clean", "Work files stay unread"],
        "batch": [],
    }


def test_default_antigravity_install_paths():
    windows = antigravity_candidates(
        "nt",
        {"LOCALAPPDATA": "C:/Users/me/AppData/Local", "ProgramFiles": "C:/Program Files"},
        Path("/Users/me"),
    )
    assert any(path.name == "Antigravity IDE.exe" and path.parent.name == "Antigravity IDE" for path in windows)
    assert any(path.name == "Antigravity.exe" and path.parent.name == "Antigravity" for path in windows)
    mac = antigravity_candidates("posix", {}, Path("/Users/me"))
    assert any(path.name == "Antigravity IDE.app" for path in mac)
    assert any(path.name == "antigravity-ide" for path in mac)


def test_gemini_and_grok_copy_the_prompt_and_leave_the_url_clean(client, home, block_external_apps):
    notes = home / "notes"
    notes.mkdir()
    client.post("/api/projects", json={"name": "Notes", "path": str(notes), "lane": "personal"})
    gemini = client.post("/api/route", json=_task("summarize the transcript pdf")).json()
    assert gemini["destination"] == "gemini"
    assert gemini["launch"]["url"] == GEMINI_URL
    assert "summarize" not in gemini["launch"]["url"]
    assert gemini["clipboard"]["detail"] == "Prompt copied. Paste with Ctrl+V."
    assert gemini["clipboard"]["ok"] is True
    assert block_external_apps["clipboard"][-1] == gemini["text"]
    assert "summarize the transcript pdf" in block_external_apps["clipboard"][-1]

    saved = client.post(
        "/api/settings",
        json={
            "launch_on_route": True,
            "launch_scope": "focused",
            "auto_approve": "off",
            "gemini_url": "https://gemini.google.com/gem/intern",
        },
    )
    assert saved.status_code == 200
    block_external_apps["browser"].clear()
    again = client.post("/api/route", json=_task("summarize the transcript pdf")).json()
    assert again["launch"]["url"] == "https://gemini.google.com/gem/intern"
    assert "summarize" not in again["launch"]["url"]

    rejected = client.post(
        "/api/settings",
        json={
            "launch_on_route": True,
            "launch_scope": "focused",
            "auto_approve": "off",
            "gemini_url": "https://evil.example/gem",
        },
    )
    assert rejected.status_code == 400


def test_antigravity_route_opens_the_repo_and_keeps_the_air_gap(client, home, block_external_apps):
    exe = home / "Antigravity IDE.exe"
    exe.write_text("", encoding="utf-8")
    repo = home / "ai-ops" / "work" / "billing"
    repo.mkdir(parents=True)
    (repo / "secret.txt").write_text("WORK_SENTINEL_9f3a", encoding="utf-8")
    client.post("/api/projects", json={"name": "Billing", "path": str(repo), "lane": "work"})
    saved = client.post(
        "/api/settings",
        json={
            "launch_on_route": True,
            "launch_scope": "focused",
            "auto_approve": "off",
            "code_tool": "antigravity",
            "antigravity_path": str(exe),
        },
    )
    assert saved.status_code == 200
    routed = client.post("/api/route", json=_task("edit the repository")).json()
    blob = json.dumps(routed)
    assert routed["destination"] == "antigravity"
    assert routed["copy_allowed"] is True
    assert "WORK_SENTINEL_9f3a" not in blob
    assert "WORK_SENTINEL_9f3a" not in block_external_apps["clipboard"][-1]
    assert block_external_apps["browser"] == []
    command = block_external_apps["popen"][-1][0]
    assert command[0] == str(exe)
    assert "--reuse-window" in command
    assert str(repo) in command
    prompt_file = Path(routed["launch"]["prompt_file"])
    assert prompt_file.is_file()
    assert "edit the repository" in prompt_file.read_text(encoding="utf-8")
    assert "WORK_SENTINEL_9f3a" not in prompt_file.read_text(encoding="utf-8")
    assert "work" not in prompt_file.parts


def test_paste_brief_saves_markdown_and_refuses_work_text(client, home):
    saved = client.post(
        "/api/briefs/paste",
        json={"text": "# Pricing notes\n\nGemini said the plan changed.\n"},
    )
    assert saved.status_code == 200
    name = saved.json()["name"]
    assert name.endswith(".md")
    path = home / "ai-ops" / "personal" / "briefs" / name
    assert path.read_text(encoding="utf-8").startswith("# Pricing notes")
    blocked = client.post("/api/briefs/paste", json={"text": "see ~/ai-ops/work/secret.py"})
    assert blocked.status_code == 400
    assert "secret.py" not in " ".join(item.name for item in (home / "ai-ops" / "personal" / "briefs").iterdir())
