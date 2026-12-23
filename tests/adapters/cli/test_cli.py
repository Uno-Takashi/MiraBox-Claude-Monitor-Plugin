"""The command line (adapters.cli.app), on simulated and temporary inboxes and Claude Code configuration folders."""

import io
import json
import os
from pathlib import Path

import pytest

from claude_monitor.adapters.cli import app
from tests.factories import status_line_json


def run(*argv, answer="n", interactive=True):
    out, err = io.StringIO(), io.StringIO()
    code = app.main(list(argv), out=out, err=err, answer=lambda prompt: answer, interactive=interactive)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture(autouse=True)
def no_real_environment(monkeypatch, tmp_path):
    """Keep every command away from the real inbox and Claude Code configuration."""
    monkeypatch.delenv("CLAUDE_MONITOR_SIMULATOR", raising=False)
    monkeypatch.setenv("CLAUDE_MONITOR_INBOX", str(tmp_path / "inbox"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))


def test_status_of_a_simulated_inbox():
    code, out, _ = run("--simulator", "waiting", "status")
    assert code == 0
    assert "5-HOUR   42% used, resets in 2h 41m" in out and "SESSIONS busy 1, waiting 1, idle 1" in out
    assert "status line" in out and "WEEKLY   63% used" in out


def test_status_as_json(monkeypatch):
    monkeypatch.setenv("CLAUDE_MONITOR_SIMULATOR", "normal")
    code, out, _ = run("status", "--json")
    data = json.loads(out)
    assert code == 0 and data["windows"]["five_hour"]["percent"] == 42 and data["sessions"]["busy"] == 2
    assert data["context"]["model"] in ("Opus", "Sonnet", "Haiku") and data["configured"]


def test_status_of_an_inbox_folder(tmp_path):
    folder = tmp_path / "given" / "statusline"
    folder.mkdir(parents=True)
    (folder / "linux--abc.json").write_text(json.dumps(status_line_json("abc")), encoding="utf-8")
    code, out, _ = run("status", "--inbox", str(tmp_path / "given"))
    assert code == 0 and "CONTEXT  23% (Opus)" in out and "~$1.25 estimated, 1 session(s)" in out
    code, out, _ = run("status", "--inbox", str(tmp_path / "given"), "--json")
    assert json.loads(out)["context"]["percent"] == 23.5


def test_status_when_nothing_is_set_up_or_old():
    code, out, _ = run("status")
    assert code == 0 and "No inbox at" in out
    code, out, _ = run("--simulator", "stale", "status")
    assert "(read 25 min ago)" in out
    code, out, _ = run("--simulator", "empty", "status")
    assert "5-HOUR   --" in out and "CONTEXT  --" in out and "TODAY    -- estimated" in out


def test_the_inbox_command(tmp_path):
    code, out, _ = run("inbox")
    assert code == 0 and out.strip() == str(tmp_path / "inbox")


def test_the_mod_command(tmp_path):
    code, out, _ = run("mod")
    assert code == 0 and "claude plugin install streamdock-usage-bridge@claude-monitor-unofficial" in out
    assert str(tmp_path / "inbox") in out and "not affiliated" in out


def test_bridge_install_asks_and_does_nothing_without_a_yes(tmp_path):
    config = tmp_path / "claude-config"
    code, out, _ = run("bridge", "install", "--shell", "posix", answer="no")
    assert code == app.EXIT_NOT_CONFIRMED and "Nothing was changed." in out and not config.exists()
    code, out, _ = run("bridge", "install", interactive=False)
    assert code == app.EXIT_NOT_CONFIRMED and "pass --yes" in out and not config.exists()


def test_bridge_install_show_and_uninstall(tmp_path):
    config = tmp_path / "claude-config"
    code, out, _ = run("bridge", "install", "--shell", "posix", answer="y")
    assert code == 0 and "Done." in out
    settings = json.loads((config / "settings.json").read_text(encoding="utf-8"))
    assert Path(tmp_path / "inbox").as_posix() in settings["statusLine"]["command"]
    code, out, _ = run("bridge", "show")
    assert "Bridge installed: yes" in out and "Passes the JSON on to: (nothing)" in out
    code, out, _ = run("bridge", "uninstall", "--yes")
    assert code == 0 and "Removed." in out
    code, out, _ = run("bridge", "show")
    assert "Bridge installed: no" in out
    code, out, _ = run("bridge", "uninstall")
    assert code == 0 and "nothing to remove" in out


def test_bridge_show_names_a_status_line_of_someone_else(tmp_path):
    config = tmp_path / "other"
    config.mkdir()
    (config / "settings.json").write_text(json.dumps({"statusLine": {"command": "mine.sh"}}), encoding="utf-8")
    code, out, _ = run("bridge", "show", "--config-dir", str(config))
    assert "Current status line: mine.sh" in out
    code, out, _ = run("bridge", "uninstall", "--config-dir", str(config))
    assert code == 0 and "nothing to remove" in out and "Note: statusLine is not the bridge" in out


def test_bridge_install_with_an_inbox_and_the_default_shell(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "default_shell", lambda: "powershell")
    code, out, _ = run("bridge", "install", "--inbox", str(tmp_path / "elsewhere"), "--yes")
    assert code == 0
    command = json.loads((tmp_path / "claude-config" / "settings.json").read_text(encoding="utf-8"))["statusLine"]
    assert command["command"].startswith("powershell.exe")


def test_the_default_shell():
    assert app.default_shell("linux") == app.default_shell("darwin") == "posix"
    assert app.default_shell("win32", git_bash=lambda: "C:/Program Files/Git/bin/bash.exe") == "posix"
    assert app.default_shell("win32", git_bash=lambda: None) == "powershell"
    assert app.default_shell() in ("posix", "powershell")


def test_relative_folders_become_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code, _, _ = run(
        "bridge", "install", "--config-dir", "rel-config", "--inbox", "rel-inbox", "--shell", "posix", "--yes"
    )
    assert code == 0
    line = json.loads((tmp_path / "rel-config" / "settings.json").read_text(encoding="utf-8"))["statusLine"]
    assert f"'{(tmp_path / 'rel-inbox').as_posix()}'" in line["command"]


def test_relative_folders_in_the_environment_become_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "cfg")
    monkeypatch.setenv("CLAUDE_MONITOR_INBOX", "inbox")
    code, _, _ = run("bridge", "install", "--shell", "posix", "--yes")
    assert code == 0
    line = json.loads((tmp_path / "cfg" / "settings.json").read_text(encoding="utf-8"))["statusLine"]["command"]
    assert line.startswith(f"sh '{(tmp_path / 'cfg').as_posix()}/claude-monitor/bridge.sh'")
    assert f"'{(tmp_path / 'inbox').as_posix()}'" in line


def test_status_reads_the_inbox_the_bridges_write_to(tmp_path, monkeypatch):
    elsewhere = tmp_path / "windows-inbox"
    (elsewhere / "statusline").mkdir(parents=True)
    (elsewhere / "statusline" / "linux--abc.json").write_text(json.dumps(status_line_json("abc")), encoding="utf-8")
    monkeypatch.setattr(app.paths, "bridge_inbox", lambda: elsewhere)  # what WSL finds through /mnt/c
    code, out, _ = run("status")
    assert code == 0 and "CONTEXT  23% (Opus)" in out


def test_an_answer_that_ends_input_is_a_no():
    out = io.StringIO()

    def eof(prompt):
        raise EOFError

    assert app.main(["bridge", "install"], out=out, err=io.StringIO(), answer=eof, interactive=True) == 3


def test_errors_and_usage(tmp_path, monkeypatch):
    config = tmp_path / "claude-config"
    config.mkdir()
    (config / "settings.json").write_text("{broken", encoding="utf-8")
    code, _, err = run("bridge", "install", "--yes")
    assert code == app.EXIT_ERROR and "not valid JSON" in err
    monkeypatch.setenv("CLAUDE_MONITOR_SIMULATOR", "typo")
    code, _, err = run("status")
    assert code == app.EXIT_USAGE and "not one of" in err
    assert run("nonsense")[0] == app.EXIT_USAGE
    assert run("--version")[0] == 0


def test_run_exits_with_the_code(monkeypatch):
    monkeypatch.setattr(app, "main", lambda: 3)
    with pytest.raises(SystemExit) as e:
        app.run()
    assert e.value.code == 3


def test_the_real_terminal_check_is_used_by_default(monkeypatch):
    class NotATerminal(io.StringIO):
        def isatty(self):
            return False

    monkeypatch.setattr(app.sys, "stdin", NotATerminal())
    out = io.StringIO()
    assert app.main(["bridge", "install"], out=out, err=io.StringIO()) == app.EXIT_NOT_CONFIRMED
    assert os.environ["CLAUDE_CONFIG_DIR"].endswith("claude-config")


def test_the_backup_actually_written_is_named(tmp_path, monkeypatch):
    config = tmp_path / "claude-config"
    config.mkdir()
    (config / "settings.json").write_text('{"theme": "dark"}', encoding="utf-8")
    monkeypatch.setattr(app, "_stamp", lambda: "20261222-120000")  # two changes in the same second
    code, first, _ = run("bridge", "install", "--shell", "posix", "--yes")
    code2, second, _ = run("bridge", "uninstall", "--yes")
    assert code == code2 == 0
    assert "Backup written:" in first and first.strip().splitlines()[-2].endswith("claude-monitor-20261222-120000.bak")
    assert second.strip().splitlines()[-2].endswith("claude-monitor-20261222-120000-2.bak")
