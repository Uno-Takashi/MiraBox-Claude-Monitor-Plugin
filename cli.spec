# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build of the command line: uv run pyinstaller --noconfirm cli.spec
# -> dist/claude-monitor on Linux and macOS, dist/claude-monitor.exe on Windows (build on each system: PyInstaller
# does not cross-compile). The command line needs neither Pillow nor the WebSocket client.

import re
import sys

a = Analysis(
    ['cli.py'],
    pathex=['src'],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'PIL', 'websocket', 'websockets'],
    noarchive=False,
    optimize=0,
)


def is_ucrt(dest):
    """A forwarder of the Universal C run-time, which ships with Windows 10 and later (the manifest's minimum)."""
    return re.match(r'(api-ms-win-.*|ucrtbase)\.dll$', dest.replace('\\', '/').rsplit('/', 1)[-1], re.I) is not None


if sys.platform == 'win32':
    # Leave out the forwarders PyInstaller finds in a PATH folder (a JDK, for example); scripts/licenses.py fails if
    # one is bundled.
    a.binaries = [b for b in a.binaries if not is_ucrt(b[0])]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='claude-monitor',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
