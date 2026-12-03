from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from server.app import create_app


def test_work_tree_is_never_listed(home, monkeypatch):
    work = home / "ai-ops" / "work"
    work.mkdir(parents=True)
    (work / "secret.txt").write_text("WORK_SENTINEL_9f3a", encoding="utf-8")
    inbox = home / "ai-ops" / "personal" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "ok.txt").write_text("hello inbox", encoding="utf-8")
    original = Path.iterdir

    def guarded(self):
        if self.name == "work" and self.parent.name == "ai-ops":
            raise AssertionError("work directory was listed")
        return original(self)

    monkeypatch.setattr(Path, "iterdir", guarded)
    with TestClient(create_app()) as client:
        blob = json.dumps(
            [
                client.get("/api/health").json(),
                client.get("/api/inbox").json(),
                client.get("/api/briefs").json(),
                client.get("/api/scripts").json(),
                client.get("/api/alerts").json(),
                client.get("/api/projects").json(),
            ]
        )
    assert "WORK_SENTINEL_9f3a" not in blob
    assert "secret.txt" not in blob
    assert "ok.txt" in blob


def test_ui_has_required_controls():
    page = Path("static/index.html").read_text(encoding="utf-8")
    for label in (
        "Compile & Copy Batched Prompt",
        "Copy Gemini Intern Prompt",
        "Load into Prompt Studio",
        "Copy Brief",
        "Clean Processed Inbox",
        "Copy Grok Delta Prompt",
        "Install / Repair Missing Files",
        "Copy doorbell.js",
        "Add project",
        "Open the tool when routing",
        "Approve edits",
        "Paste brief from clipboard",
        "Prompt copied. Paste with Ctrl+V.",
        "Google Antigravity",
    ):
        assert label in page or label.replace("&", "&amp;") in page
    assert "copied.guard.block_copy" in page
    assert "if (!route.copy_allowed)" in page
    assert page.index("if (!route.copy_allowed)") < page.index("writeClipboard(route.text)")
    assert "Content-Security-Policy" in page


def test_tracked_source_does_not_contain_the_env_secret():
    env = Path(".env")
    if not env.is_file():
        return
    key = ""
    for line in env.read_text(encoding="utf-8").splitlines():
        if line.startswith("GEMINI_API_KEY="):
            key = line.split("=", 1)[1].strip()
    if not key:
        return
    skip = {".env", ".git", "__pycache__", ".pytest_cache", ".venv", "venv"}
    for path in Path(".").rglob("*"):
        if not path.is_file() or any(part in skip for part in path.parts):
            continue
        if path.name == ".env":
            continue
        assert key.encode() not in path.read_bytes()
