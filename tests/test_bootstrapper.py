from __future__ import annotations

import json
import os
import stat

from services.bootstrapper import MANIFEST, install_missing, read_template_bytes


def _dest(home, item):
    return home / item["dest"]


def test_install_writes_every_template_verbatim_and_is_idempotent(home):
    first = install_missing()
    assert len(first["results"]) == 10
    written = {}
    for item in MANIFEST:
        path = _dest(home, item)
        data = path.read_bytes()
        assert data == read_template_bytes(item["template"])
        written[path] = data
        if item["executable"] and os.name != "nt":
            assert path.stat().st_mode & stat.S_IXUSR
    second = install_missing()
    assert {item["action"] for item in second["results"]} <= {"unchanged"}
    for path, data in written.items():
        assert path.read_bytes() == data


def test_existing_files_and_settings_are_preserved(home):
    claude = home / ".claude" / "CLAUDE.md"
    settings = home / ".claude" / "settings.json"
    claude.parent.mkdir(parents=True)
    claude.write_text("USER DATA\n", encoding="utf-8")
    original = {
        "theme": "dark",
        "permissions": {"allow": ["Read"]},
        "hooks": {
            "PostToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "echo kept"}]}],
            "PreToolUse": [{"matcher": "Write", "hooks": [{"type": "command", "command": "echo write"}]}],
        },
    }
    settings.write_text(json.dumps(original, indent=4) + "\n", encoding="utf-8")
    install_missing()
    assert claude.read_text(encoding="utf-8") == "USER DATA\n"
    merged = json.loads(settings.read_text(encoding="utf-8"))
    assert merged["theme"] == "dark"
    assert merged["permissions"] == {"allow": ["Read"]}
    assert merged["hooks"]["PostToolUse"][0]["hooks"][0]["command"] == "echo kept"
    assert merged["hooks"]["PreToolUse"][0]["matcher"] == "Write"
    bash = [entry for entry in merged["hooks"]["PreToolUse"] if entry.get("matcher") == "Bash"]
    assert bash[0]["hooks"][0]["command"] == "python3 ~/.claude/hooks/gate_bash.py"
    install_missing()
    again = json.loads(settings.read_text(encoding="utf-8"))
    assert [entry for entry in again["hooks"]["PreToolUse"] if entry.get("matcher") == "Bash"] == bash


def test_hook_already_present_does_not_rewrite_settings(home):
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    text = (
        '{\n  "extra": true,\n  "hooks": {\n    "PreToolUse": [\n      {\n'
        '        "matcher": "Bash",\n        "hooks": [\n          {\n'
        '            "type": "command",\n'
        '            "command": "python3 ~/.claude/hooks/gate_bash.py"\n'
        "          }\n        ]\n      }\n    ]\n  }\n}\n"
    )
    settings.write_text(text, encoding="utf-8")
    install_missing()
    assert settings.read_text(encoding="utf-8") == text


def test_invalid_settings_json_is_not_touched(home):
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_bytes(b"{not json\n")
    result = install_missing()
    assert settings.read_bytes() == b"{not json\n"
    settings_result = next(item for item in result["results"] if item["id"] == "settings")
    assert settings_result["action"] == "error"


def test_posix_chmod_is_skipped_on_windows(tmp_path, monkeypatch):
    from services.bootstrapper import _make_executable

    target = tmp_path / "gate_bash.py"
    target.write_text("print('ok')\n", encoding="utf-8")
    before = target.stat().st_mode
    monkeypatch.setattr(os, "name", "nt")
    _make_executable(target)
    assert target.stat().st_mode == before
    assert not before & stat.S_IXUSR
