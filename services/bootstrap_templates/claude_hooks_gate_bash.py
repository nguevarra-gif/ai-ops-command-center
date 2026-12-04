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
