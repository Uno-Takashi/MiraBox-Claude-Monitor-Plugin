"""End to end: the real plugin process (main.py) against a fake MiraBox Stream Dock.

`scenario` runs on the simulator (CLAUDE_MONITOR_SIMULATOR=waiting): it places the three actions, turns the knob,
presses it and the keys, and asks for the property inspector's status. `inbox_check` runs on a temporary inbox folder
(CLAUDE_MONITOR_INBOX) with a status line file in it: the plugin reads it and the knob shows it.
scripts/exe_smoke.py runs both against the packaged ClaudeMonitor executable.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import websockets
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "com.unotakashi.claudemonitor."


def plugin_command(port: int) -> list[str]:
    """How to start the plugin; exe_smoke.py replaces this to start the executable instead."""
    return [
        sys.executable,
        "main.py",
        "-port",
        str(port),
        "-pluginUUID",
        "plugin-uuid",
        "-registerEvent",
        "registerPlugin",
        "-info",
        "{}",
    ]


class FakeStreamDock:
    """The WebSocket server side of Stream Dock, for one plugin process."""

    def __init__(self):
        self.received: asyncio.Queue = asyncio.Queue()
        self.connected = asyncio.Event()
        self.ws = None
        self.register = None

    async def handler(self, ws):
        self.ws = ws
        self.register = json.loads(await ws.recv())
        self.connected.set()
        async for message in ws:
            await self.received.put(json.loads(message))

    async def send(self, event, action, context, payload):
        message = {"event": event, "action": PREFIX + action, "context": context, "payload": payload}
        await self.ws.send(json.dumps(message))

    async def expect(self, predicate, timeout=15):
        async with asyncio.timeout(timeout):
            while True:
                message = await self.received.get()
                if predicate(message):
                    return message

    def image(self, context, size=None):
        def match(m):
            if m["event"] != "setImage" or m.get("context") != context:
                return False
            if size is not None:
                data = base64.b64decode(m["payload"]["image"].split(",", 1)[1])
                assert Image.open(io.BytesIO(data)).size == size
            return True

        return match

    def answer(self, context, key):
        return lambda m: m["event"] == "sendToPropertyInspector" and m.get("context") == context and key in m["payload"]


async def run_plugin(command, cwd: Path, env_changes: dict, steps) -> None:
    dock = FakeStreamDock()
    async with websockets.serve(dock.handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        env = {**os.environ, **env_changes}
        proc = subprocess.Popen(command(port), cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            async with asyncio.timeout(30):
                await dock.connected.wait()
            assert dock.register == {"event": "registerPlugin", "uuid": "plugin-uuid"}
            await steps(dock)
        finally:
            if dock.ws is not None:
                await dock.ws.close()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


async def simulated_steps(dock: FakeStreamDock) -> None:
    await dock.send("willAppear", "usage", "k", {"settings": {}, "controller": "Knob"})
    await dock.expect(dock.image("k", (176, 112)))
    await dock.send("willAppear", "usagekey", "y", {"settings": {"theme": "status"}, "controller": "Keypad"})
    await dock.expect(dock.image("y", (144, 144)))
    await dock.send("willAppear", "sessions", "s", {"settings": {}, "controller": "Keypad"})
    await dock.expect(dock.image("s", (144, 144)))

    # turn the knob to the weekly window: it saves the meter and redraws
    await dock.send("dialRotate", "usage", "k", {"ticks": 1})
    saved = await dock.expect(lambda m: m["event"] == "setSettings" and m["context"] == "k")
    assert saved["payload"]["meter"] == "seven_day"
    await dock.expect(dock.image("k", (176, 112)))
    await dock.send("dialUp", "usage", "k", {})

    # press the usage key: the next meter; press the sessions key: the waiting session is acknowledged
    await dock.send("keyUp", "usagekey", "y", {"settings": {"theme": "status"}})
    saved = await dock.expect(lambda m: m["event"] == "setSettings" and m["context"] == "y")
    assert saved["payload"] == {"theme": "status", "meter": "seven_day"}
    await dock.send("keyUp", "sessions", "s", {"settings": {}})
    await dock.expect(dock.image("s", (144, 144)))

    # the property inspector asks how the bridges are doing
    await dock.send("sendToPlugin", "usage", "k", {"request": "status"})
    status = (await dock.expect(dock.answer("k", "status")))["payload"]["status"]
    assert status["inbox"] == "simulator" and status["sessions"]["waiting"] == 1


def inbox_steps(expected_url_changes: list):
    async def steps(dock: FakeStreamDock) -> None:
        await dock.send("willAppear", "usage", "k", {"settings": {}, "controller": "Knob"})
        first = await dock.expect(dock.image("k", (176, 112)))
        expected_url_changes.append(first["payload"]["image"])
        for _ in range(20):  # the first read runs in the background: ask until it is in
            await dock.send("sendToPlugin", "usage", "k", {"request": "status"})
            status = (await dock.expect(dock.answer("k", "status")))["payload"]["status"]
            if status["configured"]:
                break
            await asyncio.sleep(0.25)
        assert status["configured"] and status["statusline"] == "just now", status

    return steps


def scenario(command=plugin_command, cwd: Path = ROOT) -> None:
    asyncio.run(run_plugin(command, cwd, {"CLAUDE_MONITOR_SIMULATOR": "waiting"}, simulated_steps))


def inbox_check(command=plugin_command, cwd: Path = ROOT) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "statusline"
        folder.mkdir()
        data = {"session_id": "e2e", "rate_limits": {"five_hour": {"used_percentage": 12, "resets_at": 4102444800}}}
        (folder / "linux--e2e.json").write_text(json.dumps(data), encoding="utf-8")
        env = {"CLAUDE_MONITOR_INBOX": tmp, "CLAUDE_MONITOR_SIMULATOR": "off"}
        asyncio.run(run_plugin(command, cwd, env, inbox_steps([])))


def test_plugin_end_to_end():
    scenario()


def test_plugin_reads_an_inbox_folder():
    inbox_check()
