"""Desktop entry point for the AI-Ops Command Center.

The HTTP server binds to 127.0.0.1 only. On macOS and Windows it opens a
native window via pywebview. A machine without a display, or an explicit
--server-only flag, serves the same UI in the local browser.
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time

import uvicorn

BIND_HOST = "127.0.0.1"


def should_open_window(server_only: bool) -> bool:
    """Native window on macOS and Windows. Headless Linux stays in the browser."""
    if server_only or os.environ.get("AI_OPS_SERVER_ONLY") == "1":
        return False
    if sys.platform in {"darwin", "win32"}:
        return True
    if sys.platform.startswith("linux"):
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return False


def build_server(port: int, handle_signals: bool = True) -> uvicorn.Server:
    from server.app import app

    config = uvicorn.Config(
        app,
        host=BIND_HOST,
        port=port,
        log_level="info",
        access_log=False,
    )
    server = uvicorn.Server(config)
    if not handle_signals:
        server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    return server


def wait_until_listening(port: int, timeout: float = 15) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((BIND_HOST, port), timeout=0.2):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def open_window(port: int) -> None:
    import webview

    webview.create_window(
        "AI-Ops Command Center",
        f"http://{BIND_HOST}:{port}/",
        width=1280,
        height=840,
        min_size=(960, 640),
        text_select=True,
        background_color="#14110e",
    )
    webview.start()


def resolve_port(override: int | None) -> int:
    from services.bootstrapper import ensure_directories
    from services.config import load_config

    ensure_directories()
    port = load_config()["port"] if override is None else override
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise SystemExit("Port must be an integer from 1 to 65535.")
    return port


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="AI-Ops Command Center")
    parser.add_argument(
        "--server-only",
        action="store_true",
        help="Serve http://127.0.0.1 without opening a desktop window.",
    )
    parser.add_argument("--port", type=int, default=None, help="Override the port in config.json.")
    args = parser.parse_args(argv)
    port = resolve_port(args.port)
    try:
        from services.permissions import apply_saved_mode

        outcome = apply_saved_mode()
        print(outcome.get("detail", ""), flush=True)
    except Exception as exc:
        print(f"Claude permission sync skipped: {exc}", flush=True)
    url = f"http://{BIND_HOST}:{port}/"
    print(f"AI-Ops Command Center at {url}", flush=True)
    print("Local only. No API keys. No telemetry. Work files are not read.", flush=True)
    if should_open_window(args.server_only):
        server = build_server(port, handle_signals=False)
        thread = threading.Thread(target=server.run, name="ai-ops-http", daemon=True)
        thread.start()
        if not wait_until_listening(port):
            server.should_exit = True
            raise SystemExit(f"Could not bind {BIND_HOST}:{port}.")
        try:
            open_window(port)
        except Exception as exc:
            print(f"Desktop window unavailable ({exc}). Leave this server running and open {url}", flush=True)
            server.install_signal_handlers = uvicorn.Server.install_signal_handlers.__get__(server, uvicorn.Server)  # type: ignore[method-assign]
            # The server thread is already running without signal handlers.
            # Block here until the process is killed.
            thread.join()
            return
        server.should_exit = True
        thread.join(timeout=5)
        return
    print(f"Open {url} in a browser. Press Ctrl+C to stop.", flush=True)
    server = build_server(port, handle_signals=True)
    server.run()


if __name__ == "__main__":
    main()
