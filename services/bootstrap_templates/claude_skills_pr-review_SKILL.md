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
