"""The bridge installer (adapters.bridge.installer), always on temporary Claude Code configuration folders."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from claude_monitor.adapters.bridge import installer
from claude_monitor.adapters.bridge.installer import POSIX, POWERSHELL, BridgeError

STAMP = "20261222-120000"
BASH = shutil.which("bash") if sys.platform != "win32" else None


def settings_file(config, data):
    config.mkdir(parents=True, exist_ok=True)
    (config / "settings.json").write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")


def read_settings(config):
    return json.loads((config / "settings.json").read_text(encoding="utf-8"))


def test_commands_for_each_shell(tmp_path):
    posix = installer.status_line_command(tmp_path / "it's", "/mnt/c/In box", POSIX)
    assert posix == f"sh '{(tmp_path / 'it').as_posix()}'\\''s/claude-monitor/bridge.sh' statusline '/mnt/c/In box'"
    chained = installer.status_line_command(tmp_path, "/x", POSIX, "~/.claude/mine.sh")
    assert chained.endswith(" statusline '/x' --pass | { ~/.claude/mine.sh\n}")
    ps = installer.status_line_command(tmp_path, "C:/Users/me/AppData/Local/In", POWERSHELL, "bash mine.sh")
    assert ps.startswith('powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "')
    assert ps.endswith('bridge.ps1" statusline "C:/Users/me/AppData/Local/In" -Pass | bash mine.sh')
    for bad in ('C:/a"b', "C:/$x"):
        with pytest.raises(BridgeError):
            installer.status_line_command(tmp_path, bad, POWERSHELL)
    with pytest.raises(BridgeError):
        installer.status_line_command(tmp_path, "/x", "fish")


@pytest.mark.parametrize("previous", ["a; b", "a && b", "a || b", "a | b", "a\nb"])
def test_powershell_refuses_to_chain_a_command_of_several_statements(tmp_path, previous):
    with pytest.raises(BridgeError, match="script file"):
        installer.status_line_command(tmp_path, "C:/in", POWERSHELL, previous)


def test_the_chained_command_is_read_back():
    posix = installer.status_line_command(Path("/c"), "/x", POSIX, "input=$(cat); echo $input # note")
    assert installer.chained_command(posix) == "input=$(cat); echo $input # note"
    ps = installer.status_line_command(Path("C:/c"), "C:/x", POWERSHELL, "node line.js")
    assert installer.chained_command(ps) == "node line.js"
    assert installer.chained_command("sh bridge.sh statusline '/x'") is None
    assert installer.chained_command("sh x --pass |   ") is None
    assert installer.chained_command("sh x --pass | mine.sh") == "mine.sh"  # an older or a hand-written form


@pytest.mark.skipif(BASH is None, reason="needs bash")
def test_a_chained_command_of_several_statements_gets_the_input(tmp_path):
    """What a plain pipe gets wrong: an assignment in the first statement runs in the pipe's subshell."""
    previous = 'input=$(cat); printf "M:%s" "$(printf %s "$input" | wc -c | tr -d " ")" # a comment'
    command = installer.status_line_command(tmp_path, str(tmp_path / "inbox"), POSIX, previous)
    (tmp_path / "claude-monitor").mkdir()
    (tmp_path / "claude-monitor" / "bridge.sh").write_text(installer.SCRIPTS["bridge.sh"], encoding="utf-8")
    data = b'{"session_id": "s-1", "x": 1}'
    done = subprocess.run([BASH, "-c", command], input=data, capture_output=True, timeout=30)
    assert done.stdout.decode() == f"M:{len(data)}"


def test_install_into_an_empty_folder(tmp_path):
    config = tmp_path / ".claude"
    plan = installer.plan_install(config, "/inbox", POSIX, STAMP)
    assert plan.backup is None and plan.previous is None and plan.warnings == []
    text = "\n".join(plan.describe())
    assert "settings.json is new" in text and "/inbox" in text and "Shell: posix" in text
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
    assert line["command"].endswith("--pass | { ~/.claude/mine.sh\n}")
    assert line["padding"] == 2 and line["refreshInterval"] == 5
    assert json.loads(plan.backup.read_text(encoding="utf-8"))["statusLine"] == mine
    assert installer.inspect(config).chained == "~/.claude/mine.sh"


def test_reinstall_keeps_the_chain_and_the_fields_as_they_are_now(tmp_path):
    config = tmp_path / ".claude"
    settings_file(config, {"statusLine": {"type": "command", "command": "mine.sh", "padding": 2}})
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    settings = read_settings(config)
    settings["statusLine"]["refreshInterval"] = 10  # the person tunes the bridge's status line afterwards
    settings_file(config, settings)
    again = installer.plan_install(config, "/new-inbox", POWERSHELL, STAMP + "b")
    assert again.warnings == []
    again.apply()
    line = read_settings(config)["statusLine"]
    assert line["command"].count("mine.sh") == 1 and line["command"].endswith("-Pass | mine.sh")
    assert line["padding"] == 2 and line["refreshInterval"] == 10
    assert installer.inspect(config).inbox == "/new-inbox"
    installer.plan_uninstall(config, STAMP + "u").apply()
    assert read_settings(config)["statusLine"] == {"type": "command", "command": "mine.sh", "padding": 2}


def test_an_edited_chain_and_a_lost_state_file_lose_nothing(tmp_path):
    config = tmp_path / ".claude"
    settings_file(config, {"statusLine": {"type": "command", "command": "mine.sh", "padding": 1}})
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    settings = read_settings(config)
    settings["statusLine"]["command"] = settings["statusLine"]["command"].replace("mine.sh", "mine-v2.sh")
    settings_file(config, settings)
    plan = installer.plan_install(config, "/inbox", POSIX, STAMP + "b")
    assert plan.previous == {"type": "command", "command": "mine-v2.sh", "padding": 1}
    assert any("edited" in w for w in plan.warnings)
    (config / "claude-monitor" / "bridge.json").unlink()
    gone = installer.plan_uninstall(config, STAMP + "u")
    assert any("missing or broken" in w for w in gone.warnings)
    assert gone.settings["statusLine"] == {"type": "command", "command": "mine-v2.sh"}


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


def test_nothing_to_uninstall(tmp_path):
    plan = installer.plan_uninstall(tmp_path / ".claude", STAMP)
    assert not plan.changes_anything and plan.describe() == []


def test_restoring_settings_without_a_backup(tmp_path):
    config = tmp_path / ".claude"
    config.mkdir()
    plan = installer.UninstallPlan(config, {"a": 1}, None, [])
    plan.apply()
    assert read_settings(config) == {"a": 1}


def test_a_broken_settings_file_is_never_touched(tmp_path):
    config = tmp_path / ".claude"
    settings_file(config, "{not json")
    with pytest.raises(BridgeError, match="not valid JSON"):
        installer.plan_install(config, "/inbox", POSIX, STAMP)
    settings_file(config, "[1, 2]")
    with pytest.raises(BridgeError, match="JSON object"):
        installer.plan_uninstall(config, STAMP)
    assert (config / "settings.json").read_text(encoding="utf-8") == "[1, 2]"
    (config / "settings.json").write_bytes(b"\xff\xfe{")
    with pytest.raises(BridgeError, match="cannot read"):
        installer.load_settings(config / "settings.json")


def test_a_byte_order_mark_is_accepted(tmp_path):
    config = tmp_path / ".claude"
    config.mkdir()
    (config / "settings.json").write_text('{"theme": "dark"}', encoding="utf-8-sig")
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    assert read_settings(config)["theme"] == "dark"


def test_a_settings_file_changed_after_the_plan_is_not_overwritten(tmp_path):
    config = tmp_path / ".claude"
    settings_file(config, {"theme": "dark"})
    plan = installer.plan_install(config, "/inbox", POSIX, STAMP)
    settings_file(config, {"theme": "dark", "permissions": {"allow": ["Bash(ls)"]}})  # Claude Code wrote meanwhile
    with pytest.raises(BridgeError, match="changed since the plan"):
        plan.apply()
    assert not (config / "claude-monitor").exists() and "statusLine" not in read_settings(config)
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    removal = installer.plan_uninstall(config, STAMP + "u")
    settings_file(config, {**read_settings(config), "x": 1})
    with pytest.raises(BridgeError):
        removal.apply()


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need privileges on Windows")
def test_a_symlinked_settings_file_stays_a_link_with_its_mode(tmp_path):
    config = tmp_path / ".claude"
    config.mkdir()
    dotfiles = tmp_path / "dotfiles" / "settings.json"
    dotfiles.parent.mkdir()
    dotfiles.write_text('{"theme": "dark"}', encoding="utf-8")
    os.chmod(dotfiles, 0o640)
    (config / "settings.json").symlink_to(dotfiles)
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    assert (config / "settings.json").is_symlink()
    assert "statusLine" in json.loads(dotfiles.read_text(encoding="utf-8"))
    assert dotfiles.stat().st_mode & 0o777 == 0o640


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


def test_is_ours_names_this_folders_bridge_script(tmp_path):
    config = Path("/home/me/.claude")
    for shell in (POSIX, POWERSHELL):
        command = installer.status_line_command(config, "/home/me/inbox", shell, "mine.sh")
        assert installer.is_ours({"command": command}, config)
    quoted_folder = Path("/home/it's/.claude")
    quoted = installer.status_line_command(quoted_folder, "/inbox", POSIX)
    assert installer.is_ours({"command": quoted}, quoted_folder)
    for edited in (  # hand edits of the installed command are still the bridge
        "bash '/home/me/.claude/claude-monitor/bridge.sh' statusline '/x' --pass | { mine.sh\n}",
        "LANG=C sh /home/me/.claude/claude-monitor/bridge.sh statusline /x",
    ):
        assert installer.is_ours({"command": edited}, config), edited
    windows = Path("C:/Users/me/.claude")
    assert installer.is_ours({"command": r"sh 'C:\Users\me\.claude\claude-monitor\bridge.sh' statusline 'x'"}, windows)
    for other in (
        "python3 ~/src/claude-monitor/bridge.py",  # another program in a claude-monitor folder
        "sh /home/other/.claude/claude-monitor/bridge.sh statusline /x",  # another configuration folder's
        "mine.sh",
    ):
        assert not installer.is_ours({"command": other}, config), other
    assert not installer.is_ours("x", config) and not installer.is_ours({}, config)


def test_a_hand_edited_bridge_is_reinstalled_without_running_twice(tmp_path):
    config = tmp_path / ".claude"
    settings_file(config, {"statusLine": {"type": "command", "command": "mine.sh"}})
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    settings = read_settings(config)
    settings["statusLine"]["command"] = "bash" + settings["statusLine"]["command"].removeprefix("sh")
    settings_file(config, settings)
    plan = installer.plan_install(config, "/inbox", POSIX, STAMP + "b")
    assert plan.previous["command"] == "mine.sh"
    assert plan.settings["statusLine"]["command"].count("bridge.sh") == 1
    removal = installer.plan_uninstall(config, STAMP + "u")
    assert removal.settings["statusLine"]["command"] == "mine.sh" and len(removal.files) == 3


def test_a_bridge_command_not_recognised_keeps_its_scripts_on_uninstall(tmp_path):
    config = tmp_path / ".claude"
    installer.plan_install(config, "/inbox", POSIX, STAMP).apply()
    odd = {"type": "command", "command": "sh ~/.claude/claude-monitor/bridge.sh statusline /inbox --pass | mine.sh"}
    settings_file(config, {"statusLine": odd})
    plan = installer.plan_uninstall(config, STAMP + "u")
    assert plan.settings is None and plan.files == [] and not plan.changes_anything
    assert any("not recognised here" in w for w in plan.warnings)
    plan.apply()
    assert (config / "claude-monitor" / "bridge.sh").exists() and read_settings(config)["statusLine"] == odd


def test_an_unrelated_claude_monitor_status_line_is_kept_and_chained(tmp_path):
    config = tmp_path / ".claude"
    theirs = {"type": "command", "command": "python3 ~/src/claude-monitor/bridge.py"}
    settings_file(config, {"statusLine": theirs})
    plan = installer.plan_install(config, "/inbox", POSIX, STAMP)
    assert plan.previous == theirs
    plan.apply()
    assert installer.plan_uninstall(config, STAMP + "u").settings["statusLine"] == theirs


@pytest.mark.parametrize("number", ["1e400", "-1e400", "NaN", "Infinity", "-Infinity"])
def test_numbers_json_cannot_write_back_are_refused(tmp_path, number):
    config = tmp_path / ".claude"
    settings_file(config, f'{{"x": {number}}}')
    with pytest.raises(BridgeError, match="not valid JSON"):
        installer.plan_install(config, "/inbox", POSIX, STAMP)
    settings_file(config, '{"x": 1.5e300, "y": 2}')
    assert installer.load_settings(config / "settings.json") == {"x": 1.5e300, "y": 2}


def test_two_changes_in_the_same_second_keep_both_backups(tmp_path):
    config = tmp_path / ".claude"
    settings_file(config, {"theme": "dark"})
    first = installer.plan_install(config, "/inbox", POSIX, STAMP)
    first.apply()
    second = installer.plan_uninstall(config, STAMP)  # the same stamp: the same wanted name
    second.apply()
    assert first.backup.name == f"settings.json.claude-monitor-{STAMP}.bak"
    assert second.backup.name == f"settings.json.claude-monitor-{STAMP}-2.bak"
    assert json.loads(first.backup.read_text(encoding="utf-8")) == {"theme": "dark"}  # the pre-install one survives
    assert "statusLine" in json.loads(second.backup.read_text(encoding="utf-8"))


def test_too_many_backups(tmp_path, monkeypatch):
    source = tmp_path / "settings.json"
    source.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(installer, "open", lambda *a, **k: (_ for _ in ()).throw(FileExistsError()), raising=False)
    with pytest.raises(BridgeError, match="too many backups"):
        installer._backup(source, tmp_path / "x.bak")
