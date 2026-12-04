from __future__ import annotations

from urllib.parse import unquote

from services.grok_handoff import DEEPLINK_LIMIT, deliver_grok, grok_deeplink


def test_grok_deeplink_prefills_and_rejects_work_text():
    link = grok_deeplink("implement the script and fix the bug")
    assert link is not None
    assert link.startswith("cursor://anysphere.cursor-deeplink/prompt?text=")
    assert "implement the script and fix the bug" in unquote(link)
    assert grok_deeplink("see ~/ai-ops/work/secret.py") is None
    assert grok_deeplink("x" * 12000) is None
    assert len("cursor://anysphere.cursor-deeplink/prompt?text=" + "x" * 12000) > DEEPLINK_LIMIT


def test_long_prompt_uses_clipboard_unless_mac_paste_is_enabled(monkeypatch):
    opened = []
    monkeypatch.setattr("services.grok_handoff.open_url", lambda url: opened.append(url))
    monkeypatch.setattr("services.grok_handoff.sys.platform", "darwin")
    result = deliver_grok("y" * 12000, keystroke=False, app_name="Grok Build")
    assert result["mechanism"] == "clipboard"
    assert result["url"] is None
    assert opened == []

    commands = []

    def run(command, **kwargs):
        commands.append(command)

        class Completed:
            returncode = 0

        return Completed()

    monkeypatch.setattr("services.grok_handoff.subprocess.run", run)
    pasted = deliver_grok("y" * 12000, keystroke=True, app_name="Grok Build")
    assert pasted["mechanism"] == "keystroke"
    assert pasted["url"] is None
    flat = " ".join(commands[0])
    assert "osascript" in flat
    assert "Grok Build" in flat
    assert 'keystroke "v"' in flat


def test_route_sends_grok_a_deeplink_not_an_api_call(client, home, block_external_apps, monkeypatch):
    def explode(*args, **kwargs):
        raise AssertionError("API was called")

    monkeypatch.setattr("services.automate._post_json", explode)
    notes = home / "notes"
    notes.mkdir()
    client.post("/api/projects", json={"name": "Notes", "path": str(notes), "lane": "personal"})
    routed = client.post(
        "/api/route",
        json={
            "goal": "implement the script and fix the bug",
            "why": "Personal execution.",
            "avoid": "Do not read work files.",
            "done_list": ["Prompt is prefilled", "No API key is used", "Work text stays out"],
            "batch": [],
        },
    ).json()
    assert routed["destination"] == "grok"
    assert routed["automation"]["ran"] is False
    assert routed["launch"]["mechanism"] == "deeplink"
    assert "ai-ops/work" not in unquote(routed["launch"]["url"])
    assert block_external_apps["browser"] == [routed["launch"]["url"]]
