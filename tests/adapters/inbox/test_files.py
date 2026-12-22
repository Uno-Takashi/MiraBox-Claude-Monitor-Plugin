"""The inbox on disk (adapters.inbox.files): which files are read, how changes and broken files are handled, and the
clean-up of old files."""

import json
import os

from claude_monitor.adapters.inbox import files
from claude_monitor.adapters.inbox.files import FileInbox
from claude_monitor.domain.readings import MOD, STATUS_LINE
from tests.factories import NOW, mod_json, status_line_json


def write(path, data, mtime=NOW - 5):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


def inbox(tmp_path):
    return FileInbox(tmp_path / "inbox", now=lambda: NOW)


def test_no_folder_means_not_configured(tmp_path):
    contents = inbox(tmp_path).read()
    assert not contents.configured and contents.readings == () and contents.location.endswith("inbox")


def test_both_sources_are_read(tmp_path):
    root = tmp_path / "inbox"
    write(root / "statusline" / "wsl-Ubuntu--abc-123.json", status_line_json())
    write(root / "mod" / "m-1.json", mod_json())
    contents = inbox(tmp_path).read()
    assert contents.configured
    by_source = {r.source: r for r in contents.readings}
    assert by_source[STATUS_LINE].environment == "wsl-Ubuntu" and by_source[STATUS_LINE].captured_at == NOW - 5
    assert by_source[MOD].session_id == "m-1"


def test_other_files_and_folders_are_ignored(tmp_path):
    root = tmp_path / "inbox"
    write(root / "statusline" / "notes.txt", "hello")
    write(root / "statusline" / ".linux--abc.123.tmp", "{}")
    write(root / "statusline" / ".hidden.json", status_line_json())
    write(root / "elsewhere" / "linux--abc.json", status_line_json())
    write(root / "mod" / "big.json", json.dumps(mod_json()) + " " * files.MAX_BYTES)
    write(root / "mod" / "other.json", {"format": 1, "source": "someone else"})
    (root / "statusline" / "folder.json").mkdir()
    assert inbox(tmp_path).read().readings == ()


def test_a_broken_file_keeps_its_last_reading_until_it_is_fixed(tmp_path):
    path = write(tmp_path / "inbox" / "statusline" / "linux--abc-123.json", status_line_json(five=10))
    box = inbox(tmp_path)
    assert box.read().readings[0].windows[0].percent == 10
    write(path, '{"session_id": "abc', mtime=NOW - 4)  # caught in the middle of a write
    assert box.read().readings[0].windows[0].percent == 10
    write(path, status_line_json(five=20), mtime=NOW - 3)
    assert box.read().readings[0].windows[0].percent == 20
    write(tmp_path / "inbox" / "statusline" / "linux--new.json", b"\xff\xfe".decode("latin-1"))
    assert len(box.read().readings) == 1  # a broken new file gives nothing


def test_a_status_line_written_again_with_the_same_figures_keeps_their_time(tmp_path):
    path = write(tmp_path / "inbox" / "statusline" / "linux--abc-123.json", status_line_json(five=10), mtime=NOW - 600)
    box = inbox(tmp_path)
    assert box.read().readings[0].captured_at == NOW - 600
    data = {**status_line_json(five=10), "workspace": {"current_dir": "/elsewhere"}}  # other fields only
    write(path, data, mtime=NOW - 5)
    again = box.read().readings[0]
    assert again.captured_at == NOW - 600 and again.updated_at == NOW - 5
    write(path, status_line_json(five=11), mtime=NOW - 1)
    assert box.read().readings[0].captured_at == NOW - 1


def test_the_command_line_reads_without_cleaning_up(tmp_path):
    old = write(tmp_path / "inbox" / "mod" / "m-1.json", mod_json(), mtime=NOW - files.KEEP_FOR - 1)
    assert FileInbox(tmp_path / "inbox", now=lambda: NOW, clean_up=False).read().readings == ()
    assert old.exists()


def test_unchanged_files_are_not_parsed_again(tmp_path, monkeypatch):
    write(tmp_path / "inbox" / "mod" / "m-1.json", mod_json())
    box = inbox(tmp_path)
    first = box.read().readings[0]
    calls = []
    real = files._PARSERS[MOD]
    monkeypatch.setitem(files._PARSERS, MOD, lambda *a: calls.append(a) or real(*a))
    assert box.read().readings[0] is first and calls == []


def test_vanished_files_are_forgotten(tmp_path):
    path = write(tmp_path / "inbox" / "mod" / "m-1.json", mod_json())
    box = inbox(tmp_path)
    assert len(box.read().readings) == 1
    path.unlink()
    assert box.read().readings == () and box._cache == {}
    (tmp_path / "inbox" / "mod").rmdir()
    (tmp_path / "inbox").rmdir()
    assert not box.read().configured


def test_files_older_than_a_day_are_removed(tmp_path):
    root = tmp_path / "inbox"
    old = write(root / "statusline" / "linux--old.json", status_line_json(), mtime=NOW - files.KEEP_FOR - 1)
    tmp = write(root / "statusline" / ".linux--x.1.tmp", "{", mtime=NOW - files.KEEP_FOR - 1)
    keep = write(root / "statusline" / "notes.txt", "mine", mtime=NOW - files.KEEP_FOR - 1)
    assert inbox(tmp_path).read().readings == ()
    assert not old.exists() and not tmp.exists() and keep.exists()


def test_a_file_that_cannot_be_removed_or_examined(tmp_path, monkeypatch):
    old = write(tmp_path / "inbox" / "mod" / "m-1.json", mod_json(), mtime=NOW - files.KEEP_FOR - 1)
    monkeypatch.setattr(files.os, "remove", lambda p: (_ for _ in ()).throw(PermissionError(p)))
    assert inbox(tmp_path).read().readings == () and old.exists()

    class Entry:
        name = "x.json"
        path = str(tmp_path / "x.json")

        def stat(self, follow_symlinks=False):
            raise OSError("gone")

    assert FileInbox(tmp_path)._reading(Entry(), MOD, None, NOW) is None


def test_a_file_where_the_folder_should_be(tmp_path):
    write(tmp_path / "inbox" / "mod", "not a folder")
    assert inbox(tmp_path).read().readings == ()


def test_a_mod_file_is_timed_by_its_modification_time_not_by_the_mods_clock(tmp_path):
    write(tmp_path / "inbox" / "mod" / "m-1.json", mod_json(now=NOW + 7200), mtime=NOW - 5)  # Claude Code 2 h ahead
    r = inbox(tmp_path).read().readings[0]
    assert r.written_at == NOW - 5 and r.state.since == NOW - 35


def test_a_write_between_the_listing_and_the_read_takes_the_times_of_what_was_read(tmp_path):
    path = write(tmp_path / "inbox" / "mod" / "m-1.json", mod_json(now=NOW), mtime=NOW)
    listed = os.stat(path)  # what the folder listing saw...
    write(path, mod_json(now=NOW + 60, status="waiting"), mtime=NOW + 60)  # ...before the mod wrote again

    class Entry:
        name = "m-1.json"

        def __init__(self):
            self.path = str(path)

        def stat(self, follow_symlinks=False):
            return listed

    box = FileInbox(tmp_path / "inbox", now=lambda: NOW + 60)
    r = box._reading(Entry(), MOD, files._PARSERS[MOD], NOW + 60)
    assert r.state.status == "waiting" and r.written_at == NOW + 60  # new content, its own write time
    assert box._cache[str(path)][0] == (os.stat(path).st_mtime_ns, os.stat(path).st_size)
