"""The contract between the companion mod (JavaScript) and the plugin (Python): a record the mod builds is read by
domain.formats.parse_mod with the same values. Runs the mod's own buildRecord with Node.js; skipped without Node."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from claude_monitor.domain.formats import parse_mod
from claude_monitor.domain.readings import FIVE_HOUR, SEVEN_DAY

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

SCRIPT = """
import("./companion/hooks/register.js").then((m) => {
  const record = m.buildRecord({
    sessionId: "abc-1", environment: "wsl-Ubuntu", surface: "vscode", model: "Opus",
    measure: { rateLimits: [{ kind: "five_hour", percentUsed: 23.5, resetsAt: "2027-01-15T10:00:00.000Z" },
                            { kind: "seven_day", percentUsed: 41.2 }],
               cost: { usd: 1.25 }, context: { percent: 12 } },
    measuredAt: 1800000004000,
    state: { status: "waiting", waitingFor: "permission prompt" }, since: 1800000000000, ended: false,
    now: 1800000005000 })
  process.stdout.write(JSON.stringify(record))
})
"""


@pytest.mark.skipif(NODE is None, reason="needs Node.js")
def test_the_plugin_reads_what_the_mod_writes():
    out = subprocess.run([NODE, "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, timeout=60)
    assert out.returncode == 0, out.stderr.decode()
    r = parse_mod(json.loads(out.stdout), 1_800_000_005)  # read as written: the clocks agree
    assert r is not None and r.session_id == "abc-1" and r.environment == "wsl-Ubuntu" and r.model == "Opus"
    assert r.captured_at == 1_800_000_004 and r.updated_at == 1_800_000_005
    assert r.cost_usd == 1.25 and r.context_percent == 12
    assert [(w.kind, w.percent) for w in r.windows] == [(FIVE_HOUR, 23.5), (SEVEN_DAY, 41.2)]
    assert r.window(FIVE_HOUR).resets_at == 1_800_007_200  # 2027-01-15T10:00:00Z
    assert r.window(SEVEN_DAY).resets_at is None
    assert r.state.status == "waiting" and r.state.waiting_for == "permission prompt" and r.state.since == 1_800_000_000
