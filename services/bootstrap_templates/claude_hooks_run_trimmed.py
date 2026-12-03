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
