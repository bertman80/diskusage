from __future__ import annotations

import os
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class Entry:
    path: str
    name: str
    is_dir: bool
    size: int = 0
    mtime: float = 0.0
    error: str = ""


@dataclass
class ScanState:
    root: str
    entries: dict[str, Entry] = field(default_factory=dict)
    directory_sizes: dict[str, int] = field(default_factory=dict)
    extension_sizes: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    extension_counts: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    files_seen: int = 0
    dirs_seen: int = 0
    errors: int = 0
    bytes_seen: int = 0
    finished: bool = False
    stopped: bool = False
    started: float = field(default_factory=time.time)


class Scanner:
    """Background directory scanner. Results are published incrementally."""

    def __init__(self, root: str, follow_symlinks: bool = False):
        self.root = os.path.realpath(os.path.abspath(os.path.expanduser(root)))
        self.follow_symlinks = follow_symlinks
        self.state = ScanState(self.root)
        self.lock = threading.RLock()
        self._stop = threading.Event()
        self._pause = threading.Event()
        self.thread: Optional[threading.Thread] = None

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.thread = threading.Thread(target=self._walk, name="diskusage-scanner", daemon=True)
        self.thread.start()

    def pause(self):
        self._pause.set()

    def resume(self):
        self._pause.clear()

    @property
    def paused(self):
        return self._pause.is_set()

    def stop(self):
        self._stop.set()
        self._pause.clear()

    def snapshot(self):
        with self.lock:
            return {
                "entries": list(self.state.entries.values()),
                "directory_sizes": dict(self.state.directory_sizes),
                "extension_sizes": dict(self.state.extension_sizes),
                "extension_counts": dict(self.state.extension_counts),
                "files_seen": self.state.files_seen,
                "dirs_seen": self.state.dirs_seen,
                "errors": self.state.errors,
                "bytes_seen": self.state.bytes_seen,
                "finished": self.state.finished,
                "stopped": self.state.stopped,
            }

    def _walk(self):
        root_name = os.path.basename(self.root.rstrip(os.sep)) or self.root
        with self.lock:
            self.state.entries[self.root] = Entry(self.root, root_name, True)
            self.state.directory_sizes[self.root] = 0

        try:
            for current, dirs, filenames in os.walk(
                self.root, topdown=True, followlinks=self.follow_symlinks, onerror=self._onerror
            ):
                if self._stop.is_set():
                    break
                while self._pause.is_set() and not self._stop.is_set():
                    time.sleep(0.1)
                if self._stop.is_set():
                    break

                current = os.path.abspath(current)
                if not self.follow_symlinks:
                    dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(current, d))]

                for dirname in dirs:
                    path = os.path.join(current, dirname)
                    try:
                        st = os.stat(path, follow_symlinks=False)
                        entry = Entry(path, dirname, True, 0, st.st_mtime)
                    except OSError as exc:
                        entry = Entry(path, dirname, True, error=str(exc))
                        with self.lock:
                            self.state.errors += 1
                    with self.lock:
                        self.state.entries[path] = entry
                        self.state.directory_sizes.setdefault(path, 0)
                        self.state.dirs_seen += 1

                for filename in filenames:
                    if self._stop.is_set():
                        break
                    path = os.path.join(current, filename)
                    try:
                        st = os.stat(path, follow_symlinks=False)
                        if os.path.islink(path):
                            continue
                        size = st.st_size
                        entry = Entry(path, filename, False, size, st.st_mtime)
                    except OSError as exc:
                        with self.lock:
                            self.state.errors += 1
                        continue

                    # Extension statistics are calculated for files only.
                    # Directory names must never contribute to extension totals.
                    ext = Path(filename).suffix.lower() or "[geen extensie]"
                    with self.lock:
                        self.state.entries[path] = entry
                        self.state.files_seen += 1
                        self.state.bytes_seen += size
                        self.state.extension_sizes[ext] += size
                        self.state.extension_counts[ext] += 1

                        parent = current
                        while True:
                            self.state.directory_sizes[parent] = self.state.directory_sizes.get(parent, 0) + size
                            if parent == self.root or parent == os.path.dirname(parent):
                                break
                            parent = os.path.dirname(parent)
        finally:
            with self.lock:
                self.state.finished = not self._stop.is_set()
                self.state.stopped = self._stop.is_set()

    def _onerror(self, _error):
        with self.lock:
            self.state.errors += 1


def human_size(value: int) -> str:
    amount = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if amount < 1024 or unit == "PB":
            return f"{amount:,.1f} {unit}"
        amount /= 1024
    return f"{amount:,.1f} PB"
