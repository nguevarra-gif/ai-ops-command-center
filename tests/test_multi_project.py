from __future__ import annotations

import os
import socket
import sys
import threading
import time

import pytest

from services.projects import add_project, list_public


def _make(home, *names):
    paths = []
    for name in names:
        folder = home / name
        folder.mkdir()
        paths.append(folder)
    return paths


def _add(client, name, path, lane="personal"):
    response = client.post("/api/projects", json={"name": name, "path": str(path), "lane": lane})
    assert response.status_code == 200, response.text
    return response.json()["project"]


def test_several_projects_stay_listed_open_and_in_stable_order(client, home):
    first, second, third = _make(home, "one", "two", "three")
    a = _add(client, "One", first)
    b = _add(client, "Two", second)
    c = _add(client, "Three", third)

    listed = client.get("/api/projects").json()["projects"]
    assert [item["name"] for item in listed] == ["One", "Two", "Three"]
    assert all(item["open"] for item in listed)
    assert [item["focused"] for item in listed] == [False, False, True]

    for target in (a, b, c, a):
        client.post(f"/api/projects/{target['id']}/open")
        listed = client.get("/api/projects").json()["projects"]
        assert [item["name"] for item in listed] == ["One", "Two", "Three"]
        assert [item["id"] for item in listed if item["focused"]] == [target["id"]]


def test_projects_close_and_remove_independently(client, home):
    first, second, third = _make(home, "one", "two", "three")
    a = _add(client, "One", first)
    b = _add(client, "Two", second)
    c = _add(client, "Three", third)

    client.post(f"/api/projects/{c['id']}/close")
    listed = {item["id"]: item for item in client.get("/api/projects").json()["projects"]}
    assert listed[c["id"]]["open"] is False
    assert listed[b["id"]]["open"] and not listed[b["id"]]["focused"]
    assert listed[a["id"]]["open"] and listed[a["id"]]["focused"]

    assert client.delete(f"/api/projects/{b['id']}").status_code == 200
    remaining = client.get("/api/projects").json()["projects"]
    assert [item["name"] for item in remaining] == ["One", "Three"]
    assert [item["name"] for item in remaining if item["focused"]] == ["One"]
    assert first.exists() and second.exists() and third.exists()

    assert client.post(f"/api/projects/{c['id']}/open").status_code == 200
    reopened = client.get("/api/projects").json()["projects"]
    assert all(item["open"] for item in reopened)
    assert [item["name"] for item in reopened if item["focused"]] == ["Three"]


def test_duplicate_path_is_rejected_by_resolved_path_and_names_the_owner(client, home):
    (repo,) = _make(home, "repo")
    _add(client, "Original", repo)
    for spelling in (str(repo), str(repo) + "/", str(repo / "..") + "/repo", str(repo / ".")):
        response = client.post("/api/projects", json={"name": "Copy", "path": spelling, "lane": "personal"})
        assert response.status_code == 400
        assert "Original" in response.json()["detail"]
    assert len(client.get("/api/projects").json()["projects"]) == 1


@pytest.mark.skipif(sys.platform in {"darwin", "win32"}, reason="case-insensitive file systems")
def test_paths_that_differ_only_by_case_are_separate_on_case_sensitive_systems(client, home):
    upper, lower = _make(home, "Repo", "repo")
    _add(client, "Upper", upper)
    _add(client, "Lower", lower)
    assert len(client.get("/api/projects").json()["projects"]) == 2


def test_same_name_in_two_folders_is_allowed(client, home):
    first, second = _make(home, "a", "b")
    _add(client, "App", first)
    _add(client, "App", second)
    assert [item["name"] for item in list_public()] == ["App", "App"]


def test_work_repository_stays_work_and_is_not_routed_to_gemini_or_grok(client, home, block_external_apps):
    work = home / "ai-ops" / "work" / "billing"
    work.mkdir(parents=True)
    (personal,) = _make(home, "notes")
    _add(client, "Billing", work, lane="personal")
    _add(client, "Notes", personal)
    listed = {item["name"]: item for item in client.get("/api/projects").json()["projects"]}
    assert listed["Billing"]["lane"] == "work"
    assert listed["Billing"]["lane_locked"] is True
    assert listed["Notes"]["lane"] == "personal"

    task = {
        "goal": "summarize the transcript pdf and fix the bug in the repository",
        "why": "Routing check.",
        "avoid": "Do not read files.",
        "done_list": ["a", "b", "c"],
        "batch": ["one pass"],
    }
    routed = client.post("/api/route", json=task).json()
    assert routed["destination"] not in {"gemini", "grok"}


def test_add_project_service_appends_and_keeps_earlier_projects(home):
    first, second = _make(home, "x", "y")
    add_project("X", str(first), "personal")
    add_project("Y", str(second), "personal")
    assert [item["name"] for item in list_public()] == ["X", "Y"]


@pytest.fixture
def live_server(home):
    pytest.importorskip("uvicorn")
    import uvicorn

    from server.app import create_app

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def test_browser_add_form_resets_and_tabs_switch(live_server, home):
    sync_api = pytest.importorskip("playwright.sync_api")
    one, two, three = _make(home, "one", "two", "three")
    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Exception as exc:  # browser binary not installed
            pytest.skip(f"chromium unavailable: {exc}")
        page = browser.new_page()
        page.goto(live_server)

        def add(name, folder, lane="personal"):
            page.click("#show-add")
            page.fill("#project-name", name)
            page.fill("#project-path", str(folder))
            page.select_option("#project-lane", lane)
            page.click("#add-project")
            page.wait_for_function(
                "n => [...document.querySelectorAll('#open-projects .tab')].some(t => t.textContent.includes(n))", arg=name
            )
            assert page.input_value("#project-name") == ""
            assert page.input_value("#project-path") == ""
            assert page.input_value("#project-lane") == "auto"

        add("One", one)
        add("Two", two)
        add("Three", three)
        tabs = page.locator("#open-projects .tab")
        assert tabs.count() == 3
        assert page.locator("#saved-projects .file").count() == 3

        def selected():
            return page.locator("#open-projects .tab.selected").inner_text().split()[0]

        assert selected() == "Three"
        tabs.nth(0).click()
        page.wait_for_function("() => document.querySelector('#open-projects .tab.selected').textContent.startsWith('One')")
        assert [t.split()[0] for t in tabs.all_inner_texts()] == ["One", "Two", "Three"]
        tabs.nth(1).click()
        page.wait_for_function("() => document.querySelector('#open-projects .tab.selected').textContent.startsWith('Two')")
        assert [t.split()[0] for t in tabs.all_inner_texts()] == ["One", "Two", "Three"]

        page.locator("#saved-projects .file", has_text="Two").get_by_role("button", name="Remove").click()
        page.wait_for_function("() => document.querySelectorAll('#open-projects .tab').length === 2")
        assert [t.split()[0] for t in tabs.all_inner_texts()] == ["One", "Three"]
        assert page.locator("#saved-projects .file").count() == 2

        page.fill("#project-name", "Dup")
        page.fill("#project-path", str(one))
        page.click("#add-project")
        page.wait_for_function("() => document.getElementById('banner').textContent.includes('already added')")
        assert page.input_value("#project-name") == "Dup"
        browser.close()
