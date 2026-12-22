"""The inbox on disk (the `Inbox` port): the files the status line bridge and the companion mod write.

    <inbox>/statusline/<environment>--<session id>.json   the status line bridge (one file per session, overwritten)
    <inbox>/mod/<session id>.json                          the companion mod (one file per session, overwritten)

Only these two folders are read, only `*.json` files up to 256 KiB, and only the fields `domain.formats` lists. A
file that cannot be decoded (a write under way) keeps its previous reading until the next poll. Files are parsed
again only when their size or modification time changed. The inbox is the plugin's own folder: files older than a
day, and leftover temporary files of the bridges, are deleted there.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path

from ...application.ports import InboxContents
from ...domain.formats import parse_mod, parse_status_line
from ...domain.readings import MOD, STATUS_LINE, Reading

MAX_BYTES = 256 * 1024
KEEP_FOR = 24 * 3600  # seconds; older files are removed

_PARSERS: dict[str, Callable[[object, str, float], Reading | None]] = {
    STATUS_LINE: parse_status_line,
    MOD: lambda data, stem, modified: parse_mod(data, modified),
}


class FileInbox:
    def __init__(self, root: Path, now: Callable[[], float] = time.time):
        self.root = Path(root)
        self._now = now
        self._cache: dict[str, tuple[tuple[int, int], Reading | None]] = {}

    def read(self) -> InboxContents:
        if not self.root.is_dir():
            self._cache.clear()
            return InboxContents((), configured=False, location=str(self.root))
        now = self._now()
        readings: list[Reading] = []
        present: set[str] = set()
        for source, parse in _PARSERS.items():
            for entry in self._entries(self.root / source):
                reading = self._reading(entry, source, parse, now)
                if reading is not None:
                    readings.append(reading)
                if entry.name.endswith(".json"):
                    present.add(entry.path)
        for path in set(self._cache) - present:  # files that went away
            del self._cache[path]
        return InboxContents(tuple(readings), configured=True, location=str(self.root))

    @staticmethod
    def _entries(folder: Path) -> list[os.DirEntry]:
        try:
            with os.scandir(folder) as it:
                return sorted((e for e in it if e.is_file(follow_symlinks=False)), key=lambda e: e.name)
        except (FileNotFoundError, NotADirectoryError):
            return []

    def _reading(self, entry: os.DirEntry, source: str, parse, now: float) -> Reading | None:
        name = entry.name
        try:
            stat = entry.stat(follow_symlinks=False)
        except OSError:
            return None
        if now - stat.st_mtime > KEEP_FOR:
            if name.endswith((".json", ".tmp")):
                self._remove(entry.path)
            return None
        if not name.endswith(".json") or name.startswith(".") or stat.st_size > MAX_BYTES:
            return None
        key = (stat.st_mtime_ns, stat.st_size)
        cached = self._cache.get(entry.path)
        if cached is not None and cached[0] == key:
            return cached[1]
        try:
            with open(entry.path, "rb") as f:
                data = json.loads(f.read(MAX_BYTES + 1).decode("utf-8"))
        except (OSError, ValueError):  # being written, or not JSON: keep what it said before
            return cached[1] if cached is not None else None
        reading = parse(data, name[: -len(".json")], stat.st_mtime)
        self._cache[entry.path] = (key, reading)
        return reading

    @staticmethod
    def _remove(path: str) -> None:
        try:
            os.remove(path)
        except OSError:
            pass
