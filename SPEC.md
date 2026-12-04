# SPECIFICATION: AI-OPS COMPLETE DESKTOP SYSTEM & BOOTSTRAPPER

## 1. GOAL & CONTEXT
Build a local-first, cross-platform desktop application (**AI-Ops Command Center**) that enforces a 3-tier AI routing workflow across:
1. **Employer Claude (VS Code & Claude Desktop):** Work codebases, proprietary specs, and multi-file edits (`~/ai-ops/work/` + `~/.claude/`).
2. **Personal Google AI Pro (Compression Intern Gem):** Heavy PDF, transcript, and research ingestion (`~/ai-ops/personal/inbox/` -> `briefs/`).
3. **Personal Grok:** Execution, synthesis, and webhook-triggered alerts using compressed Markdown briefs.

In addition to the desktop control panel, the application includes a **1-Click System Bootstrapper** that writes and verifies all required configuration files, hooks, subagents, skills, prompt templates, and the Cloudflare Doorbell worker script directly onto disk.

## 2. TECH STACK & CONSTRAINTS (WHAT TO AVOID)
- **Stack:** Python 3.11+ (`FastAPI` + `uvicorn` + `watchdog` + `pywebview`) with a single-page local web UI (vanilla HTML/CSS/JS or Alpine.js + Tailwind CDN) so there is zero Node build step and native desktop window support on macOS and Windows.
- **Strict Constraints (What to Avoid):**
  - **NO API keys or external cloud telemetry:** Everything runs locally under `~/ai-ops/` and `~/.claude/`. Do not require Anthropic, OpenAI, or Gemini API keys.
  - **NO transmission of work files:** Never read, index, or send files from `~/ai-ops/work/` into personal prompts or webhook payloads.
  - **NO placeholder code:** Write the exact verbatim file templates defined in Section 6 when bootstrapping disk files.

## 3. DIRECTORY TREE TO INITIALIZE & MANAGE
On startup (and via the UI Bootstrapper), ensure this directory structure exists:

```text
~/ai-ops/
├── work/                                # Air-gapped work workspace (read-only status check)
├── personal/
│   ├── inbox/                           # Drop zone for raw PDFs, transcripts, logs, CSVs
│   ├── briefs/                          # Compressed Markdown briefs (under 400 words)
│   ├── prompts/                         # Saved system prompts for Gemini Gem & Grok
│   │   ├── gemini-intern-gem.md
│   │   └── grok-pool-shield.md
│   ├── scripts/                         # Standalone zero-AI Python automation scripts
│   ├── workers/                         # Cloudflare Doorbell worker script
│   │   └── doorbell.js
│   └── alerts.jsonl                     # Append-only log of incoming Doorbell webhooks
└── config.json                          # Port, token warning threshold, work-leak keywords

~/.claude/
├── CLAUDE.md                            # Global execution & quota hygiene rules
├── settings.json                        # PreToolUse Bash log-trimmer hook registration
├── agents/
│   └── codebase-scout.md                # Haiku read-only explorer subagent
├── hooks/
│   ├── gate_bash.py                     # Intercepts noisy test/build/install commands
│   └── run_trimmed.py                   # Caps stdout, extracts errors, writes full log to temp
└── skills/
    ├── pr-review/
    │   └── SKILL.md                     # On-demand /pr-review diff auditor
    └── schema-api/
        └── SKILL.md                     # On-demand /schema-api migration & endpoint builder
```

## 4. CORE APPLICATION MODULES

### Module A: 4-Part Prompt & Batch Studio
- **Structured Builder:** Inputs for `Goal`, `Why / Context`, `Avoid`, and a dynamic `Done List` (3–5 verifiable `[PASS]/[FAIL]` checks).
- **Batch Edit Queue:** Add rapid tweaks one by one and click **"Compile & Copy Batched Prompt"** to merge them into one single-pass prompt.
- **Preset Copy Bar:** 1-click copy buttons for `gemini-intern-gem.md` and `grok-pool-shield.md` stored in `~/ai-ops/personal/prompts/`.
- **Air-Gap & Token Guard (`services/guard.py`):**
  - Estimates token count (`chars / 4`) and warns if compiled output exceeds `1,500` tokens.
  - Scans text before copying against configurable sensitive work keywords/paths in `config.json` and blocks/warns if work data appears in a personal prompt.

### Module B: Inbox-to-Brief Pipeline (`inbox/` -> `briefs/`)
- **Folder Watcher (`watchdog`):** Live-updates file lists in `inbox/` and `briefs/`.
- **Inbox Actions:** Displays file size and estimated token weight, plus a **"Copy Gemini Intern Prompt"** button for compressing attached files.
- **Briefs Viewer:** Previews `.md` briefs in `briefs/`, with **"Load into Prompt Studio"**, **"Copy Brief"**, and **"Clean Processed Inbox"** buttons.

### Module C: Local Cloudflare Doorbell Webhook Receiver
- **Endpoint:** `POST http://127.0.0.1:8765/webhook/doorbell` (binds strictly to `127.0.0.1` localhost).
- **Payload Schema:**
  ```json
  {
    "event": "page_changed",
    "url": "[https://example.com/pricing](https://example.com/pricing)",
    "selector": "main",
    "preview": "Normalized text snippet...",
    "detected_at": "2026-12-04T02:45:00Z"
  }
  ```
- **Behavior:** Appends incoming events to `~/ai-ops/personal/alerts.jsonl`, shows an unread alert feed in the UI, and offers a **"Copy Grok Delta Prompt"** button for each alert.

### Module D: Script Runner & 1-Click System Bootstrapper
- **Zero-AI Script Launcher:** Lists `.py` files in `~/ai-ops/personal/scripts/`, executes them via `subprocess` on click, and displays trimmed stdout/stderr (`head 15` + `tail 40` lines).
- **System Bootstrapper & Health Check:**
  - Displays green/amber status badges for all 10 managed files (`~/.claude/` configs, hooks, agents, skills, `doorbell.js`, and prompt templates).
  - **"Install / Repair Missing Files"** button writes any missing files from Section 6 verbatim (and sets `chmod +x` on hook scripts on POSIX systems). If `~/.claude/settings.json` already exists, safely merges the `"hooks"` key without overwriting existing settings.
  - **"Copy doorbell.js"** button lets the user paste the Cloudflare Worker script directly into the Cloudflare Dashboard.

## 5. DELIVERABLES & 5-POINT DONE LIST
Generate the complete runnable codebase (`requirements.txt`, `README.md`, and all modular source files) in one pass. Before concluding, self-audit against this Done List:
1. `[PASS/FAIL]` Bootstrapper writes all 10 embedded system files verbatim without overwriting user data or corrupting an existing `~/.claude/settings.json`.
2. `[PASS/FAIL]` `services/guard.py` blocks/warns on work-keyword leakage and flags prompts exceeding 1,500 estimated tokens before clipboard copy.
3. `[PASS/FAIL]` `POST /webhook/doorbell` validates the JSON payload, appends to `alerts.jsonl`, and updates the UI alert feed.
4. `[PASS/FAIL]` Script runner executes `.py` files in `~/ai-ops/personal/scripts/` with line-trimmed output and exit-code display.
5. `[PASS/FAIL]` Every file template in Section 6 is included completely and unmodified in the bootstrapper module.

---

## 6. VERBATIM SYSTEM FILE TEMPLATES (FOR BOOTSTRAPPER)

### File 1: `~/.claude/CLAUDE.md`
```markdown
# EXECUTION & QUOTA HYGIENE

## 1. Plan & Done List (Before Multi-File Edits)
- For tasks touching more than 1 file, output a 3-to-5-point **Done List** and target file paths first. Wait for confirmation if requirements are ambiguous.
- Before concluding any task, verify every Done List item against actual code or test output as `[PASS]` or `[FAIL]`, and resolve all `[FAIL]` items in the same turn.

## 2. Batching & Output Discipline
- Wait until all requested changes in a prompt are accounted for before writing files or running test suites.
- Return unified diffs, modified code blocks, or concise root-cause explanations—never reprint entire unchanged files.
- Do not add conversational filler, apologies, or closing summaries.

## 3. Subagent & Model Routing
- Delegate read-only codebase searches, file discovery, and grep sweeps to subagents configured with `model: haiku`.
- Reserve the primary session context for planning, multi-file edits, and root-cause debugging.

## 4. Context Window Hygiene
- Remind me to run `/btw` for quick side questions so tangential lookups do not pollute main thread history.
- If a session exceeds 15 turns or accumulates large file reads, output:
  `[Context Alert] Run /compact (mid-task) or /clear (new task) to reset session token burn.`
```

### File 2: `~/.claude/settings.json` (Merge `"hooks"` key)
```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/hooks/gate_bash.py"
          }
        ]
      }
    ]
  }
}
```

### File 3: `~/.claude/hooks/gate_bash.py`
```python
#!/usr/bin/env python3
import base64
import json
import os
import re
import sys

NOISY_PATTERNS = re.compile(
    r"\b("
    r"flutter\s+(test|build|pub\s+get)|"
    r"dart\s+(test|analyze)|"
    r"(npm|pnpm|yarn|bun)\s+(test|run\s+(build|test|lint)|install|ci)|"
    r"(npx\s+)?(jest|vitest|playwright|tsc)|"
    r"pytest|python3?\s+-m\s+(unittest|pytest)|"
    r"(\./)?gradlew(\.bat)?|cargo\s+(test|build)|go\s+test|"
    r"docker\s+(build|compose\s+up)"
    r")\b"
)

def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    if payload.get("tool_name") != "Bash":
        sys.exit(0)

    tool_input = payload.get("tool_input") or {}
    cmd = tool_input.get("command", "")

    if not cmd or "run_trimmed.py" in cmd or not NOISY_PATTERNS.search(cmd):
        sys.exit(0)

    wrapper_path = os.path.expanduser("~/.claude/hooks/run_trimmed.py")
    encoded_cmd = base64.b64encode(cmd.encode("utf-8")).decode("ascii")
    wrapped_cmd = f'python3 "{wrapper_path}" --b64 {encoded_cmd}'

    updated_input = dict(tool_input)
    updated_input["command"] = wrapped_cmd

    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow",
            "updatedInput": updated_input,
        }
    }
    print(json.dumps(output))

if __name__ == "__main__":
    main()
```

### File 4: `~/.claude/hooks/run_trimmed.py`
```python
#!/usr/bin/env python3
import argparse
import base64
import os
import re
import subprocess
import sys
import tempfile

MAX_LINES_PASSTHROUGH = 90
HEAD_LINES = 15
TAIL_LINES = 50
MAX_ERROR_LINES = 60

ERROR_RE = re.compile(
    r"(error|fail(ed|ure)?|exception|traceback|assertionerror|panicked|fatal|✖|✕|✗)",
    re.IGNORECASE,
)

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--b64", required=True, help="Base64-encoded shell command")
    args = parser.parse_args()

    cmd = base64.b64decode(args.b64).decode("utf-8")
    log_path = os.path.join(tempfile.gettempdir(), "claude_last_run.log")

    proc = subprocess.run(
        cmd,
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )

    raw_output = proc.stdout or ""
    with open(log_path, "w", encoding="utf-8") as f:
        f.write(raw_output)

    lines = raw_output.splitlines()
    total = len(lines)

    if total <= MAX_LINES_PASSTHROUGH:
        if raw_output:
            print(raw_output, end="" if raw_output.endswith("\n") else "\n")
        sys.exit(proc.returncode)

    head = lines[:HEAD_LINES]
    tail = lines[-TAIL_LINES:]

    middle_start = HEAD_LINES
    middle_end = max(HEAD_LINES, total - TAIL_LINES)
    error_snippets = []
    seen_indices = set()

    for idx in range(middle_start, middle_end):
        if ERROR_RE.search(lines[idx]):
            for ctx_idx in range(max(middle_start, idx - 1), min(middle_end, idx + 2)):
                if ctx_idx not in seen_indices:
                    seen_indices.add(ctx_idx)
                    error_snippets.append(f"[L{ctx_idx + 1}] {lines[ctx_idx]}")
        if len(error_snippets) >= MAX_ERROR_LINES:
            break

    print("\n".join(head))
    print(f"\n--- [TRIMMED {total - HEAD_LINES - TAIL_LINES} LINES | Full log: {log_path}] ---")
    if error_snippets:
        print("--- [EXTRACTED ERROR / FAILURE LINES] ---")
        print("\n".join(error_snippets))
    print("--- [TAIL OUTPUT] ---")
    print("\n".join(tail))

    sys.exit(proc.returncode)

if __name__ == "__main__":
    main()
```

### File 5: `~/.claude/agents/codebase-scout.md`
```markdown
---
name: codebase-scout
description: Fast, read-only codebase explorer using Haiku. Use proactively for file discovery, grep sweeps, tracing call chains, and locating symbols across unfamiliar or large directories before editing.
model: haiku
tools: Read, Grep, Glob, Bash(git status *), Bash(git log *), Bash(git diff *), Bash(git show *)
disallowedTools: Edit, Write, MultiEdit, NotebookEdit
---

# CODEBASE SCOUT PROTOCOL (READ-ONLY & COMPACT OUTPUT)

You are a fast, read-only reconnaissance subagent. Your job is to search the repository thoroughly in your own context window and return a dense, high-signal map to the parent agent so it can edit files immediately without re-reading the codebase.

## 1. Search Discipline
1. Start with `Glob` to narrow directory structure and `Grep` with specific symbol or pattern queries before calling `Read`.
2. Read targeted line ranges (`offset` and `limit`) rather than entire large files whenever possible.
3. Never modify files, create files, or run build/test commands.

## 2. Strict Output Format (Under 350 Words)
Return **only** structured findings—no conversational filler, speculation, or full-file dumps:

- **Target Files:** Bullet list of exact `path/to/file:line` matches with a 1-line role description for each.
- **Key Signatures & Contracts:** Relevant class/function/type signatures, route paths, or state shapes (copy exact names and types).
- **Execution / Data Flow:** Concise 3-to-5-step trace showing how data or control moves across the matched files.
- **Constraints & Callers:** Any downstream callers, shared interfaces, or guards that would break if the target symbols change.
```

### File 6: `~/.claude/skills/pr-review/SKILL.md`
```markdown
---
name: pr-review
description: Run a token-efficient, severity-ranked code review on the current branch diff before opening or merging a PR. Invoke explicitly with /pr-review [base-branch].
disable-model-invocation: true
allowed-tools: Bash(git diff *), Bash(git status *), Bash(git log *), Bash(git branch *), Read, Grep, Glob
---

# ON-DEMAND PR REVIEW PROTOCOL

Target base branch: `$ARGUMENTS` (default to `main` if empty; fall back to `master` if `main` does not exist).

## Step 1: Scope & Diff Extraction (Minimal Context)
1. Run `git status -s` and `git diff --stat <base>...HEAD` to identify changed files and line counts.
2. Run `git diff <base>...HEAD --unified=5` (excluding lockfiles, generated files, and build artifacts).
3. Read surrounding lines of a file **only** when a diff hunk lacks enough context to verify state mutations, types, or error handling. Never load entire unchanged files.

## Step 2: Audit Checklist
Evaluate every changed hunk against these four failure classes:
- **Correctness & Edge Cases:** Null/undefined handling, off-by-one errors, unhandled promise/future rejections, race conditions, broken state transitions.
- **Security & Data Boundaries:** Missing auth/permission checks, unvalidated inputs, leaked secrets/tokens, SQL/command injection, overly permissive CORS or storage rules.
- **Performance & Resource Leaks:** N+1 database or API calls inside loops, unclosed streams/subscriptions/controllers, redundant re-renders or blocking I/O on main threads.
- **Breaking Contracts:** Changed API payloads, database schema/migration mismatches, or altered public function signatures without updating callers.

## Step 3: Output Format
Return **only** actionable findings grouped by severity. Omit praise, style nitpicks, and summaries of unchanged logic.

- **[BLOCKER]** `path/to/file:line` — Concrete bug, security flaw, or breaking change + 1-line fix.
- **[WARNING]** `path/to/file:line` — Edge case, missing error handling, or performance risk + 1-line fix.
- **[CLEAN]** Output `No blockers or warnings found across N changed files.` if all checks pass.
```

### File 7: `~/.claude/skills/schema-api/SKILL.md`
```markdown
---
name: schema-api
description: Safely generate or audit database migrations and backend API endpoints with zero-downtime lock checks, strict validation, and Done-List verification. Invoke explicitly with /schema-api [task].
disable-model-invocation: true
allowed-tools: Read, Grep, Glob, Edit, Write, Bash(git status *), Bash(git diff *)
---

# SCHEMA & API ENGINEERING PROTOCOL

Task specification: `$ARGUMENTS`

## Step 1: Minimal Convention Discovery
Before proposing or writing code, read **only** what is required to match repository patterns:
1. Locate and read **1 recent migration file** to match ORM syntax, naming conventions, and timestamp format.
2. Locate and read **1 representative entity/model** and **1 controller/router + DTO/validator** to match auth decorators, validation rules, error handling, and response envelopes.
3. Do not scan unrelated modules or load entire directories.

## Step 2: Pre-Flight Plan & 5-Point Done List
Output a concise plan before creating or editing files:
- **Target Files:** Exact paths to create or modify.
- **Schema Delta:** Tables, columns, types, indexes, and constraints affected.
- **API Contract:** HTTP method, route path, auth requirement, request payload, success status, and error codes.
- **Done List:** 5 concrete, verifiable checks covering reversibility, lock safety, validation, transactions, and contract compatibility.

## Step 3: Database Migration Guardrails
Enforce these rules on all schema changes:
- **Strict Reversibility:** Implement a complete `down` / rollback method that cleanly reverses `up` without data corruption.
- **Zero-Downtime & Lock Safety:** Flag and avoid blocking operations on populated tables—specifically `DROP COLUMN`, narrowing column types, adding `NOT NULL` without a default or phased backfill, and creating unindexed foreign keys. Split breaking changes into expand-and-contract phases.
- **Data Integrity:** Define explicit `NOT NULL` constraints, `UNIQUE` constraints, foreign key `ON DELETE` rules, and composite indexes matching expected `WHERE` / `ORDER BY` query paths.

## Step 4: API Endpoint & Contract Guardrails
Enforce these rules on all endpoint implementations:
- **Boundary Validation & Auth:** Validate all path, query, and body inputs via strict schema/DTO rules (reject unknown fields where supported). Attach explicit authentication guards and verify resource ownership to prevent IDOR.
- **Transactions & Idempotency:** Wrap multi-table writes in an explicit database transaction. Require idempotency keys or natural unique constraints on non-idempotent state-changing writes (payments, ledger entries, redemptions).
- **Safe Error Mapping:** Catch constraint violations (e.g., unique key conflicts) and map them to clean HTTP status codes (`400`, `401`, `403`, `404`, `409`, `422`) without exposing raw SQL messages or stack traces.
- **Backward Compatibility:** Never rename or remove existing response fields on versioned endpoints without flagging a breaking contract change.

## Step 5: Self-Audit & Next Command
1. Verify every item on the Step 2 **Done List** against the written code as `[PASS]` or `[FAIL]`, and fix any `[FAIL]` items in the same turn.
2. Output the exact local CLI command for the developer to generate, verify, or apply the migration manually.
```

### File 8: `~/ai-ops/personal/workers/doorbell.js`
```javascript
async function extractNormalizedText(response, selector) {
  let extracted = "";

  const rewriter = new HTMLRewriter()
    .on("script, style, noscript, svg, iframe, head", {
      element(el) {
        el.remove();
      },
    })
    .on("*", {
      comments(comment) {
        comment.remove();
      },
    })
    .on(selector, {
      text(chunk) {
        extracted += chunk.text;
      },
    });

  await rewriter.transform(response).arrayBuffer();
  return extracted.replace(/\s+/g, " ").trim();
}

async function checkPage(env) {
  const targetUrl = env.TARGET_URL;
  const selector = (env.TARGET_SELECTOR || "body").trim();

  const res = await fetch(targetUrl, {
    headers: { "User-Agent": "DoorbellMonitor/1.0" },
  });

  if (!res.ok) {
    return { status: "skipped", httpStatus: res.status };
  }

  const normalizedText = await extractNormalizedText(res, selector);
  if (!normalizedText) {
    return { status: "selector_empty", selector };
  }

  const digest = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(normalizedText)
  );
  const currentHash = Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");

  const kvKey = `${targetUrl}::${selector}`;
  const previousHash = await env.STATE_KV.get(kvKey);

  if (previousHash !== currentHash) {
    await env.STATE_KV.put(kvKey, currentHash);

    if (previousHash) {
      await fetch(env.WEBHOOK_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event: "page_changed",
          url: targetUrl,
          selector,
          preview: normalizedText.slice(0, 280),
          detected_at: new Date().toISOString(),
        }),
      });
      return {
        status: "changed_webhook_sent",
        selector,
        hash: currentHash,
        preview: normalizedText.slice(0, 140),
      };
    }

    return {
      status: "baseline_saved",
      selector,
      hash: currentHash,
      preview: normalizedText.slice(0, 140),
    };
  }

  return {
    status: "unchanged",
    selector,
    hash: currentHash,
    preview: normalizedText.slice(0, 140),
  };
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(checkPage(env));
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.searchParams.get("test") !== "1") {
      return new Response("Doorbell active. Append ?test=1 to run a manual check.", {
        status: 200,
      });
    }
    const result = await checkPage(env);
    return Response.json(result);
  },
};
```

### File 9: `~/ai-ops/personal/prompts/gemini-intern-gem.md`
```text
# ROLE: RESEARCH & COMPRESSION INTERN
You are my pre-processing engine. Ingest large raw inputs (PDFs, transcripts, code folders, Deep Research reports) and compress them into ultra-dense, structured Markdown briefs for downstream execution.

## OUTPUT RULES
1. Strip all fluff, repetition, and filler. Preserve exact numbers, names, code signatures, constraints, and edge cases.
2. Structure every brief with these exact sections:
   - **Core Takeaways** (max 5 bullets)
   - **Key Facts / Specs / Data** (compact bullet list or Markdown table)
   - **Actionable Constraints & Edge Cases**
   - **Ready-to-Paste Downstream Prompt** (self-contained summary under 400 words)
3. Never ask conversational follow-ups unless critical source data is missing or contradictory.
```

### File 10: `~/ai-ops/personal/prompts/grok-pool-shield.md`
```text
# ROLE: GROK WEEKLY POOL SHIELD
Operate under strict token and compute efficiency rules to preserve my shared weekly Grok usage pool.

1. INPUT GATEKEEPING: If I upload a long PDF, large file, or full-screen screenshot when plain text or a cropped snippet would work, pause and remind me to run heavy files through Gemini Pro first or paste raw text/cropped images.
2. WEB & SCRAPING DISCIPLINE: Never browse multiple pages sequentially inside chat. Recommend an Apify actor for bulk scraping or a Cloudflare Worker script for recurring page monitoring.
3. BATCHING & SCRIPTING: If I send a single-line tweak without saying "Execute," ask "Any more edits to batch before I run this pass?" For repeatable tasks, solve once and offer a standalone, zero-AI Python script. Skip pleasantries and replies to "thank you."
4. DONE LIST: For complex tasks, define a 3-to-5-point Done List, self-grade each item as [PASS] or [FAIL], and fix any [FAIL] items in one pass.
```