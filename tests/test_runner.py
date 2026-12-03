from __future__ import annotations

from services.runner import trim_stream


def test_trim_keeps_head_15_and_tail_40():
    text = "".join(f"line-{index}\n" for index in range(100))
    view = trim_stream(text)
    lines = view["text"].splitlines()
    assert view["trimmed"] is True
    assert view["omitted_lines"] == 45
    assert lines[0] == "line-0"
    assert lines[14] == "line-14"
    assert lines[15] == "--- [45 lines trimmed] ---"
    assert lines[-40] == "line-60"
    assert lines[-1] == "line-99"
    assert "line-15" not in lines
    assert "line-59" not in lines


def test_script_runner_reports_trimmed_output_and_exit_code(client, home):
    scripts = home / "ai-ops" / "personal" / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "demo.py").write_text(
        "import sys\nfor i in range(100):\n    print(f'line-{i}')\nsys.exit(3)\n",
        encoding="utf-8",
    )
    (scripts / "both.py").write_text(
        "import sys\nprint('out-line')\nprint('err-line', file=sys.stderr)\n",
        encoding="utf-8",
    )
    (scripts / "sleep.py").write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    listed = client.get("/api/scripts").json()["scripts"]
    assert {item["name"] for item in listed} >= {"demo.py", "both.py", "sleep.py"}

    demo = client.post("/api/scripts/run", json={"name": "demo.py"}).json()
    assert demo["exit_code"] == 3
    assert demo["stdout_trimmed"] is True
    stdout_lines = demo["stdout"].splitlines()
    assert stdout_lines[0] == "line-0"
    assert stdout_lines[-1] == "line-99"
    assert "line-15" not in stdout_lines

    both = client.post("/api/scripts/run", json={"name": "both.py"}).json()
    assert both["exit_code"] == 0
    assert "out-line" in both["stdout"]
    assert "err-line" not in both["stdout"]
    assert "err-line" in both["stderr"]

    timed = client.post("/api/scripts/run", json={"name": "sleep.py", "timeout": 1}).json()
    assert timed["timed_out"] is True
    assert timed["exit_code"] is None

    for name in ("../demo.py", "demo.txt", "missing.py"):
        response = client.post("/api/scripts/run", json={"name": name})
        assert response.status_code in {400, 404}
