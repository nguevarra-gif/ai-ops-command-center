"""Pick one AI for a task and build a single prompt.

The desk is the only window. Work repositories, work paths, and multi-file
edits go to the configured code tool: Employer Claude or Google Antigravity.
Heavy documents go to the Gemini Compression Intern. Execution and synthesis
go to personal Grok. Repository files are never read, and a work task is
never packaged for Gemini or Grok.
"""

from __future__ import annotations

from services.config import load_config
from services.guard import evaluate, keyword_in_text
from services.projects import list_public
from services.studio import compile_prompt

INGEST_TERMS = (
    "pdf",
    "transcript",
    "research",
    "whitepaper",
    "ingest",
    "compress",
    "summarize",
    "summary",
    "deep research",
    "paper",
    "csv",
    "literature",
)
EXECUTE_TERMS = (
    "implement",
    "refactor",
    "fix",
    "bug",
    "script",
    "execute",
    "patch",
    "synthesize",
    "synthesis",
    "delta",
    "webhook",
    "edit",
    "function",
    "endpoint",
    "code",
    "build",
)
MULTI_FILE_PHRASES = ("multi-file", "multiple files", "multifile")
STRONG_CODE = (
    "repository",
    "codebase",
    "multi-file",
    "multiple files",
    "refactor",
    "flutter",
    "widget",
    "endpoint",
    "pull request",
    "compile error",
)
REPEATABLE = (
    "every time",
    "each time",
    "whenever",
    "every day",
    "over and over",
    "repeatable",
    "zero-ai",
)

LABELS = {
    "claude": "Employer Claude",
    "antigravity": "Google Antigravity",
    "gemini": "Google AI Pro (Compression Intern)",
    "grok": "Personal Grok",
}
DESTINATIONS = ("claude", "antigravity", "gemini", "grok")
CODE_DESTINATIONS = {"claude", "antigravity"}


def _score(text: str, terms: tuple[str, ...]) -> int:
    folded = text.casefold()
    return sum(1 for term in terms if term in folded)


def code_destination(task_text: str) -> str:
    """Claude or Antigravity. Antigravity wins when named, or when settings say so."""
    if "antigravity" in task_text.casefold():
        return "antigravity"
    if load_config()["code_tool"] == "antigravity":
        return "antigravity"
    return "claude"


def task_mentions_code(task_text: str) -> bool:
    folded = task_text.casefold()
    if any(phrase in folded for phrase in MULTI_FILE_PHRASES):
        return True
    if any(phrase in folded for phrase in STRONG_CODE):
        return True
    return bool(re_search_repo(folded))


def re_search_repo(folded: str) -> bool:
    return " repo " in f" {folded} " or folded.startswith("repo ")


def task_is_repeatable(task_text: str) -> bool:
    folded = task_text.casefold()
    return any(phrase in folded for phrase in REPEATABLE)


def work_is_bound(task_text: str, projects: list[dict]) -> bool:
    """True when this task must stay on the employer code tool."""
    work_open = [project for project in projects if project.get("open") and project.get("lane") == "work"]
    mentioned = [
        project
        for project in projects
        if project.get("lane") == "work" and keyword_in_text(task_text, str(project.get("path", "")))
    ]
    leaks = evaluate(task_text)["leaks"]
    if leaks or mentioned:
        return True
    return bool(work_open) and task_mentions_code(task_text)


def decide(task_text: str, projects: list[dict] | None = None, *, heavy: bool = False) -> dict:
    """Pick the cheapest adequate route. A work task never leaves the code tool."""
    if projects is None:
        projects = list_public()
    open_projects = [project for project in projects if project.get("open")]
    work_open = [project for project in open_projects if project.get("lane") == "work"]
    bound = work_is_bound(task_text, projects)
    ingest = _score(task_text, INGEST_TERMS)
    steps = [
        (
            f"Checked {len(open_projects)} open project(s). "
            "Repository files were not read."
        )
    ]
    downstream = None
    if bound or (task_mentions_code(task_text) and open_projects and not task_is_repeatable(task_text) and "script" not in task_text.casefold()):
        destination = code_destination(task_text)
        if bound:
            reason = "this task touches a work repository, so only the employer code tool can take it"
        else:
            reason = "this is a repository edit, so the code tool is cheaper than pasting the repo into chat"
        steps.append(f"Chosen AI: {LABELS[destination]} because {reason}.")
        steps.append("Gemini and Grok do not receive work paths or work files.")
    elif task_is_repeatable(task_text):
        destination = "script"
        reason = "this repeats, so a zero-AI Python script in personal/scripts spends no tokens"
        steps.append(f"Chosen route: local script because {reason}.")
        steps.append("No model is called.")
    elif heavy or ingest > 0:
        destination = "gemini"
        downstream = "grok"
        reason = "the raw input is heavy, so Gemini compresses it to a brief under 400 words before Grok sees anything"
        steps.append(f"Chosen AI: {LABELS[destination]} because {reason}.")
        steps.append("Downstream gets the brief, not the raw file or the long text.")
    else:
        destination = "grok"
        reason = "this is a short general ask, so Grok Build is the cheap route"
        steps.append(f"Chosen AI: {LABELS[destination]} because {reason}.")
        if work_open:
            steps.append("The open work repository stays out of this prompt.")
    if destination == "script":
        blocked = list(DESTINATIONS)
        label = "Zero-AI script"
    else:
        blocked = [name for name in DESTINATIONS if name != destination]
        label = LABELS[destination]
    return {
        "destination": destination,
        "label": label,
        "reason": reason,
        "steps": steps,
        "open_projects": open_projects,
        "blocked_destinations": blocked,
        "downstream": downstream,
        "work_bound": bound,
        "single_window": True,
    }


def _visible_projects(projects: list[dict], destination: str) -> list[dict]:
    if destination in CODE_DESTINATIONS or destination == "script":
        return projects
    return [project for project in projects if project.get("lane") != "work"]


def _project_lines(projects: list[dict], destination: str) -> list[str]:
    visible = _visible_projects(projects, destination)
    if not visible:
        return ["- (No personal project is included. Work paths stay out of this prompt.)"]
    lines = []
    for project in visible:
        role = "primary" if project.get("focused") else "also open"
        lines.append(f"- {project['name']} [{project['lane']}, {role}] path: {project['path']}")
    return lines


def render_routed_prompt(decision: dict, compiled: str) -> str:
    projects = decision["open_projects"]
    header = [
        "# ROUTE",
        f"Destination: {decision['label']}",
        "Process:",
    ]
    header.extend(f"{index}. {step}" for index, step in enumerate(decision["steps"], start=1))
    header.extend(
        [
            "",
            "# OPEN PROJECTS",
            "These repositories are open in the command center. Their files were not read.",
            *(_project_lines(projects, decision["destination"])),
            "",
            compiled.rstrip(),
            "",
        ]
    )
    return "\n".join(header)


def route_task(
    *,
    goal: str,
    why: str,
    avoid: str,
    done_list: list[str],
    batch: list[str] | None = None,
    source_brief: str = "",
    override: str | None = None,
) -> dict:
    from services.files import list_inbox
    from services.minimize import minimize_fields

    raw_text = "\n".join([goal, why, avoid, *done_list, *(batch or []), source_brief])
    raw_tokens = estimate_tokens_safe(raw_text)
    trimmed = minimize_fields(
        goal=goal,
        why=why,
        avoid=avoid,
        done_list=done_list,
        batch=batch,
        source_brief=source_brief,
    )
    task_text = "\n".join(
        [trimmed["goal"], trimmed["why"], trimmed["avoid"], *trimmed["done_list"], *trimmed["batch"], trimmed["source_brief"]]
    )
    projects = list_public()
    inbox_heavy = any(item.get("estimated_tokens", 0) > 2000 or str(item.get("name", "")).casefold().endswith(".pdf") for item in list_inbox())
    heavy = raw_tokens > float(load_config()["token_warning_threshold"]) or inbox_heavy
    decision = decide(task_text, projects, heavy=heavy)
    override_rejected = False
    if override in DESTINATIONS and override != decision["destination"]:
        if decision["work_bound"] and override not in CODE_DESTINATIONS:
            override_rejected = True
        else:
            decision = dict(decision)
            decision["destination"] = override
            decision["label"] = LABELS[override]
            decision["reason"] = "you chose this route"
            decision["downstream"] = "grok" if override == "gemini" else None
            decision["blocked_destinations"] = [name for name in DESTINATIONS if name != override]
    compiled = compile_prompt(
        goal=trimmed["goal"] or goal,
        why=trimmed["why"] or why,
        avoid=trimmed["avoid"] or avoid,
        done_list=trimmed["done_list"] or done_list,
        batch=trimmed["batch"],
        source_brief=trimmed["source_brief"],
    )
    if decision["destination"] == "gemini":
        compiled = (
            "Compress this into a Markdown brief under 400 words. "
            "Do not ask a follow-up. The next step receives only that brief.\n\n" + compiled
        )
    if decision["destination"] == "script":
        compiled = (
            "Do not call a model. Save a zero-AI Python script in ~/ai-ops/personal/scripts "
            "for this repeatable task.\n\n" + compiled
        )
    text = render_routed_prompt(decision, compiled)
    work_paths = [project["path"] for project in projects if project.get("lane") == "work"]
    keywords = list(load_config()["work_leak_keywords"]) + work_paths
    guard = evaluate(text, keywords=keywords)
    personal_destination = decision["destination"] not in CODE_DESTINATIONS and decision["destination"] != "script"
    copy_allowed = not (personal_destination and guard["block_copy"])
    if override_rejected:
        copy_allowed = decision["destination"] in CODE_DESTINATIONS
    return {
        "destination": decision["destination"],
        "label": decision["label"],
        "reason": decision["reason"],
        "steps": decision["steps"],
        "blocked_destinations": decision["blocked_destinations"],
        "downstream": decision.get("downstream"),
        "work_bound": decision["work_bound"],
        "override_rejected": override_rejected,
        "single_window": True,
        "open_projects": _visible_projects(decision["open_projects"], decision["destination"]),
        "text": text,
        "guard": guard,
        "copy_allowed": copy_allowed,
        "needs_token_confirm": bool(guard["over_threshold"] and copy_allowed),
        "tokens_before": trimmed["tokens_before"],
        "estimated_tokens": guard["estimated_tokens"],
        "tokens_saved": trimmed["tokens_saved"],
        "offer_compression": bool(heavy and decision["destination"] == "gemini"),
    }


def estimate_tokens_safe(text: str) -> float:
    from services.guard import estimate_tokens

    return estimate_tokens(text)
