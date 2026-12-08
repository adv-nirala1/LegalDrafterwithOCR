"""
Watch Folder daemon using watchdog.
Monitors a user-configured folder for new PDF / image files and automatically
runs the OCR -> extract -> SQLite pipeline.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Callable

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from backend.config import SUPPORTED_EXT

log = logging.getLogger("ldocr.watcher")

DEBOUNCE_SECONDS = 2.0


class _FolderHandler(FileSystemEventHandler):
    def __init__(self) -> None:
        super().__init__()
        self._pending: dict[str, float] = {}
        self._lock = threading.Lock()

    def _enqueue(self, path_str: str) -> None:
        p = Path(path_str)
        if p.suffix.lower() in SUPPORTED_EXT:
            with self._lock:
                self._pending[path_str] = time.time()

    def on_created(self, event) -> None:
        if not event.is_directory:
            self._enqueue(event.src_path)

    def on_moved(self, event) -> None:
        if not event.is_directory:
            self._enqueue(event.dest_path)

    def pop_ready(self) -> list[Path]:
        ready: list[Path] = []
        now = time.time()
        with self._lock:
            for p_str, ts in list(self._pending.items()):
                if now - ts < DEBOUNCE_SECONDS:
                    continue
                p = Path(p_str)
                if not p.exists():
                    del self._pending[p_str]
                    continue
                try:
                    s1 = p.stat().st_size
                    time.sleep(0.2)
                    s2 = p.stat().st_size
                    if s1 == s2 and s1 > 0:
                        ready.append(p)
                        del self._pending[p_str]
                except OSError:
                    pass
        return ready


class WatchFolderService:
    def __init__(self, on_file: Callable[[Path], None]) -> None:
        self._on_file = on_file
        self._observer: Observer | None = None
        self._handler: _FolderHandler | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.folder: Path | None = None
        self.running = False

    def start(self, folder: str | Path) -> None:
        self.stop()
        target = Path(folder)
        target.mkdir(parents=True, exist_ok=True)
        self.folder = target
        self._handler = _FolderHandler()
        self._observer = Observer()
        self._observer.schedule(self._handler, str(target), recursive=True)
        self._observer.start()
        self._stop.clear()
        self.running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        log.info("Watch folder started on %s", target)

    def _loop(self) -> None:
        while not self._stop.is_set() and self._handler is not None:
            for p in self._handler.pop_ready():
                try:
                    self._on_file(p)
                except Exception as exc:
                    log.exception("Watch folder failed on %s: %s", p, exc)
            time.sleep(0.6)

    def stop(self) -> None:
        if not self.running:
            return
        self._stop.set()
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=4)
        self._observer = None
        self.running = False
        log.info("Watch folder stopped")
