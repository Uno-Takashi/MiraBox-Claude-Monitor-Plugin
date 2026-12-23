"""The command line (adapters.cli.app), on simulated and temporary inboxes and Claude Code configuration folders."""

import io
import json
import os
from pathlib import Path

import pytest

from claude_monitor.adapters.cli import app
from tests.factories import status_line_json
from tests.links import folder_links, is_link, make_link  # noqa: F401 - folder_links is a fixture


def run(*argv, answer="n", interactive=True, platform=None):
    out, err = io.StringIO(), io.StringIO()
    code = app.main(
        list(argv), out=out, err=err, answer=lambda prompt: answer, interactive=interactive, platform=platform
    )
    return code, out.getvalue(), err.getvalue()


def dc(*argv, **kwargs):
    """`claude-monitor devcontainer ...` as it runs in WSL, on macOS or Linux (on Windows it only points to WSL)."""
    return run("devcontainer", *argv, platform="linux", **kwargs)


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home folder of its own (Path.home() reads USERPROFILE on Windows, HOME elsewhere)."""
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("USERPROFILE", str(folder))
    return folder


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


@pytest.mark.usefixtures("folder_links")
def test_devcontainer_show_link_and_unlink(tmp_path, home, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude"))
    link = home / ".claude" / "claude-monitor" / "inbox"
    code, out, _ = dc("show")
    assert code == 0 and f"Link for dev containers: {link}" in out and "not made yet" in out
    assert '"mounts": ["source=${localEnv:HOME}/.claude/claude-monitor/inbox,target=/mnt/claude-monitor-inbox' in out
    assert '"containerEnv": {"CLAUDE_MONITOR_INBOX": "/mnt/claude-monitor-inbox"}' in out
    code, out, _ = dc("link", answer="n")
    assert code == app.EXIT_NOT_CONFIRMED and "Nothing was changed." in out and not is_link(link)
    code, out, _ = dc("link", answer="y")
    assert code == 0 and "not affiliated" in out and "Rebuild the dev containers" in out
    assert link.resolve() == (tmp_path / "inbox").resolve()
    code, out, _ = dc("link")
    assert code == 0 and "Nothing to change." in out
    code, out, _ = dc("show")
    assert f"points at the inbox {tmp_path / 'inbox'}" in out
    code, out, _ = dc("unlink", "--yes")
    assert code == 0 and "Removed." in out and not is_link(link) and (tmp_path / "inbox").is_dir()
    code, out, _ = dc("unlink")
    assert code == 0 and "No link for dev containers" in out and "Nothing to change." in out


@pytest.mark.usefixtures("folder_links")
def test_devcontainer_show_names_what_is_wrong(tmp_path, home):
    link = tmp_path / "claude-config" / "claude-monitor" / "inbox"
    link.parent.mkdir(parents=True)
    make_link(link, tmp_path / "gone")
    assert "which does not exist: a container that mounts it does not start" in dc("show")[1]
    link.unlink()
    link.mkdir()
    assert "a plain folder" in dc("show")[1]
    link.rmdir()
    link.write_text("x", encoding="utf-8")
    out = dc("show")[1]
    assert "something else is there" in out and f"source={link.as_posix()},target=" in out


@pytest.mark.usefixtures("folder_links")
def test_devcontainer_link_finds_the_inbox_the_mod_uses(tmp_path, monkeypatch):
    config = tmp_path / "claude-config"
    link = config / "claude-monitor" / "inbox"
    assert dc("link", "--inbox", str(tmp_path / "given"), "--yes")[0] == 0
    assert link.resolve() == (tmp_path / "given").resolve()
    monkeypatch.delenv("CLAUDE_MONITOR_INBOX")
    monkeypatch.setattr(app.paths, "bridge_inbox", lambda: tmp_path / "system")  # what WSL finds through /mnt/c
    assert dc("link", "--yes")[0] == 0 and link.resolve() == (tmp_path / "system").resolve()
    recorded = tmp_path / "recorded"
    (config / "claude-monitor" / "bridge.json").write_text(json.dumps({"inbox": str(recorded)}), encoding="utf-8")
    assert dc("link", "--yes")[0] == 0 and link.resolve() == recorded.resolve()


@pytest.mark.usefixtures("folder_links")
def test_devcontainer_link_refuses_the_path_inside_a_container(monkeypatch):
    monkeypatch.setenv("CLAUDE_MONITOR_INBOX", "/mnt/claude-monitor-inbox")
    code, _, err = dc("link", "--yes")
    assert code == app.EXIT_ERROR and "not in a container" in err


def test_the_mod_command_points_at_dev_containers():
    assert "claude-monitor devcontainer show" in run("mod")[1]


def test_devcontainer_on_windows_points_to_wsl(tmp_path):
    for argv, want in ((["show"], 0), (["link", "--yes"], app.EXIT_ERROR), (["unlink", "--yes"], app.EXIT_ERROR)):
        out, err = io.StringIO(), io.StringIO()
        code = app.main(["devcontainer", *argv], out=out, err=err, platform="win32")
        assert code == want and "start from WSL" in out.getvalue() + err.getvalue()
    assert not (tmp_path / "claude-config").exists()
