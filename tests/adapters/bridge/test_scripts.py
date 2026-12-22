"""The bridge scripts themselves, run the way Claude Code runs a status line command: JSON on standard input.

bridge.sh runs wherever a POSIX shell exists; bridge.ps1 runs on Windows only (Windows PowerShell)."""

import json
import os
import shutil
import subprocess
import sys

import pytest

from claude_monitor.adapters.bridge.scripts import SCRIPTS
from tests.factories import status_line_json

SH = shutil.which("sh")
POWERSHELL = shutil.which("powershell.exe") if sys.platform == "win32" else None


def install(tmp_path, name):
    path = tmp_path / name
    path.write_text(SCRIPTS[name], encoding="utf-8", newline="\n")
    return path


def run_sh(script, *args, data: bytes, env=None):
    return subprocess.run([SH, str(script), *args], input=data, capture_output=True, timeout=30, env=env)


@pytest.mark.skipif(SH is None or sys.platform == "win32", reason="needs a POSIX shell")
def test_the_shell_bridge_saves_the_json_and_prints_nothing(tmp_path):
    script = install(tmp_path, "bridge.sh")
    data = json.dumps(status_line_json("abc-123"), ensure_ascii=False).encode() + "\n  (日本語)\n".encode()
    env = {k: v for k, v in os.environ.items() if k != "WSL_DISTRO_NAME"}
    done = run_sh(script, "statusline", str(tmp_path / "inbox"), data=data, env=env)
    assert done.returncode == 0 and done.stdout == b""
    files = list((tmp_path / "inbox" / "statusline").iterdir())
    assert [f.name for f in files] == [f"{os.uname().sysname.lower()}--abc-123.json"]
    assert files[0].read_bytes() == data  # unchanged, trailing newline and non-ASCII text included


@pytest.mark.skipif(SH is None or sys.platform == "win32", reason="needs a POSIX shell")
def test_the_shell_bridge_passes_the_json_on_and_names_the_wsl_distribution(tmp_path):
    script = install(tmp_path, "bridge.sh")
    data = json.dumps(status_line_json("s-1")).encode()
    env = {**os.environ, "WSL_DISTRO_NAME": "Ubuntu 24.04"}
    piped = subprocess.run(
        f"{SH} '{script}' statusline '{tmp_path / 'inbox'}' --pass | wc -c",
        shell=True,
        input=data,
        capture_output=True,
        timeout=30,
        env=env,
    )
    assert int(piped.stdout.strip()) == len(data)  # the next command in the pipe gets the same bytes
    assert (tmp_path / "inbox" / "statusline" / "wsl-Ubuntu_24.04--s-1.json").read_bytes() == data


@pytest.mark.skipif(SH is None or sys.platform == "win32", reason="needs a POSIX shell")
def test_the_shell_bridge_without_a_session_or_with_a_wrong_mode(tmp_path):
    script = install(tmp_path, "bridge.sh")
    done = run_sh(script, "statusline", str(tmp_path / "inbox"), data=b'{"session_id": "../../x"}')
    assert done.returncode == 0
    assert [f.name.split("--")[1] for f in (tmp_path / "inbox" / "statusline").iterdir()] == ["unknown.json"]
    other = run_sh(script, "hook", str(tmp_path / "other"), data=b"{}")
    assert other.returncode == 0 and not (tmp_path / "other").exists()
    blocked = tmp_path / "blocked"
    blocked.write_text("a file, not a folder")
    assert run_sh(script, "statusline", str(blocked), data=b"{}").returncode == 0  # never fails the status line


@pytest.mark.skipif(POWERSHELL is None, reason="Windows PowerShell only")
def test_the_powershell_bridge_saves_and_passes_the_raw_bytes(tmp_path):  # pragma: no cover - Windows only
    script = install(tmp_path, "bridge.ps1")
    data = json.dumps(status_line_json("w-1"), ensure_ascii=False).encode() + "(日本語)".encode()
    base = [POWERSHELL, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    done = subprocess.run([*base, "statusline", str(tmp_path / "inbox")], input=data, capture_output=True, timeout=60)
    assert done.returncode == 0 and done.stdout == b""
    target = tmp_path / "inbox" / "statusline" / "windows--w-1.json"
    assert target.read_bytes() == data
    again = subprocess.run(
        [*base, "statusline", str(tmp_path / "inbox"), "-Pass"], input=data[:-3], capture_output=True
    )
    assert again.stdout == data[:-3] and target.read_bytes() == data[:-3]  # replaced in place


@pytest.mark.skipif(SH is None or sys.platform == "win32", reason="needs a POSIX shell")
def test_the_shell_bridge_takes_the_first_session_id_keeps_files_private_and_skips_empty_input(tmp_path):
    script = install(tmp_path, "bridge.sh")
    data = b'{"session_id": "top-level", "agent": {"session_id": "inner"}}'
    env = {k: v for k, v in os.environ.items() if k != "WSL_DISTRO_NAME"}
    assert run_sh(script, "statusline", str(tmp_path / "inbox"), data=data, env=env).returncode == 0
    (saved,) = (tmp_path / "inbox" / "statusline").iterdir()
    assert saved.name.endswith("--top-level.json")
    assert saved.stat().st_mode & 0o077 == 0 and saved.parent.stat().st_mode & 0o077 == 0  # umask 077
    empty = run_sh(script, "statusline", str(tmp_path / "empty"), "--pass", data=b"")
    assert empty.returncode == 0 and empty.stdout == b"" and not (tmp_path / "empty").exists()


@pytest.mark.skipif(SH is None or sys.platform == "win32", reason="needs a POSIX shell")
def test_the_shell_bridge_calls_git_bash_windows(tmp_path):
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "uname").write_text("#!/bin/sh\necho MINGW64_NT-10.0-26300\n", encoding="utf-8")
    (fake / "uname").chmod(0o755)
    script = install(tmp_path, "bridge.sh")
    env = {k: v for k, v in os.environ.items() if k != "WSL_DISTRO_NAME"}
    env["PATH"] = f"{fake}{os.pathsep}{env['PATH']}"
    run_sh(script, "statusline", str(tmp_path / "inbox"), data=b'{"session_id": "g-1"}', env=env)
    assert [f.name for f in (tmp_path / "inbox" / "statusline").iterdir()] == ["windows--g-1.json"]
