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


def decide(task_text: str, projects: list[dict] | None = None) -> dict:
    """Return the destination AI and the steps that produced it."""
    if projects is None:
        projects = list_public()
    open_projects = [project for project in projects if project.get("open")]
    work_open = [project for project in open_projects if project.get("lane") == "work"]
    personal_open = [project for project in open_projects if project.get("lane") == "personal"]
    mentioned = [
        project
        for project in projects
        if project.get("lane") == "work" and keyword_in_text(task_text, str(project.get("path", "")))
    ]
    leaks = evaluate(task_text)["leaks"]
    multi_file = any(phrase in task_text.casefold() for phrase in MULTI_FILE_PHRASES)
    steps = [
        (
            f"Checked {len(open_projects)} open project(s) in this window "
            f"({len(work_open)} work, {len(personal_open)} personal). "
            "Repository files were not read."
        )
    ]
    if work_open or mentioned or leaks:
        reasons: list[str] = []
        if work_open:
            names = ", ".join(project["name"] for project in work_open)
            reasons.append(f"work repository {names} is open")
        if mentioned:
            names = ", ".join(project["name"] for project in mentioned)
            reasons.append(f"the task names work repository {names}")
        if leaks:
            reasons.append("the task contains a work path")
        destination = code_destination(task_text)
        steps.append(
            f"Chosen AI: {LABELS[destination]} because " + " and ".join(reasons) + "."
        )
        steps.append("Gemini and Grok stay unused so work data is not copied into a personal prompt.")
        steps.append("The prompt is copied for that code tool. Repository files were not read.")
    elif multi_file:
        destination = code_destination(task_text)
        steps.append(f"Chosen AI: {LABELS[destination]} because the task is a multi-file edit.")
        steps.append("Document ingestion and Grok execution stay closed for this pass.")
        steps.append("The prompt is copied for that code tool. Repository files were not read.")
    else:
        ingest = _score(task_text, INGEST_TERMS)
        execute = _score(task_text, EXECUTE_TERMS)
        if "antigravity" in task_text.casefold():
            steps.append("Chosen AI: Google Antigravity because the task names it.")
            steps.append("Gemini and Grok stay unused for this pass. Repository files were not read.")
            steps.append("The prompt is copied for Antigravity.")
            destination = "antigravity"
        elif ingest > 0 and ingest >= execute:
            steps.append(
                "Chosen AI: Google AI Pro (Compression Intern) because the task is document or research ingestion."
            )
            steps.append("Claude and Grok stay unused for this pass. Attach the raw personal files in the Gem.")
            steps.append("Stay in this window. Copy one Gemini prompt. No other app window is opened.")
            destination = "gemini"
        else:
            steps.append(
                "Chosen AI: Personal Grok because the task is execution or synthesis, "
                "or it is not document ingestion."
            )
            steps.append("Claude and Gemini stay unused for this pass.")
            steps.append("Stay in this window. Copy one Grok prompt. No other app window is opened.")
            destination = "grok"
    blocked = [name for name in DESTINATIONS if name != destination]
    return {
        "destination": destination,
        "label": LABELS[destination],
        "steps": steps,
        "open_projects": open_projects,
        "blocked_destinations": blocked,
        "single_window": True,
    }


def _project_lines(projects: list[dict], destination: str) -> list[str]:
    if not projects:
        return ["- (No project is open. Routing used the task text only.)"]
    lines = []
    for project in projects:
        role = "primary" if project.get("focused") else "also open"
        if destination in CODE_DESTINATIONS or project.get("lane") != "work":
            lines.append(
                f"- {project['name']} [{project['lane']}, {role}] path: {project['path']}"
            )
        else:
            lines.append(f"- {project['name']} [{project['lane']}, {role}]")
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
) -> dict:
    compiled = compile_prompt(
        goal=goal,
        why=why,
        avoid=avoid,
        done_list=done_list,
        batch=batch,
        source_brief=source_brief,
    )
    task_text = "\n".join(
        [
            goal,
            why,
            avoid,
            *done_list,
            *(batch or []),
            source_brief,
        ]
    )
    projects = list_public()
    decision = decide(task_text, projects)
    text = render_routed_prompt(decision, compiled)
    work_paths = [project["path"] for project in projects if project.get("lane") == "work"]
    keywords = list(load_config()["work_leak_keywords"]) + work_paths
    guard = evaluate(text, keywords=keywords)
    personal_destination = decision["destination"] not in CODE_DESTINATIONS
    work_open = any(project.get("lane") == "work" for project in decision["open_projects"])
    copy_allowed = not (personal_destination and (guard["block_copy"] or work_open))
    return {
        "destination": decision["destination"],
        "label": decision["label"],
        "steps": decision["steps"],
        "blocked_destinations": decision["blocked_destinations"],
        "single_window": True,
        "open_projects": decision["open_projects"],
        "text": text,
        "guard": guard,
        "copy_allowed": copy_allowed,
        "needs_token_confirm": bool(guard["over_threshold"] and copy_allowed),
    }
