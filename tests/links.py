"""Links to folders for the dev container link's tests, on every system.

Linux and macOS make symbolic links. Windows lets an account make them only as an administrator (the CI runners)
or with Developer Mode on; without that, the tests make junctions, which need no privilege and which the module
treats as links too (`folder_links` makes the module's own `os.symlink` do the same).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest


def can_make_symlinks() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.symlink(tmp, Path(tmp) / "probe", target_is_directory=True)
        except OSError:  # Windows without the privilege
            return False
    return True


SYMLINKS = can_make_symlinks()


def make_link(path: Path, target: Path) -> None:
    """`path` becomes a link to the folder `target` (which need not exist)."""
    if SYMLINKS:
        path.symlink_to(target, target_is_directory=True)
    else:
        import _winapi  # Windows only

        missing = not Path(target).exists()
        if missing:  # a junction can only be made to a folder that exists: make it, then take it away again
            Path(target).mkdir(parents=True)
        _winapi.CreateJunction(str(target), str(path))
        if missing:
            Path(target).rmdir()


def is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


@pytest.fixture
def folder_links(monkeypatch):
    """The module's links: symbolic links, or junctions where this account may not make those."""
    if not SYMLINKS:
        monkeypatch.setattr(os, "symlink", lambda source, link, target_is_directory=False: make_link(link, source))
