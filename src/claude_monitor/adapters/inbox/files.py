"""The inbox on disk (the `Inbox` port): the files the status line bridge and the companion mod write.

    <inbox>/statusline/<environment>--<session id>.json   the status line bridge (one file per session, overwritten)
    <inbox>/mod/<session id>.json                          the companion mod (one file per session, overwritten)

Only these two folders are read, only `*.json` files up to 256 KiB, and only the fields `domain.formats` lists. A
file that cannot be decoded (a write under way) keeps its previous reading until the next poll. Files are parsed
again only when their size or modification time changed. Claude Code rewrites the status line with the same figures
(its `refreshInterval`, a mode change): a status line reading keeps the time its figures last changed as
`captured_at`, so old figures never look new. The inbox is the plugin's own folder: with `clean_up` (the plugin),
files older than a day and leftover temporary files of the bridges are deleted there; the command line only reads.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from dataclasses import replace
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


def _figures(r: Reading) -> tuple:
    """What a reading says, without when: equal figures mean nothing new was measured."""
    return (r.session_id, r.windows, r.cost_usd, r.context_percent, r.model)


class FileInbox:
    def __init__(self, root: Path, now: Callable[[], float] = time.time, clean_up: bool = True):
        self.root = Path(root)
        self._now = now
        self._clean_up = clean_up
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
            if self._clean_up and name.endswith((".json", ".tmp")):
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
                raw = f.read(MAX_BYTES + 1)
                read = os.fstat(f.fileno())  # the times of what was read (a write may land after the listing)
            data = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError):  # being written, or not JSON: keep what it said before
            return cached[1] if cached is not None else None
        key = (read.st_mtime_ns, read.st_size)
        reading = parse(data, name[: -len(".json")], read.st_mtime)
        before = cached[1] if cached is not None else None
        if (
            source == STATUS_LINE
            and reading is not None
            and before is not None
            and _figures(before) == _figures(reading)
        ):
            reading = replace(reading, captured_at=before.captured_at)  # rewritten, not measured again
        self._cache[entry.path] = (key, reading)
        return reading

    @staticmethod
    def _remove(path: str) -> None:
        try:
            os.remove(path)
        except OSError:
            pass
