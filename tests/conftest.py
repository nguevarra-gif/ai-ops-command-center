from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def home(monkeypatch, tmp_path: Path) -> Path:
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("HOME", str(root))
    monkeypatch.setenv("USERPROFILE", str(root))
    return root


@pytest.fixture
def client(home: Path):
    from fastapi.testclient import TestClient

    from server.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def block_external_apps(monkeypatch):
    """Tests must not open VS Code, a browser, or any network service."""
    calls = {"popen": [], "browser": []}

    def popen(command):
        calls["popen"].append((list(command), {}))

    def browser(url, new=0, autoraise=True):
        calls["browser"].append(url)
        return True

    def copy_text(text):
        calls["clipboard"].append(text)
        return {"ok": True, "detail": "Prompt copied. Paste with Ctrl+V."}

    def read_text():
        return ""

    def open_url(url):
        calls["browser"].append(url)

    monkeypatch.setattr("services.launcher._popen", popen)
    monkeypatch.setattr("services.launcher.webbrowser.open", browser)
    monkeypatch.setattr("services.grok_handoff.open_url", open_url)
    monkeypatch.setattr("services.clipboard.copy_text", copy_text)
    monkeypatch.setattr("services.clipboard.read_text", read_text)
    calls["clipboard"] = []
    return calls
