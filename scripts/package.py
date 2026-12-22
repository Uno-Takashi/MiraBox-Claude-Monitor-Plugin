"""Package release files into dist/.

    uv run python scripts/package.py plugin [--win dist/ClaudeMonitor.exe] [--mac dist/ClaudeMonitor] \
        [--require-all] --licenses dist/THIRD_PARTY_LICENSES-windows-x86_64.txt [--licenses ...-macos-arm64.txt]
    uv run python scripts/package.py cli --binary dist/claude-monitor --platform linux-x86_64 \
        --licenses dist/THIRD_PARTY_LICENSES-linux-x86_64.txt
    add --check-tag vX.Y.Z to either to fail unless the tag matches the project version

Every archive carries LICENSE, THIRD_PARTY_NOTICES.md and THIRD_PARTY_LICENSES.txt: the full licence texts of what
the binaries bundle, written by scripts/licenses.py after each build (one file per system; the plugin zip joins
the files of the binaries it carries).

plugin -> com.unotakashi.claudemonitor.sdPlugin.zip: the plugin folder (manifest, property inspector, images) with
          the Windows exe (CodePathWin) and/or the macOS binary (CodePathMac), LICENSE and THIRD_PARTY_NOTICES.md
          inside, ready to unpack into MiraBox Stream Dock's plugins folder. --require-all (releases) fails unless
          both binaries are given.
cli    -> claude-monitor-<version>-<platform>.zip (Windows) or .tar.gz (Linux, macOS): the command line with
          README, LICENSE and THIRD_PARTY_NOTICES.

The companion Claude Code mod (companion/) is not packaged: Claude Code installs it from this repository's
marketplace (.claude-plugin/marketplace.json).

The project version must agree in pyproject.toml, the manifest, src/claude_monitor/_version.py, the companion mod's
plugin.json and the marketplace (its metadata and the mod's entry).
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "com.unotakashi.claudemonitor.sdPlugin"
WIN_EXE = "ClaudeMonitor.exe"
MAC_BIN = "ClaudeMonitor"
CLI = "claude-monitor"
LICENSE_FILES = ("LICENSE", "THIRD_PARTY_NOTICES.md")
LICENSES_NAME = "THIRD_PARTY_LICENSES.txt"
CLI_README = """claude-monitor {version} ({platform})

The command line of Claude Monitor (Unofficial), a MiraBox Stream Dock plugin that shows your Claude
plan usage (the 5-hour and weekly windows) and whether a Claude Code session waits for you. It prints
what the plugin would show, and installs the status line bridge into Claude Code's settings (it shows
the change and asks first; a status line you already have is kept). Unofficial: not affiliated with
or endorsed by Anthropic.

    claude-monitor status
    claude-monitor bridge show
    claude-monitor bridge install
    claude-monitor mod
    claude-monitor --help

Documentation: https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin
"""
LINUX_NOTE = """
Linux: MiraBox Stream Dock has no Linux version; the command line reads the inbox and installs the
bridge. In WSL, `claude-monitor bridge install` points the bridge at the Windows plugin's inbox (under
/mnt/c), so Stream Dock on Windows shows the usage of Claude Code running in WSL.
"""


def versions(root: Path = ROOT) -> dict[str, str]:
    def load(path: str) -> dict:
        return json.loads((root / path).read_text(encoding="utf-8"))

    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    found = {"pyproject.toml": project, "manifest.json": load(f"{PLUGIN}/manifest.json")["Version"]}
    version_file = root / "src" / "claude_monitor" / "_version.py"
    if version_file.exists():
        match = re.search(r'^(?:__version__|VERSION)\s*=\s*"([^"]+)"', version_file.read_text(encoding="utf-8"), re.M)
        found["_version.py"] = match.group(1) if match else "?"
    mod_file = root / "companion" / ".claude-plugin" / "plugin.json"
    if mod_file.exists():
        mod = load("companion/.claude-plugin/plugin.json")
        found["companion plugin.json"] = mod.get("version", "?")
        marketplace = load(".claude-plugin/marketplace.json")
        found["marketplace.json metadata"] = marketplace.get("metadata", {}).get("version", "?")
        entries = {p.get("name"): p for p in marketplace.get("plugins", [])}
        found["marketplace.json plugin entry"] = entries.get(mod.get("name"), {}).get("version", "?")
    return found


def check_version(tag: str | None, root: Path = ROOT) -> str:
    """The project version; raises SystemExit when the files disagree or the tag does not match."""
    found = versions(root)
    if len(set(found.values())) != 1:
        raise SystemExit(f"version mismatch: {found}")
    version = found["pyproject.toml"]
    if tag and tag.removeprefix("v") != version:
        raise SystemExit(f"tag {tag} does not match version {version}")
    return version


def joined_licenses(files: list[Path]) -> bytes:
    """The THIRD_PARTY_LICENSES.txt of an archive: the files scripts/licenses.py wrote for its binaries, joined."""
    if not files:
        raise SystemExit("give --licenses: the full licence texts of the bundled software (scripts/licenses.py)")
    for f in files:
        if not f.is_file():
            raise SystemExit(f"{f} not found: run scripts/licenses.py after the build")
    return b"\n\n".join(f.read_bytes().rstrip() for f in files) + b"\n"


def package_plugin(
    win: Path | None, mac: Path | None, out: Path, require_all: bool, licenses: list[Path], root: Path = ROOT
) -> Path:
    binaries = {WIN_EXE: win, MAC_BIN: mac}
    for path in binaries.values():
        if path is not None and not path.exists():
            raise SystemExit(f"{path} not found: build it first")
    if require_all and not all(binaries.values()):
        raise SystemExit("a release needs both the Windows exe (--win) and the macOS binary (--mac)")
    if not any(binaries.values()):
        raise SystemExit("give --win and/or --mac")
    texts = joined_licenses(licenses)
    if require_all:
        for system in ("windows", "macos"):
            if f"binaries for {system}".encode() not in texts:
                raise SystemExit(f"a release zip needs the licence texts of the {system} build too (--licenses)")
    out.parent.mkdir(parents=True, exist_ok=True)
    folder = root / PLUGIN
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(folder.rglob("*")):
            if path.is_file() and "logs" not in path.relative_to(folder).parts:
                z.write(path, f"{PLUGIN}/{path.relative_to(folder).as_posix()}")
        for name in LICENSE_FILES:  # the binaries bundle third-party code: its licences travel with them
            z.write(root / name, f"{PLUGIN}/{name}")
        info = zipfile.ZipInfo(f"{PLUGIN}/{LICENSES_NAME}")
        info.external_attr = 0o644 << 16  # writestr with a bare name would make it 0600: unreadable for others
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, texts)
        for name, path in binaries.items():
            if path is not None:
                info = zipfile.ZipInfo(f"{PLUGIN}/{name}")
                info.external_attr = 0o755 << 16  # keep the macOS binary executable after unzipping
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, path.read_bytes())
    return out


def package_cli(
    binary: Path, platform: str, out_dir: Path, version: str, licenses: list[Path], root: Path = ROOT
) -> Path:
    if not binary.exists():
        raise SystemExit(f"{binary} not found: build it first (uv run pyinstaller --noconfirm cli.spec)")
    texts = joined_licenses(licenses)
    windows = platform.startswith("windows")
    folder = f"{CLI}-{version}-{platform}"
    linux = platform.startswith("linux")
    readme = CLI_README.format(version=version, platform=platform) + (LINUX_NOTE if linux else "")
    files: list[tuple[str, bytes, int]] = [
        (f"{folder}/{binary.name}", binary.read_bytes(), 0o755),
        (f"{folder}/README.txt", readme.encode(), 0o644),
        *((f"{folder}/{name}", (root / name).read_bytes(), 0o644) for name in LICENSE_FILES),
        (f"{folder}/{LICENSES_NAME}", texts, 0o644),
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    if windows:
        out = out_dir / f"{folder}.zip"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data, _ in files:
                z.writestr(name, data)
    else:
        out = out_dir / f"{folder}.tar.gz"
        with tarfile.open(out, "w:gz") as tar:
            for name, data, mode in files:
                info = tarfile.TarInfo(name)
                info.size, info.mode = len(data), mode
                tar.addfile(info, io.BytesIO(data))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="what", required=True)
    plugin = sub.add_parser("plugin", help="the MiraBox Stream Dock plugin zip")
    plugin.add_argument("--win", type=Path, help=f"the Windows {WIN_EXE}")
    plugin.add_argument("--mac", type=Path, help=f"the macOS {MAC_BIN}")
    plugin.add_argument("--require-all", action="store_true", help="fail unless both binaries are given")
    plugin.add_argument("--out", type=Path, default=ROOT / "dist" / f"{PLUGIN}.zip")
    cli = sub.add_parser("cli", help="a command line archive")
    cli.add_argument("--binary", type=Path, required=True)
    cli.add_argument("--platform", required=True, help="e.g. windows-x86_64, macos-arm64, linux-x86_64")
    cli.add_argument("--out-dir", type=Path, default=ROOT / "dist")
    for p in (plugin, cli):
        p.add_argument("--check-tag", help="a release tag such as v0.1.0")
        p.add_argument(
            "--licenses", type=Path, action="append", default=[], help="a file scripts/licenses.py wrote (repeatable)"
        )
    args = ap.parse_args(argv)

    version = check_version(args.check_tag)
    if args.what == "plugin":
        out = package_plugin(args.win, args.mac, args.out, args.require_all, args.licenses)
    else:
        out = package_cli(args.binary, args.platform, args.out_dir, version, args.licenses)
    print(f"wrote {out} ({out.stat().st_size // 1024} KiB), version {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
