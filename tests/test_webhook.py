from __future__ import annotations

import json
import threading

from services.alerts import append_alert
from services.bootstrapper import ensure_directories
from services.paths import alerts_path


PAYLOAD = {
    "event": "page_changed",
    "url": "https://example.com/pricing",
    "selector": "main",
    "preview": "Normalized text snippet...",
    "detected_at": "2026-12-04T02:45:00Z",
}


def test_webhook_appends_and_feed_updates(client, home):
    alerts = alerts_path()
    assert alerts.read_bytes() == b""
    first = client.post("/webhook/doorbell", json=PAYLOAD)
    assert first.status_code == 200
    second_body = dict(PAYLOAD, preview="second event", url="https://example.com/other")
    second = client.post("/webhook/doorbell", json=second_body)
    assert second.status_code == 200
    lines = alerts.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["preview"] == PAYLOAD["preview"]
    assert json.loads(lines[1])["url"] == "https://example.com/other"
    feed = client.get("/api/alerts").json()["alerts"]
    assert feed[0]["preview"] == "second event"
    assert feed[1]["preview"] == PAYLOAD["preview"]
    page = client.get("/")
    assert page.status_code == 200
    assert "alert-feed" in page.text
    assert "/api/alerts" in page.text


def test_webhook_rejects_invalid_payloads_without_appending(client):
    alerts = alerts_path()
    before = alerts.read_bytes()
    cases = [
        {},
        {"event": "other", "url": "https://example.com", "selector": "main", "preview": "x", "detected_at": "2026-12-04T02:45:00Z"},
        dict(PAYLOAD, url="not a url"),
        dict(PAYLOAD, detected_at="yesterday"),
        dict(PAYLOAD, extra="nope"),
        dict(PAYLOAD, preview="  "),
    ]
    for case in cases:
        response = client.post("/webhook/doorbell", json=case)
        assert response.status_code == 422
    response = client.post("/webhook/doorbell", content=b"not-json", headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert alerts.read_bytes() == before


def test_appends_are_serialized(home):
    ensure_directories()
    record = dict(PAYLOAD)

    def write(index: int) -> None:
        append_alert(dict(record, preview=f"item-{index}"))

    threads = [threading.Thread(target=write, args=(index,)) for index in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    lines = [json.loads(line) for line in alerts_path().read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 12
    assert {line["preview"] for line in lines} == {f"item-{index}" for index in range(12)}
