"""The link for dev containers (adapters.bridge.devcontainer), always on temporary folders."""

import json
import os
from pathlib import Path

import pytest

from claude_monitor.adapters.bridge import devcontainer
from claude_monitor.adapters.bridge.devcontainer import CONTAINER_INBOX
from claude_monitor.adapters.bridge.installer import BridgeError
from tests.links import folder_links, is_link, make_link  # noqa: F401 - folder_links is a fixture

pytestmark = pytest.mark.usefixtures("folder_links")


@pytest.fixture
def config(tmp_path):
    return tmp_path / "home" / ".claude"


@pytest.fixture
def inbox(tmp_path):
    return tmp_path / "windows" / "ClaudeMonitorStreamDock" / "inbox"


def link(config):
    return config / "claude-monitor" / "inbox"


def test_what_is_at_the_links_place(config, inbox):
    assert devcontainer.inspect_link(config).kind == "missing"
    link(config).parent.mkdir(parents=True)
    make_link(link(config), inbox)
    st = devcontainer.inspect_link(config)
    assert (st.kind, st.target, st.working) == ("link", str(inbox), False)  # the inbox does not exist yet
    inbox.mkdir(parents=True)
    assert devcontainer.inspect_link(config).working
    link(config).unlink()
    link(config).mkdir()
    assert devcontainer.inspect_link(config) == devcontainer.LinkStatus(link(config), "folder")
    link(config).rmdir()
    link(config).write_text("x", encoding="utf-8")
    assert devcontainer.inspect_link(config).kind == "other"


def test_link_makes_the_link_and_the_missing_inbox(config, inbox):
    plan = devcontainer.plan_link(config, inbox)
    assert plan.changes_anything and plan.create_target
    assert plan.describe() == [
        f"Link for dev containers: {link(config)}",
        f"  points at the inbox: {inbox}",
        f"Create the inbox folder (missing so far): {inbox}",
    ]
    plan.apply()
    assert is_link(link(config)) and link(config).resolve() == inbox.resolve() and inbox.is_dir()
    (link(config) / "mod").mkdir()  # writing through the link lands in the inbox
    assert (inbox / "mod").is_dir()
    assert not list(link(config).parent.glob(".inbox.*.tmp"))
    assert not devcontainer.plan_link(config, inbox).changes_anything


def test_link_replaces_a_link_to_another_inbox(config, inbox, tmp_path):
    old = tmp_path / "old-inbox"
    old.mkdir()
    link(config).parent.mkdir(parents=True)
    make_link(link(config), old)
    inbox.mkdir(parents=True)
    plan = devcontainer.plan_link(config, inbox)
    assert plan.changes_anything and not plan.create_target
    assert f"  replaces the link to: {old}" in plan.describe()
    plan.apply()
    assert link(config).resolve() == inbox.resolve() and old.is_dir()


def test_an_old_link_goes_first_where_it_cannot_be_replaced_in_one_step(config, inbox, tmp_path, monkeypatch):
    """Windows: os.replace refuses to replace a link to a folder."""
    old = tmp_path / "old-inbox"
    old.mkdir()
    link(config).parent.mkdir(parents=True)
    make_link(link(config), old)
    replace = os.replace

    def like_windows(source, target):
        if is_link(Path(target)):
            raise PermissionError("Access is denied")
        replace(source, target)

    monkeypatch.setattr(devcontainer.os, "replace", like_windows)
    devcontainer.plan_link(config, inbox).apply()
    assert link(config).resolve() == inbox.resolve() and old.is_dir()


def test_a_link_to_the_inbox_that_was_deleted_is_mended(config, inbox):
    link(config).parent.mkdir(parents=True)
    make_link(link(config), inbox)
    plan = devcontainer.plan_link(config, inbox)
    assert plan.changes_anything and plan.create_target
    plan.apply()
    assert devcontainer.inspect_link(config).working


def test_link_replaces_a_folder_a_container_made_before_it(config, inbox):
    folder = link(config)
    (folder / "mod").mkdir(parents=True)
    (folder / "statusline").mkdir()
    (folder / "mod" / "a.json").write_text("{}", encoding="utf-8")
    (folder / "mod" / ".a.1.tmp").write_text("", encoding="utf-8")
    plan = devcontainer.plan_link(config, inbox)
    assert sorted(p.name for p in plan.leftovers) == [".a.1.tmp", "a.json"]
    assert any("replaces the folder there" in line and "2 inbox file(s)" in line for line in plan.describe())
    plan.apply()
    assert is_link(folder) and not (inbox / "mod").exists()


def test_link_replaces_an_empty_folder(config, inbox):
    link(config).mkdir(parents=True)
    plan = devcontainer.plan_link(config, inbox)
    assert plan.leftovers == []
    plan.apply()
    assert devcontainer.inspect_link(config).working


@pytest.mark.parametrize(
    "make",
    [
        lambda f: (f / "notes.txt").write_text("mine", encoding="utf-8"),
        lambda f: (f / "mod" / "deeper").mkdir(parents=True),
        lambda f: (f / "mod").mkdir() or (f / "mod" / "a.txt").write_text("x", encoding="utf-8"),
        lambda f: (f / "statusline").write_text("not a folder", encoding="utf-8"),
        lambda f: (f / "mod").mkdir() or make_link(f / "mod" / "a.json", f),
        lambda f: (f / "other").mkdir(),
    ],
)
def test_link_leaves_a_folder_with_anything_else_alone(config, inbox, make):
    link(config).mkdir(parents=True)
    make(link(config))
    with pytest.raises(BridgeError, match="other things in it"):
        devcontainer.plan_link(config, inbox)
    assert link(config).is_dir() and not is_link(link(config))


def test_link_refuses_what_cannot_be_right(config, inbox):
    with pytest.raises(BridgeError, match="not an absolute path"):
        devcontainer.plan_link(config, Path("relative/inbox"))
    with pytest.raises(BridgeError, match="inside a dev container"):
        devcontainer.plan_link(config, Path(CONTAINER_INBOX))
    with pytest.raises(BridgeError, match="the link itself"):
        devcontainer.plan_link(config, link(config))
    with pytest.raises(BridgeError, match="the link itself"):
        devcontainer.plan_link(config, link(config) / "mod")
    inbox.parent.mkdir(parents=True)
    inbox.write_text("a file", encoding="utf-8")
    with pytest.raises(BridgeError, match="not a folder"):
        devcontainer.plan_link(config, inbox)
    inbox.unlink()
    link(config).parent.mkdir(parents=True)
    link(config).write_text("a file", encoding="utf-8")
    with pytest.raises(BridgeError, match="not a link or a folder"):
        devcontainer.plan_link(config, inbox)


def test_link_changes_nothing_when_the_place_changed_after_the_plan(config, inbox):
    plan = devcontainer.plan_link(config, inbox)
    link(config).mkdir(parents=True)
    with pytest.raises(BridgeError, match="changed since the plan"):
        plan.apply()
    assert not inbox.exists() and not is_link(link(config))


def test_unlink_removes_only_the_link(config, inbox):
    devcontainer.plan_link(config, inbox).apply()
    (config / "claude-monitor" / "bridge.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    plan = devcontainer.plan_unlink(config)
    assert plan.changes_anything
    assert plan.describe()[0] == f"Delete the link for dev containers: {link(config)} (to {inbox})"
    plan.apply()
    assert not is_link(link(config)) and inbox.is_dir() and (config / "claude-monitor" / "bridge.sh").exists()


def test_unlink_removes_the_folder_it_leaves_empty(config, inbox):
    devcontainer.plan_link(config, inbox).apply()
    devcontainer.plan_unlink(config).apply()
    assert not (config / "claude-monitor").exists() and inbox.is_dir()


def test_unlink_without_a_link(config, inbox):
    plan = devcontainer.plan_unlink(config)
    assert not plan.changes_anything and plan.describe() == [f"No link for dev containers at {link(config)}."]
    link(config).mkdir(parents=True)
    plan = devcontainer.plan_unlink(config)
    assert not plan.changes_anything and plan.describe() == [f"{link(config)} is not a link; it is left as it is."]


def test_unlink_changes_nothing_when_the_link_changed_after_the_plan(config, inbox, tmp_path):
    devcontainer.plan_link(config, inbox).apply()
    plan = devcontainer.plan_unlink(config)
    link(config).unlink()
    make_link(link(config), tmp_path)
    with pytest.raises(BridgeError, match="changed since the plan"):
        plan.apply()
    assert is_link(link(config))


def test_the_lines_a_project_needs(tmp_path):
    home = tmp_path / "home"
    lines = devcontainer.snippet(home / ".claude", home)
    members = json.loads("{" + "".join(lines) + "}")
    source = "${localEnv:HOME}/.claude/claude-monitor/inbox"
    assert members == {
        "initializeCommand": f'mkdir -p "{source}"',
        "mounts": [f"source={source},target=/mnt/claude-monitor-inbox,type=bind"],
        "containerEnv": {"CLAUDE_MONITOR_INBOX": "/mnt/claude-monitor-inbox"},
    }
    elsewhere = tmp_path / "configs" / "claude"
    assert devcontainer.mount_source(elsewhere, home) == (elsewhere / "claude-monitor" / "inbox").as_posix()
