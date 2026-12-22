"""The dependency rule of the layers, checked on the source: inner layers never import outer ones.

domain  <-  application  <-  adapters  <-  composition roots (claude_monitor/__init__, sources, main, adapters/cli)

- domain imports only the standard library (pure: no I/O, threads, clocks, files, pictures or sockets)
- application imports the domain and the standard library, never an adapter, PIL or websocket
- render takes plain view models: it imports neither the domain nor the application
- inbox, bridge, simulator and system do not import the Stream Dock or render adapters, PIL or websocket
- nothing imports a network client: the plugin talks only to Stream Dock (websocket, in the runtime)
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "claude_monitor"
DOMAIN_STDLIB = {"__future__", "collections", "dataclasses", "enum", "math", "re", "typing"}
APPLICATION_STDLIB = DOMAIN_STDLIB | {"contextlib", "threading"}
THIRD_PARTY = {"PIL", "websocket", "websockets"}
NETWORK = {"urllib", "http", "socket", "requests", "httpx", "ssl", "ftplib", "smtplib"}


def module_name(path: Path) -> str:
    parts = path.relative_to(PACKAGE.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def imports(path: Path) -> set[str]:
    """Absolute names of everything a module imports (relative imports resolved)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = module_name(path) if path.name == "__init__.py" else module_name(path).rpartition(".")[0]
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")
                base = base[: len(base) - node.level + 1]
                name = ".".join(base + ([node.module] if node.module else []))
            else:
                name = node.module or ""
            found.add(name)
            found |= {f"{name}.{a.name}" for a in node.names}  # `from . import x` imports the module x
    return found


MODULES = sorted(PACKAGE.rglob("*.py"))


def layer(name: str) -> str:
    parts = name.split(".")
    return parts[1] if len(parts) > 1 else "root"


def top(name: str) -> str:
    return name.split(".")[0]


def test_every_module_is_seen():
    names = {module_name(p) for p in MODULES}
    assert {"claude_monitor.domain.usage", "claude_monitor.application.monitor", "claude_monitor.main"} <= names


@pytest.mark.parametrize("path", MODULES, ids=lambda p: module_name(p))
def test_dependency_rule(path):
    name = module_name(path)
    used = imports(path)
    ours = {u for u in used if top(u) == "claude_monitor"}
    others = {top(u) for u in used if top(u) != "claude_monitor"}
    if layer(name) == "domain":
        assert all(layer(u) == "domain" for u in ours), ours
        assert others <= DOMAIN_STDLIB, others - DOMAIN_STDLIB
    elif layer(name) == "application":
        assert all(layer(u) in ("domain", "application") for u in ours), ours
        assert others <= APPLICATION_STDLIB, others - APPLICATION_STDLIB
    elif name.startswith("claude_monitor.adapters.render"):
        assert not {u for u in ours if layer(u) in ("domain", "application")}, ours
    elif name.startswith(
        tuple(f"claude_monitor.adapters.{a}" for a in ("inbox", "bridge", "simulator", "system", "cli"))
    ):
        assert not {
            u for u in ours if u.startswith(("claude_monitor.adapters.streamdock", "claude_monitor.adapters.render"))
        }
        assert not others & THIRD_PARTY


@pytest.mark.parametrize("path", MODULES, ids=lambda p: module_name(p))
def test_no_network_client_anywhere(path):
    assert not {top(u) for u in imports(path)} & NETWORK


def test_only_the_runtime_uses_the_websocket():
    users = {module_name(p) for p in MODULES if "websocket" in {top(u) for u in imports(p)}}
    assert users == {"claude_monitor.adapters.streamdock.runtime.plugin"}


def test_the_checker_resolves_relative_imports():
    used = imports(PACKAGE / "application" / "monitor.py")
    assert "claude_monitor.application.snapshot" in used and "claude_monitor.application.ports" in used
    assert "claude_monitor.adapters.render" in imports(PACKAGE / "adapters" / "streamdock" / "presenter.py")
