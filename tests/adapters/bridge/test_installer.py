"""The bridge installer (adapters.bridge.installer), always on temporary Claude Code configuration folders."""

import json

import pytest

from claude_monitor.adapters.bridge import installer
from claude_monitor.adapters.bridge.installer import POSIX, POWERSHELL, BridgeError

STAMP = "20261222-120000"


def settings_file(config, data):
    config.mkdir(parents=True, exist_ok=True)
    (config / "settings.json").write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")


def read_settings(config):
    return json.loads((config / "settings.json").read_text(encoding="utf-8"))


def test_commands_for_each_shell(tmp_path):
    posix = installer.status_line_command(tmp_path / "it's", "/mnt/c/In box", POSIX)
    assert posix == f"sh '{(tmp_path / 'it').as_posix()}'\\''s/claude-monitor/bridge.sh' statusline '/mnt/c/In box'"
    chained = installer.status_line_command(tmp_path, "/x", POSIX, "~/.claude/mine.sh")
    assert chained.endswith(" statusline '/x' --pass | ~/.claude/mine.sh")
    ps = installer.status_line_command(tmp_path, "C:/Users/me/AppData/Local/In", POWERSHELL, "bash mine.sh")
    assert ps.startswith('powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "')
    assert ps.endswith('bridge.ps1" statusline "C:/Users/me/AppData/Local/In" -Pass | bash mine.sh')
    with pytest.raises(BridgeError):
        installer.status_line_command(tmp_path, 'C:/a"b', POWERSHELL)
    with pytest.raises(BridgeError):
        installer.status_line_command(tmp_path, "C:/$x", POWERSHELL)
    with pytest.raises(BridgeError):
        installer.status_line_command(tmp_path, "/x", "fish")


def test_install_into_an_empty_folder(tmp_path):
    config = tmp_path / ".claude"
    plan = installer.plan_install(config, "/inbox", POSIX, STAMP)
    assert plan.backup is None and plan.previous is None and plan.warnings == []
    text = "\n".join(plan.describe())
    assert "settings.json is new" in text and "/inbox" in text
    assert not config.exists()  # nothing written before apply
    plan.apply()
    settings = read_settings(config)
    assert (
        settings["statusLine"]["type"] == "command" and "claude-monitor/bridge.sh" in settings["statusLine"]["command"]
    )
    folder = config / "claude-monitor"
    assert {p.name for p in folder.iterdir()} == {"bridge.sh", "bridge.ps1", "bridge.json"}
    state = json.loads((folder / "bridge.json").read_text(encoding="utf-8"))
    assert state["inbox"] == "/inbox" and state["previous_status_line"] is None and state["shell"] == POSIX
    status = installer.inspect(config)
    assert status.installed and status.inbox == "/inbox" and status.chained is None


def test_install_keeps_the_settings_and_chains_the_status_line(tmp_path):
    config = tmp_path / ".claude"
    mine = {"type": "command", "command": "~/.claude/mine.sh", "padding": 2, "refreshInterval": 5}
    settings_file(config, {"model": "x", "hooks": {"PreToolUse": []}, "statusLine": mine})
    plan = installer.plan_install(config, "/inbox", POSIX, STAMP)
    assert plan.previous == mine and plan.backup.name == f"settings.json.claude-monitor-{STAMP}.bak"
    assert "Your status line is kept" in "\n".join(plan.describe())
    plan.apply()
    settings = read_settings(config)
    assert settings["model"] == "x" and settings["hooks"] == {"PreToolUse": []}
    line = settings["statusLine"]
    assert (
        line["command"].endswith("--pass | ~/.claude/mine.sh") and line["padding"] == 2 and line["refreshInterval"] == 5
    )
    assert json.loads(plan.backup.read_text(encoding="utf-8"))["statusLine"] == mine
    assert installer.inspect(config).chained == "~/.claude/mine.sh"

    again = installer.plan_install(config, "/new-inbox", POWERSHELL, STAMP + "b")  # reinstall: chain stays
    again.apply()
    line = read_settings(config)["statusLine"]
    assert line["command"].count("mine.sh") == 1 and "-Pass | ~/.claude/mine.sh" in line["command"]
    assert installer.inspect(config).inbox == "/new-inbox"


def test_uninstall_restores_the_previous_status_line(tmp_path):
    config = tmp_path / ".claude"
    mine = {"type": "command", "command": "mine.sh"}
    settings_file(config, {"statusLine": mine, "env": {"A": "1"}})
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    plan = installer.plan_uninstall(config, STAMP + "u")
    assert plan.changes_anything and "statusLine becomes: mine.sh" in "\n".join(plan.describe())
    plan.apply()
    assert read_settings(config) == {"statusLine": mine, "env": {"A": "1"}}
    assert not (config / "claude-monitor").exists()
    assert not installer.inspect(config).installed and installer.inspect(config).command == "mine.sh"


def test_uninstall_without_a_previous_status_line_removes_the_key(tmp_path):
    config = tmp_path / ".claude"
    settings_file(config, {"theme": "dark"})
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    plan = installer.plan_uninstall(config, STAMP + "u")
    assert "(removed)" in "\n".join(plan.describe())
    plan.apply()
    assert read_settings(config) == {"theme": "dark"}


def test_uninstall_leaves_a_status_line_changed_since(tmp_path):
    config = tmp_path / ".claude"
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    settings_file(config, {"statusLine": {"type": "command", "command": "other.sh"}})
    (config / "claude-monitor" / "extra.txt").write_text("keep", encoding="utf-8")
    plan = installer.plan_uninstall(config, STAMP + "u")
    assert plan.settings is None and plan.backup is None and len(plan.files) == 3
    assert "left as it is" in "\n".join(plan.describe())
    plan.apply()
    assert read_settings(config)["statusLine"]["command"] == "other.sh"
    assert (config / "claude-monitor" / "extra.txt").exists()  # someone else's file: the folder stays


def test_restoring_settings_without_a_backup(tmp_path):
    config = tmp_path / ".claude"
    config.mkdir()
    plan = installer.UninstallPlan(config, {"a": 1}, None, [])
    plan.apply()
    assert read_settings(config) == {"a": 1}


def test_nothing_to_uninstall(tmp_path):
    plan = installer.plan_uninstall(tmp_path / ".claude", STAMP)
    assert not plan.changes_anything and plan.describe() == []


def test_a_broken_settings_file_is_never_touched(tmp_path):
    config = tmp_path / ".claude"
    settings_file(config, "{not json")
    with pytest.raises(BridgeError, match="not valid JSON"):
        installer.plan_install(config, "/inbox", POSIX, STAMP)
    settings_file(config, "[1, 2]")
    with pytest.raises(BridgeError, match="JSON object"):
        installer.plan_uninstall(config, STAMP)
    assert (config / "settings.json").read_text(encoding="utf-8") == "[1, 2]"


def test_warnings(tmp_path):
    config = tmp_path / ".claude"
    settings_file(config, {"disableAllHooks": True, "statusLine": "odd"})
    plan = installer.plan_install(config, "/inbox", POSIX, STAMP)
    assert len(plan.warnings) == 2 and "Note: disableAllHooks" in "\n".join(plan.describe())


def test_a_broken_state_file_and_a_failed_write(tmp_path, monkeypatch):
    config = tmp_path / ".claude"
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    (config / "claude-monitor" / "bridge.json").write_text("[]", encoding="utf-8")
    assert installer.load_state(config) is None
    (config / "claude-monitor" / "bridge.json").write_text("{", encoding="utf-8")
    assert installer.load_state(config) is None and installer.inspect(config).inbox is None
    plan = installer.plan_install(config, "/inbox", POSIX, STAMP)
    assert plan.previous is None

    def fail(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(installer.os, "replace", fail)
    with pytest.raises(OSError):
        plan.apply()
    assert not list(config.glob(".settings.json.*.tmp"))  # the temporary file is cleaned up


def test_is_ours():
    assert installer.is_ours({"command": "sh 'C:\\Users\\me\\.claude\\claude-monitor\\bridge.sh' statusline x"})
    assert not installer.is_ours({"command": "mine.sh"}) and not installer.is_ours("x")
