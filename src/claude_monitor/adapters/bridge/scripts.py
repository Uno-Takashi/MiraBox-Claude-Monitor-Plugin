"""The status line bridge scripts, installed into `<Claude Code config>/claude-monitor/` by `claude-monitor bridge
install` (with the person's consent).

Claude Code runs the status line command with its status line input (JSON) on standard input. The bridge saves that
JSON unchanged as `<inbox>/statusline/<environment>--<session id>.json` and prints nothing. With `--pass` (`-Pass`)
it prints the same bytes again, so the status line command the person had before keeps working after a pipe:
`<bridge> statusline <inbox> --pass | <previous command>`. The bridges never send anything over a network.

- `bridge.sh`: POSIX shell (Linux, WSL, macOS, Git Bash). Needs only `cat`, `grep`, `head`, `sed`, `tr`, `cut`,
  `mkdir`, `mv`. Its files are readable by the user only (`umask 077`); empty input writes nothing.
- `bridge.ps1`: Windows PowerShell 5.1 or later, for Windows, where Claude Code runs the status line through
  PowerShell when Git Bash is missing. Reads and writes raw bytes, so non-ASCII text survives.
"""

from __future__ import annotations

HEADER = (
    "Claude Monitor (Unofficial) status line bridge for the MiraBox Stream Dock plugin.\n"
    "# Not affiliated with or endorsed by Anthropic."
)

BRIDGE_SH = f"""#!/bin/sh
# {HEADER}
# Usage (as a Claude Code status line command): sh bridge.sh statusline <inbox> [--pass]
# Saves the status line input (JSON on standard input) as <inbox>/statusline/<environment>--<session id>.json and
# prints nothing; with --pass it prints the JSON again for the next command in a pipe. Sends nothing anywhere.
umask 077
mode=$1
inbox=$2
pass=$3
[ "$mode" = statusline ] && [ -n "$inbox" ] || exit 0
json=$(cat; printf x)
json=${{json%x}}
[ -n "$json" ] || exit 0
key='"session_id"[[:space:]]*:[[:space:]]*"[A-Za-z0-9_.-]\\{{1,100\\}}"'
sid=$(printf '%s' "$json" | tr -d '\\r\\n' | grep -o "$key" | head -n 1 | sed 's/.*"\\([^"]*\\)"$/\\1/')
[ -n "$sid" ] || sid=unknown
if [ -n "${{WSL_DISTRO_NAME:-}}" ]; then
  env="wsl-$WSL_DISTRO_NAME"
else
  case $(uname -s 2>/dev/null) in
    MINGW*|MSYS*|CYGWIN*) env=windows ;;
    *) env=$(uname -s 2>/dev/null | tr 'A-Z' 'a-z') ;;
  esac
fi
env=$(printf '%s' "$env" | tr -c 'A-Za-z0-9_.-' '_' | cut -c1-40)
[ -n "$env" ] || env=unknown
dir="$inbox/statusline"
if mkdir -p "$dir" 2>/dev/null; then
  tmp="$dir/.$env--$sid.$$.tmp"
  if printf '%s' "$json" > "$tmp" 2>/dev/null; then
    mv -f "$tmp" "$dir/$env--$sid.json" 2>/dev/null || rm -f "$tmp"
  fi
fi
if [ "$pass" = --pass ]; then printf '%s' "$json"; fi
exit 0
"""

BRIDGE_PS1 = f"""# {HEADER}
# Usage (as a Claude Code status line command):
#   powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File bridge.ps1 statusline <inbox>
#   (add -Pass to pass the JSON on to the next command in a pipe)
# Saves the status line input (JSON on standard input) as <inbox>\\statusline\\windows--<session id>.json and prints
# nothing; with -Pass it prints the same bytes again for the next command in a pipe. Sends nothing anywhere.
param([string]$Mode, [string]$Inbox, [switch]$Pass)
$ErrorActionPreference = 'Stop'
try {{
  $stdin = [Console]::OpenStandardInput()
  $buffer = New-Object System.IO.MemoryStream
  $stdin.CopyTo($buffer)
  $bytes = $buffer.ToArray()
}} catch {{ exit 0 }}
if ($bytes.Length -eq 0) {{ exit 0 }}
if ($Mode -eq 'statusline' -and $Inbox) {{
  try {{
    $text = [System.Text.Encoding]::UTF8.GetString($bytes)
    $sid = 'unknown'
    if ($text -match '"session_id"\\s*:\\s*"([A-Za-z0-9_.-]{{1,100}})"') {{ $sid = $Matches[1] }}
    $dir = Join-Path $Inbox 'statusline'
    [void][System.IO.Directory]::CreateDirectory($dir)
    $target = Join-Path $dir ('windows--' + $sid + '.json')
    $tmp = Join-Path $dir ('.windows--' + $sid + '.' + $PID + '.tmp')
    [System.IO.File]::WriteAllBytes($tmp, $bytes)
    if ([System.IO.File]::Exists($target)) {{ [System.IO.File]::Replace($tmp, $target, [NullString]::Value) }}
    else {{ [System.IO.File]::Move($tmp, $target) }}
  }} catch {{
    if ($tmp -and (Test-Path -LiteralPath $tmp)) {{
      Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
    }}
  }}
}}
if ($Pass) {{
  $out = [Console]::OpenStandardOutput()
  $out.Write($bytes, 0, $bytes.Length)
  $out.Flush()
}}
exit 0
"""

SCRIPTS = {"bridge.sh": BRIDGE_SH, "bridge.ps1": BRIDGE_PS1}
