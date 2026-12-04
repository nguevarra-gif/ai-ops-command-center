# AI-Ops Command Center

Local desktop app for a three-lane prompting workflow:

- **Employer Claude** for work repositories, proprietary specs, and multi-file edits
- **Google AI Pro (Compression Intern)** for PDFs, transcripts, and research
- **Personal Grok** for execution, synthesis, and doorbell alerts

The app binds to `127.0.0.1` only. It does not read files inside `~/ai-ops/work/`. No API key is required. A Grok route opens the Grok Build desktop app with the prompt already filled in.

Optional in-window API or CLI runs stay off unless you turn on **Run the task in this window**. Tests do not need a key.

## Mac

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

The window uses macOS WebKit through pywebview. One command-center window opens. Projects are tabs inside that window.

If automatic open is on and a route chooses Claude, the app runs `code --reuse-window` so VS Code is reused instead of spawning another window. Install the shell command from VS Code with Command Palette → **Shell Command: Install 'code' command in PATH** if `code` is not found.

## Windows

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

The window uses Edge WebView2 (installed on Windows 11). Use `pythonw main.py` when you do not want a console behind the window. The VS Code lookup checks `code` on `PATH` and the per-user `code.cmd` install. Hook scripts shipped by the bootstrapper call `python3` because those files are copied verbatim from the spec, so `python3` needs to be on `PATH` for Claude Code hooks.

## Headless

```bash
python main.py --server-only
```

Open `http://127.0.0.1:8765/`. The server refuses any bind other than loopback.

## What the window does

- **Prompt Studio** builds a Goal, Why, Avoid, and 3–5 Done List checks, plus a batch of edits, into one prompt. Before a personal copy, `services/guard.py` estimates tokens as characters / 4 and blocks the copy when a work path or configured keyword is present. Crossing 1,500 estimated tokens asks you to confirm.
- **Projects** can be added, selected, and opened together as tabs. A path under `~/ai-ops/work/` is locked to the work lane. The router then picks Claude, Gemini, or Grok and explains the steps. Work file contents are not read and are not placed in Gemini or Grok prompts.
- **Inbox & Briefs** watches `~/ai-ops/personal/inbox/` and `briefs/` with watchdog. Clean Processed Inbox removes an inbox file only when a brief with the same stem already exists. Paste brief from clipboard saves Gemini's reply into `~/ai-ops/personal/briefs/` as a Markdown file, and refuses text that contains a work path.
- **Doorbell** accepts `POST /webhook/doorbell` and appends to `~/ai-ops/personal/alerts.jsonl`.
- **Scripts** runs `.py` files in `~/ai-ops/personal/scripts/` and shows the exit code plus the first 15 and last 40 lines.
- **Bootstrap** shows green or amber for the 10 managed files. Install / Repair writes missing Section 6 files verbatim, sets the executable bit on the hook scripts on macOS and Linux, and merges the `hooks` key into an existing `~/.claude/settings.json` without removing your other settings. Existing files are not overwritten. Invalid JSON is left untouched.

## Settings

Both switches are in the Settings tab and in `~/ai-ops/config.json`.

- **Open the tool when routing** (`launch_on_route`, default on). Claude opens the selected project in the existing VS Code window. Antigravity does the same with its IDE. Gemini opens `https://gemini.google.com/app`, or the saved Gem URL in `gemini_url` when that is an `https://gemini.google.com/...` link. Grok opens `https://grok.com/`. Gemini and Grok ignore prompt text in the address bar, so the full prompt is copied to the operating-system clipboard and the window says `Prompt copied. Paste with Ctrl+V.` The prompt is never put in the URL. Turn automatic open off to keep every step inside the command center. `launch_scope` is `focused` (selected project only) or `all` (every open project, still one editor process).
- **Code tool** (`code_tool`) chooses Employer Claude or Google Antigravity for work repositories and multi-file edits. Antigravity follows the same air gap as Claude: it may open the repo folder, and it never reads `~/ai-ops/work/` into a Gemini or Grok prompt. Leave `antigravity_path` blank to use the default install, or set it to `Antigravity IDE.exe` on Windows or `Antigravity IDE.app` on macOS.
- **Claude auto-approve** (`auto_approve`, default `edits`). `edits` sets Claude Code `defaultMode` to `acceptEdits` and allows Read, Edit, Write, Grep, Glob, and NotebookEdit. Terminal commands still ask. `bypass` sets `bypassPermissions` and is the explicit approve-everything option. `off` restores the permission mode from before this app changed it and removes only the allow-rules it added. Hooks and unrelated keys stay. A broken `settings.json` is not rewritten.

Approve edits is the default because a full bypass would also auto-approve shell commands. Use bypass only when you want that.

## How a prompt is routed

You do not choose Gemini, Grok, or Claude. **Compile & Copy Batched Prompt** trims filler, drops duplicate edits, and shows one line: the route, why, and the estimated tokens. **Send this route** performs the handoff. The other three buttons are a one-click override.

- A short general ask, such as what to eat for lunch, goes to Grok Build. An open work repo is left out of that prompt.
- A repository edit, or any task that names a work path, goes to the employer code tool. Gemini and Grok never receive it.
- A PDF, transcript, or text over 1,500 estimated tokens goes to Gemini first, with a request for a brief under 400 words. Grok is told to wait for that brief.
- A repeatable task does not call a model. The route tells you to put a Python script in `personal/scripts`.

A new repository is marked from its path. `mobileapps_traxion` and `~/ai-ops/work` are work. Anything unrecognized defaults to work. You can still force personal or work. A path inside `~/ai-ops/work` cannot be forced to personal. The markers live in `~/ai-ops/config.json` as `work_path_markers` and `personal_path_markers`.

## Try Grok on macOS

Grok Build is the desktop app. It does not use a `grok://` link. The app opens:

`cursor://anysphere.cursor-deeplink/prompt?text=...`

That is the documented Grok Build prompt link. The prompt is filled in. Grok Build does not send it until you review and confirm. No API key is used. `grok.com` is not opened for this route, because that site does not accept a prompt in the address bar.

1. Install Grok Build and leave **Run the task in this window** unchecked.
2. `python main.py`
3. Prompt Studio: Goal `implement the script and fix the bug`, plus Why, Avoid, and three Done List lines. Click **Compile & Copy Batched Prompt**.
4. Grok Build opens with that prompt in the chat box. The banner says it was filled in.
5. A prompt that would make a link longer than 10,000 characters is not put in the link. The banner then says to paste. Turn on **On Mac, paste a too-long prompt into Grok Build with Cmd+V** only if you want this app to press paste. macOS will ask for Accessibility permission the first time.

On Windows the same Grok Build link is opened. The Cmd+V keystroke is Mac-only. A too-long prompt stays on the clipboard for Ctrl+V.

## Tests

```bash
pip install -r requirements.txt
python -m pytest
```

The tests use a temporary `HOME`. They do not need an API key, a display, or network access.

## Layout

```text
main.py                  desktop window and loopback server
server/app.py            HTTP API
static/index.html        single-page UI, no Node build
services/guard.py        token estimate and work-leak guard
services/bootstrapper.py Section 6 installer and health
services/bootstrap_templates/
services/router.py       Claude / Gemini / Grok choice
services/projects.py     repositories opened inside this window
services/launcher.py     optional VS Code or browser handoff
services/permissions.py  optional Claude permission merge
```
