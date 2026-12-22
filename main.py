"""Entry point of ClaudeMonitor.exe (PyInstaller) and of `python main.py`: the plugin's composition root is in
src/claude_monitor/main.py.

ClaudeMonitor.exe -port <port> -pluginUUID <uuid> -registerEvent <event> -info <json>
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from claude_monitor.main import main  # noqa: E402

if __name__ == "__main__":
    main()
