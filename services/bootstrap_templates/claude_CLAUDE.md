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
