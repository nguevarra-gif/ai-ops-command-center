"""Watch ~/ai-ops/personal/inbox and briefs. The work directory is not watched."""

from __future__ import annotations

import threading

from watchdog.events import FileSystemEventHandler

from services.paths import briefs_dir, inbox_dir, is_inside_work


class _Tick(FileSystemEventHandler):
    def __init__(self, watcher: "DirectoryWatcher") -> None:
        super().__init__()
        self._watcher = watcher

    def on_any_event(self, event) -> None:  # noqa: ANN001 - watchdog event type
        self._watcher.bump()


class DirectoryWatcher:
    """In-process watchdog observer for the two personal drop folders."""

    def __init__(self) -> None:
        self.generation = 0
        self._lock = threading.Lock()
        self._observer = None

    def bump(self) -> None:
        with self._lock:
            self.generation += 1

    def snapshot(self) -> int:
        with self._lock:
            return self.generation

    @property
    def running(self) -> bool:
        return self._observer is not None

    def start(self) -> None:
        self.stop()
        inbox = inbox_dir()
        briefs = briefs_dir()
        if is_inside_work(inbox) or is_inside_work(briefs):
            raise RuntimeError("refusing to watch the work directory")
        inbox.mkdir(parents=True, exist_ok=True)
        briefs.mkdir(parents=True, exist_ok=True)
        from watchdog.observers import Observer

        observer = Observer()
        handler = _Tick(self)
        observer.schedule(handler, str(inbox), recursive=False)
        observer.schedule(handler, str(briefs), recursive=False)
        observer.daemon = True
        observer.start()
        self._observer = observer

    def stop(self) -> None:
        observer = self._observer
        self._observer = None
        if observer is None:
            return
        observer.stop()
        observer.join(timeout=3)
