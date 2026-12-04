"""Doorbell webhook validation and the append-only alerts.jsonl log."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, field_validator

from services.paths import alerts_path, is_inside_work

_LOCK = threading.Lock()


class DoorbellPayload(BaseModel):
    """Payload posted by the Cloudflare Doorbell worker."""

    model_config = ConfigDict(extra="forbid")

    event: str
    url: str
    selector: str
    preview: str
    detected_at: str

    @field_validator("event")
    @classmethod
    def _event(cls, value: str) -> str:
        if value != "page_changed":
            raise ValueError("event must be page_changed")
        return value

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("url is required")
        if len(value) > 4_000:
            raise ValueError("url is too long")
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("url must be an http or https URL")
        return value

    @field_validator("selector", "preview")
    @classmethod
    def _text(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("must not be blank")
        if len(value) > 100_000:
            raise ValueError("value is too long")
        return value

    @field_validator("detected_at")
    @classmethod
    def _timestamp(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("detected_at is required")
        if len(value) > 100:
            raise ValueError("detected_at is too long")
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError("detected_at must be ISO-8601") from exc
        return value

    def record(self) -> dict[str, str]:
        return {
            "event": self.event,
            "url": self.url,
            "selector": self.selector,
            "preview": self.preview,
            "detected_at": self.detected_at,
        }


def append_alert(record: dict[str, str]) -> None:
    path = alerts_path()
    if is_inside_work(path):
        raise RuntimeError("alerts log resolved inside the work directory")
    if path.is_symlink():
        raise RuntimeError("alerts log is a symlink and will not be followed")
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    data = line.encode("utf-8")
    with _LOCK:
        with path.open("ab") as handle:
            handle.write(data)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass


def read_alerts() -> list[dict]:
    path = alerts_path()
    if path.is_symlink() or not path.is_file() or is_inside_work(path):
        return []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    items: list[dict] = []
    for index, line in enumerate(text.splitlines()):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        items.append(
            {
                "id": index,
                "event": str(obj.get("event", "")),
                "url": str(obj.get("url", "")),
                "selector": str(obj.get("selector", "")),
                "preview": str(obj.get("preview", "")),
                "detected_at": str(obj.get("detected_at", "")),
            }
        )
    items.reverse()
    return items


def alert_by_id(alert_id: int) -> dict:
    path = alerts_path()
    if path.is_symlink() or not path.is_file() or is_inside_work(path):
        raise FileNotFoundError(alert_id)
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise FileNotFoundError(alert_id) from exc
    if alert_id < 0 or alert_id >= len(lines):
        raise FileNotFoundError(alert_id)
    try:
        obj = json.loads(lines[alert_id])
    except json.JSONDecodeError as exc:
        raise FileNotFoundError(alert_id) from exc
    if not isinstance(obj, dict):
        raise FileNotFoundError(alert_id)
    return {
        "id": alert_id,
        "event": str(obj.get("event", "")),
        "url": str(obj.get("url", "")),
        "selector": str(obj.get("selector", "")),
        "preview": str(obj.get("preview", "")),
        "detected_at": str(obj.get("detected_at", "")),
    }
