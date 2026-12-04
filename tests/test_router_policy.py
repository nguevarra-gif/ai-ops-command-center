from __future__ import annotations

from services.projects import infer_lane
from services.router import decide, route_task
from pathlib import Path


def _fields(goal: str, **extra):
    payload = {
        "goal": goal,
        "why": "Keep the token spend small.",
        "avoid": "Do not read files.",
        "done_list": ["Route is the cheap one", "Work text stays out", "Tokens are shown"],
        "batch": ["please trim this", "please trim this"],
    }
    payload.update(extra)
    return payload


def test_lunch_with_a_work_repo_open_goes_to_grok_without_the_path():
    projects = [{
        "name": "Judith",
        "path": "/Users/nguevarra/Documents/mobileapps_traxion/judith_flutter",
        "lane": "work",
        "open": True,
        "focused": True,
    }]
    decision = decide("whats best food for lunch\ni want a soup", projects)
    assert decision["destination"] == "grok"
    assert decision["work_bound"] is False
    assert "mobileapps_traxion" not in "\n".join(
        project["path"] for project in decision["open_projects"] if False
    )


def test_repo_edit_on_a_work_repo_stays_on_the_code_tool():
    projects = [{"name": "Judith", "path": "/tmp/mobileapps_traxion/judith", "lane": "work", "open": True, "focused": True}]
    decision = decide("edit the repository and fix the bug", projects)
    assert decision["destination"] == "claude"
    assert decision["work_bound"] is True


def test_heavy_text_goes_to_gemini_before_grok():
    decision = decide("summarize the transcript pdf", [], heavy=True)
    assert decision["destination"] == "gemini"
    assert decision["downstream"] == "grok"


def test_repeatable_task_skips_models():
    decision = decide("every time a file arrives, sort it", [])
    assert decision["destination"] == "script"


def test_traxion_path_is_inferred_as_work_and_can_be_overridden(home):
    folder = Path("/Users/nguevarra/Documents/mobileapps_traxion/judith_flutter")
    lane, reason = infer_lane(folder)
    assert lane == "work"
    assert "mobileapps_traxion" in reason
    created = __import__("fastapi.testclient", fromlist=["TestClient"])
    from fastapi.testclient import TestClient
    from server.app import create_app

    with TestClient(create_app()) as client:
        added = client.post(
            "/api/projects",
            json={"name": "Judith", "path": str(home / "mobileapps_traxion" / "judith")},
        ).json()["project"]
        assert added["lane"] == "work"
        assert added["lane_locked"] is False
        forced = client.post(
            "/api/projects",
            json={
                "name": "Notes",
                "path": str(home / "notes"),
                "lane": "personal",
            },
        ).json()["project"]
        assert forced["lane"] == "personal"


def test_route_omits_work_path_from_a_grok_prompt_and_reports_tokens(home):
    from fastapi.testclient import TestClient
    from server.app import create_app

    repo = home / "mobileapps_traxion" / "judith"
    repo.mkdir(parents=True)
    with TestClient(create_app()) as client:
        client.post("/api/projects", json={"name": "Judith", "path": str(repo)})
        preview = client.post("/api/route", json={**_fields("whats best food for lunch"), "handoff": False}).json()
        assert preview["destination"] == "grok"
        assert preview["launch"]["launched"] is False
        assert str(repo) not in preview["text"]
        assert "mobileapps_traxion" not in preview["text"]
        assert preview["tokens_saved"] > 0
        sent = client.post("/api/route", json={**_fields("edit the repository and fix the bug"), "override": "grok"}).json()
        assert sent["override_rejected"] is True
        assert sent["destination"] == "claude"
