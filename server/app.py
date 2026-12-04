"""FastAPI application. Every route stays on 127.0.0.1 and ignores ~/ai-ops/work."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, field_validator

from services import automate, clipboard
from services.alerts import DoorbellPayload, alert_by_id, append_alert, read_alerts
from services.bootstrapper import doorbell_script, ensure_directories, health_report, install_missing
from services.config import AUTO_APPROVE_MODES, CODE_TOOLS, LAUNCH_SCOPES, load_config, save_config_updates, validate_gemini_url
from services.files import (
    clean_processed_inbox,
    list_briefs,
    list_inbox,
    read_brief,
    read_preset,
    save_pasted_brief,
)
from services.guard import evaluate
from services.launcher import launch_for_route
from services.permissions import sync_claude_permissions
from services.projects import add_project, close_project, list_public, open_project, remove_project
from services.router import route_task
from services.runner import list_scripts, run_script
from services.studio import compile_prompt, gemini_intern_prompt, grok_delta_prompt
from services.watcher import DirectoryWatcher

LOGGER = logging.getLogger("aiops")
INDEX = Path(__file__).resolve().parent.parent / "static" / "index.html"


class CompileBody(BaseModel):
    goal: str
    why: str
    avoid: str
    done_list: list[str]
    batch: list[str] = Field(default_factory=list)
    source_brief: str = ""
    override: str | None = None
    handoff: bool = True


class GuardBody(BaseModel):
    text: str

    @field_validator("text")
    @classmethod
    def _limit(cls, value: str) -> str:
        if len(value) > 2_000_000:
            raise ValueError("text is too long")
        return value


class NamesBody(BaseModel):
    names: list[str] | None = None


class AlertBody(BaseModel):
    id: int = Field(ge=0)


class ScriptBody(BaseModel):
    name: str
    timeout: float = 120


class ProjectBody(BaseModel):
    name: str
    path: str
    lane: str | None = None


class SettingsBody(BaseModel):
    launch_on_route: bool
    launch_scope: str
    auto_approve: str
    gemini_url: str | None = None
    antigravity_path: str | None = None
    code_tool: str | None = None
    automate: bool | None = None
    grok_keystroke_paste: bool | None = None
    grok_app_name: str | None = None


class PasteBody(BaseModel):
    text: str = ""


def _call(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def create_app() -> FastAPI:
    watcher = DirectoryWatcher()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ensure_directories()
        try:
            watcher.start()
        except Exception:
            LOGGER.exception("folder watcher failed to start")
        app.state.watcher = watcher
        yield
        watcher.stop()

    app = FastAPI(
        title="AI-Ops Command Center",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(INDEX, media_type="text/html", headers={"Cache-Control": "no-store"})

    @app.get("/favicon.ico")
    def favicon() -> Response:
        return Response(status_code=204)

    @app.get("/api/health")
    def health(request: Request) -> dict:
        report = health_report()
        current = getattr(request.app.state, "watcher", None)
        report["watcher_running"] = bool(current and current.running)
        report["watcher_generation"] = current.snapshot() if current else 0
        return report

    @app.post("/api/bootstrap/install")
    def bootstrap_install() -> dict:
        outcome = install_missing()
        outcome["health"] = health_report()
        return outcome

    @app.get("/api/bootstrap/doorbell")
    def bootstrap_doorbell() -> dict:
        text = doorbell_script()
        return {"filename": "doorbell.js", "text": text, "guard": evaluate(text)}

    @app.post("/api/studio/compile")
    def studio_compile(body: CompileBody) -> dict:
        text = _call(
            compile_prompt,
            goal=body.goal,
            why=body.why,
            avoid=body.avoid,
            done_list=body.done_list,
            batch=body.batch,
            source_brief=body.source_brief,
        )
        return {"text": text, "guard": evaluate(text)}

    @app.post("/api/guard/check")
    def guard_check(body: GuardBody) -> dict:
        return evaluate(body.text)

    @app.get("/api/prompts/{filename}")
    def prompt_preset(filename: str) -> dict:
        text = _call(read_preset, filename)
        return {"filename": filename, "text": text, "guard": evaluate(text)}

    @app.get("/api/inbox")
    def inbox() -> dict:
        return {"files": list_inbox()}

    @app.get("/api/briefs")
    def briefs() -> dict:
        return {"files": list_briefs()}

    @app.get("/api/briefs/preview")
    def brief_preview(name: str) -> dict:
        text = _call(read_brief, name)
        return {"name": name, "text": text, "guard": evaluate(text)}

    @app.post("/api/inbox/gemini-prompt")
    def inbox_prompt(body: NamesBody) -> dict:
        text = _call(gemini_intern_prompt, body.names)
        return {"text": text, "guard": evaluate(text)}

    @app.post("/api/inbox/clean")
    def inbox_clean() -> dict:
        removed = clean_processed_inbox()
        return {"removed": removed, "files": list_inbox()}

    @app.post("/api/briefs/paste")
    def briefs_paste(body: PasteBody) -> dict:
        text = body.text if body.text.strip() else clipboard.read_text()
        return _call(save_pasted_brief, text)

    @app.post("/api/clipboard")
    def clipboard_copy(body: GuardBody) -> dict:
        guard = evaluate(body.text)
        if guard["block_copy"]:
            return {
                "ok": False,
                "detail": "Copy blocked because this prompt contains work data.",
                "guard": guard,
            }
        copied = clipboard.copy_text(body.text)
        copied["guard"] = guard
        return copied

    @app.get("/api/alerts")
    def alerts() -> dict:
        return {"alerts": read_alerts()}

    @app.post("/api/alerts/grok-prompt")
    def alert_prompt(body: AlertBody) -> dict:
        alert = _call(alert_by_id, body.id)
        text = grok_delta_prompt(alert)
        return {"text": text, "guard": evaluate(text)}

    @app.post("/webhook/doorbell")
    def doorbell(payload: DoorbellPayload) -> dict:
        record = payload.record()
        try:
            append_alert(record)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"status": "appended"}

    @app.get("/api/scripts")
    def scripts() -> dict:
        return {"scripts": list_scripts()}

    @app.post("/api/scripts/run")
    def scripts_run(body: ScriptBody) -> dict:
        return _call(run_script, body.name, body.timeout)

    @app.get("/api/projects")
    def projects() -> dict:
        try:
            return {"projects": list_public()}
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/projects")
    def project_add(body: ProjectBody) -> dict:
        project = _call(add_project, body.name, body.path, body.lane)
        return {"project": project, "projects": list_public()}

    @app.post("/api/projects/{project_id}/open")
    def project_open(project_id: str) -> dict:
        project = _call(open_project, project_id)
        return {"project": project, "projects": list_public()}

    @app.post("/api/projects/{project_id}/close")
    def project_close(project_id: str) -> dict:
        project = _call(close_project, project_id)
        return {"project": project, "projects": list_public()}

    @app.delete("/api/projects/{project_id}")
    def project_delete(project_id: str) -> dict:
        project = _call(remove_project, project_id)
        return {"project": project, "projects": list_public()}

    @app.post("/api/route")
    def route(body: CompileBody) -> dict:
        result = _call(
            route_task,
            goal=body.goal,
            why=body.why,
            avoid=body.avoid,
            done_list=body.done_list,
            batch=body.batch,
            source_brief=body.source_brief,
            override=body.override,
        )
        if not body.handoff:
            result["clipboard"] = {"ok": False, "detail": "Review the route, then send it."}
            result["automation"] = {"ran": False, "output": "", "detail": "Waiting for you to send this route."}
            result["launch"] = {"launched": False, "target": None, "url": None, "detail": result.get("reason", "")}
            return result
        prefs = load_config()
        if result["copy_allowed"]:
            result["clipboard"] = clipboard.copy_text(result["text"])
        else:
            result["clipboard"] = {
                "ok": False,
                "detail": "Copy blocked because this prompt contains work data.",
            }
        if prefs.get("automate", True):
            try:
                result["automation"] = automate.execute(
                    result["destination"],
                    result["text"],
                    result["open_projects"],
                    prefs,
                )
            except Exception as exc:
                result["automation"] = {"ran": False, "output": "", "detail": str(exc)}
        else:
            result["automation"] = {"ran": False, "output": "", "detail": "In-window run is off."}
        ran = bool(result["automation"].get("ran"))
        try:
            result["launch"] = launch_for_route(
                result["destination"],
                result["open_projects"],
                enabled=bool(prefs["launch_on_route"]) and not ran,
                scope=str(prefs["launch_scope"]),
                prompt=result["text"] if result["copy_allowed"] else "",
                gemini_url=str(prefs["gemini_url"]),
                antigravity_path=str(prefs["antigravity_path"]),
                grok_keystroke=bool(prefs["grok_keystroke_paste"]),
                grok_app_name=str(prefs["grok_app_name"]),
            )
        except Exception as exc:
            result["launch"] = {"launched": False, "target": None, "detail": str(exc), "prompt_file": None}
        return result

    @app.get("/api/settings")
    def settings_get() -> dict:
        current = load_config()
        return {
            "launch_on_route": current["launch_on_route"],
            "launch_scope": current["launch_scope"],
            "auto_approve": current["auto_approve"],
            "code_tool": current["code_tool"],
            "gemini_url": current["gemini_url"],
            "antigravity_path": current["antigravity_path"],
            "automate": current["automate"],
            "gemini_model": current["gemini_model"],
            "grok_app_name": current["grok_app_name"],
            "grok_keystroke_paste": current["grok_keystroke_paste"],
            "launch_scopes": list(LAUNCH_SCOPES),
            "auto_approve_modes": list(AUTO_APPROVE_MODES),
            "code_tools": list(CODE_TOOLS),
        }

    @app.post("/api/settings")
    def settings_set(body: SettingsBody) -> dict:
        if body.launch_scope not in LAUNCH_SCOPES:
            raise HTTPException(status_code=400, detail="Launch scope must be focused or all.")
        if body.auto_approve not in AUTO_APPROVE_MODES:
            raise HTTPException(status_code=400, detail="Auto-approve must be off, edits, or bypass.")
        updates = {
            "launch_on_route": body.launch_on_route,
            "launch_scope": body.launch_scope,
            "auto_approve": body.auto_approve,
        }
        if body.code_tool is not None:
            if body.code_tool not in CODE_TOOLS:
                raise HTTPException(status_code=400, detail="Code tool must be claude or antigravity.")
            updates["code_tool"] = body.code_tool
        if body.gemini_url is not None:
            try:
                updates["gemini_url"] = validate_gemini_url(body.gemini_url)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        if body.antigravity_path is not None:
            if "\x00" in body.antigravity_path or len(body.antigravity_path) > 500:
                raise HTTPException(status_code=400, detail="Antigravity path is not usable.")
            updates["antigravity_path"] = body.antigravity_path.strip()
        if body.automate is not None:
            updates["automate"] = body.automate
        if body.grok_keystroke_paste is not None:
            updates["grok_keystroke_paste"] = body.grok_keystroke_paste
        if body.grok_app_name is not None and body.grok_app_name.strip():
            updates["grok_app_name"] = body.grok_app_name.strip()
        outcome = sync_claude_permissions(body.auto_approve)
        if not outcome.get("ok"):
            raise HTTPException(status_code=409, detail=outcome.get("detail", "Could not update Claude settings."))
        try:
            saved = save_config_updates(updates)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "launch_on_route": saved["launch_on_route"],
            "launch_scope": saved["launch_scope"],
            "auto_approve": saved["auto_approve"],
            "code_tool": saved["code_tool"],
            "gemini_url": saved["gemini_url"],
            "antigravity_path": saved["antigravity_path"],
            "automate": saved["automate"],
            "grok_keystroke_paste": saved["grok_keystroke_paste"],
            "grok_app_name": saved["grok_app_name"],
            "permissions": outcome,
        }

    return app


app = create_app()
