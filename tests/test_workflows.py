"""The GitHub workflows: a release runs the same checks as CI (lint, tests, the mod's tests, images) before it
publishes, and every action is pinned to a commit."""

from __future__ import annotations

import re
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
# A glob, not a folder: Node 22 and 24 do not take a folder as a test path (Node 26 does)
NODE_TESTS = 'node --test "companion/test/*.test.mjs"'


def text(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def job(workflow: str, name: str) -> str:
    """The lines of one job (from `  name:` to the next job)."""
    m = re.search(rf"^  {name}:\n(.*?)(?=^  \S|\Z)", text(workflow), re.M | re.S)
    assert m, f"no job {name} in {workflow}"
    return m.group(1)


def test_the_checks_are_one_reusable_workflow():
    t = text("test.yml")
    assert "workflow_call:" in t
    for check in (
        "uv run ruff check .",
        "uv run ruff format --check .",
        "uv run pytest",
        NODE_TESTS,
        "scripts/make_images.py",
        "scripts/screenshots.py",
    ):
        assert check in t, check
    assert "git diff --exit-code -- com.unotakashi.claudemonitor.sdPlugin/static/img docs/images" in t
    assert t.index("actions/setup-node@") < t.index(NODE_TESTS)


def test_claude_code_validates_the_mod_with_a_pinned_version_and_no_real_configuration():
    t = text("test.yml")
    pin = re.search(r'CLAUDE_CODE_VERSION: "(\S+)"', t)
    assert pin and re.fullmatch(r"\d+\.\d+\.\d+", pin.group(1)), "Claude Code is pinned to an exact version"
    for target in ("./companion", "."):  # the mod, then the marketplace, each a whole line
        line = rf'^\s*npx -y "@anthropic-ai/claude-code@\$CLAUDE_CODE_VERSION" plugin validate {re.escape(target)}$'
        assert re.search(line, t, re.M), target
    step = t[t.index("CLAUDE_CODE_VERSION:") : t.index("plugin validate ./companion")]
    assert 'export HOME="$tmp" CLAUDE_CONFIG_DIR="$tmp/.claude"' in step
    assert t.index("actions/setup-node@") < t.index("plugin validate ./companion")


def test_ci_runs_the_checks_and_the_build():
    assert "uses: ./.github/workflows/test.yml" in job("ci.yml", "test")
    assert "coverage-comment: true" in job("ci.yml", "test")
    assert "uses: ./.github/workflows/build.yml" in job("ci.yml", "build")


def test_a_release_publishes_only_after_the_checks_and_the_build():
    assert "uses: ./.github/workflows/test.yml" in job("release.yml", "test")
    needs = re.search(r"needs:\s*\[([^\]]*)\]", job("release.yml", "publish"))
    assert needs and {n.strip() for n in needs.group(1).split(",")} == {"test", "build"}
    assert "tag: ${{ github.ref_name }}" in job("release.yml", "build")


def test_the_build_smoke_tests_both_binaries():
    binaries = job("build.yml", "binaries")
    assert binaries.index("main.spec") < binaries.index("scripts/exe_smoke.py")
    assert binaries.index("cli.spec") < binaries.index("scripts/cli_smoke.py")


def test_the_build_writes_and_ships_the_full_licence_texts():
    build = text("build.yml")
    assert "scripts/licenses.py" in build
    assert (
        job("build.yml", "binaries").count("--licenses") == 1 and job("build.yml", "package").count("--licenses") == 2
    )
    assert "THIRD_PARTY_LICENSES-*.txt" in build
    assert "--require-all" in job("build.yml", "package")


def test_the_release_checks_and_describes_what_it_publishes():
    package, publish = job("build.yml", "package"), job("release.yml", "publish")
    for name in ("com.unotakashi.claudemonitor.sdPlugin.zip", "claude-monitor-*.zip", "claude-monitor-*.tar.gz"):
        assert name in package and name in publish, name
    assert "> SHA256SUMS.txt" in package
    assert publish.index("sha256sum -c SHA256SUMS.txt") < publish.index("gh release create")
    assert "not affiliated with or endorsed by Anthropic" in publish
    assert "docs/testing-macos.md" in publish and "marketplace" in publish
    assert "src.rpm" not in package + publish  # nothing bundled asks for its sources (scripts/licenses.py)


def test_every_action_is_pinned_to_a_commit():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.search(r"uses:\s*(\S+)", line)
            if m and not m.group(1).startswith("./"):
                assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", m.group(1)), (path.name, line)
                assert re.search(r"#\s*v\d", line), (path.name, line)  # the version, for people and Dependabot
