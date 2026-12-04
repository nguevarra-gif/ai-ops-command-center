from __future__ import annotations

import json

from services.automate import execute


def _task(goal: str) -> dict:
    return {
        "goal": goal,
        "why": "Run inside the command center.",
        "avoid": "Do not open another application.",
        "done_list": ["The result is shown here", "No website is required", "Work files stay unread"],
        "batch": [],
    }


def test_gemini_runs_in_window_and_skips_the_browser(client, home, block_external_apps, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    turned_on = client.post(
        "/api/settings",
        json={
            "launch_on_route": True,
            "launch_scope": "focused",
            "auto_approve": "off",
            "automate": True,
        },
    )
    assert turned_on.status_code == 200
    notes = home / "notes"
    notes.mkdir()
    client.post("/api/projects", json={"name": "Notes", "path": str(notes), "lane": "personal"})
    captured: dict = {}

    class FakeResponse:
        def read(self):
            return json.dumps(
                {"candidates": [{"content": {"parts": [{"text": "# Done\n\nThe plan changed."}]}}]}
            ).encode()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def urlopen(request, timeout=0):
        captured["url"] = request.full_url
        captured["key"] = request.get_header("X-goog-api-key")
        captured["body"] = request.data.decode("utf-8")
        return FakeResponse()

    monkeypatch.setattr("services.automate.urllib.request.urlopen", urlopen)
    routed = client.post("/api/route", json=_task("summarize the transcript pdf")).json()
    assert routed["automation"]["ran"] is True
    assert "The plan changed." in routed["automation"]["output"]
    assert routed["automation"]["saved_brief"].endswith(".md")
    assert captured["key"] == "test-key-not-real"
    assert "test-key-not-real" not in routed["automation"]["detail"]
    assert "summarize the transcript pdf" in captured["body"]
    assert "gemini-3.5-flash:generateContent" in captured["url"]
    assert "key=" not in captured["url"]
    assert block_external_apps["browser"] == []
    brief = home / "ai-ops" / "personal" / "briefs" / routed["automation"]["saved_brief"]
    assert "The plan changed." in brief.read_text(encoding="utf-8")


def test_gemini_does_not_send_a_work_prompt(monkeypatch):
    called = []
    monkeypatch.setattr("services.automate._post_json", lambda *args, **kwargs: called.append(True))
    result = execute(
        "gemini",
        "edit ~/ai-ops/work/secret.py",
        [],
        {"gemini_model": "gemini-3.5-flash"},
    )
    assert result["ran"] is False
    assert called == []
    assert "work path" in result["detail"]


def test_claude_runs_the_local_cli_without_reading_work_files(tmp_path, monkeypatch):
    repo = tmp_path / "billing"
    repo.mkdir()
    (repo / "secret.txt").write_text("WORK_SENTINEL_9f3a", encoding="utf-8")
    seen: dict = {}

    def which(name: str):
        return "claude" if name == "claude" else None

    def run(command, **kwargs):
        seen["command"] = command
        seen["input"] = kwargs.get("input")
        seen["cwd"] = kwargs.get("cwd")

        class Completed:
            returncode = 0
            stdout = "Patched the handler."
            stderr = ""

        return Completed()

    monkeypatch.setattr("services.automate.shutil.which", which)
    monkeypatch.setattr("services.automate.subprocess.run", run)
    result = execute(
        "claude",
        "fix the bug in the handler",
        [{"open": True, "focused": True, "path": str(repo), "lane": "personal"}],
        {"auto_approve": "edits"},
    )
    assert result["ran"] is True
    assert result["output"] == "Patched the handler."
    assert seen["command"][:3] == ["claude", "--print", "--permission-mode"]
    assert seen["command"][3] == "acceptEdits"
    assert seen["cwd"] == str(repo)
    assert "WORK_SENTINEL_9f3a" not in seen["input"]


def test_grok_reports_how_to_run_when_nothing_is_installed(monkeypatch):
    monkeypatch.setattr("services.automate.shutil.which", lambda name: None)
    monkeypatch.setattr("services.automate.secret", lambda name: "")
    result = execute("grok", "implement the script", [], {})
    assert result["ran"] is False
    assert "grok" in result["detail"].casefold()
