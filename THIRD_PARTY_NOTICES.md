# Third-party notices

Claude Monitor (Unofficial) for MiraBox Stream Dock includes or is derived from the following work. It is
unofficial and not affiliated with or endorsed by Anthropic.

## MiraboxSpace StreamDock-Plugin-SDK (MIT)

The plugin runtime in `src/claude_monitor/adapters/streamdock/runtime/` (WebSocket connection, event dispatch, action
base class, timer, logger) is derived from the Python SDK (`SDPythonSDK`) of
<https://github.com/MiraboxSpace/StreamDock-Plugin-SDK>, commit
`f4195b985c72211476f0268f48db5f2f2a16185b`. It was rewritten and trimmed (see the docstring of
`runtime/plugin.py` for the changes).

```text
MIT License

Copyright (c) 2024 MiraboxSpace

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Claude Code interfaces (followed, not bundled)

The status line bridge and the companion Claude Code mod (`companion/`) read what Claude Code itself hands to a
status line command and to a mod, as Anthropic documents it:
[the status line](https://code.claude.com/docs/en/statusline) and
[the mods API types](https://github.com/anthropics/claude-code/blob/main/mods/types/claude-code.d.ts). Nothing of
Claude Code is included in this repository or in the release files. The companion mod has no dependencies and is
not a release file: Claude Code installs it from this repository's marketplace (`.claude-plugin/marketplace.json`).
Using Claude Code stays subject to Anthropic's terms
([legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)).

## Bundled in the release binaries

The release binaries (`ClaudeMonitor.exe` / `ClaudeMonitor`, the plugin; `claude-monitor`, the command line) are
built with PyInstaller and contain, unmodified, the following software under its own licence. Every plugin zip and
command line archive carries this file, [LICENSE](LICENSE) and **THIRD_PARTY_LICENSES.txt**: the full licence and
copyright texts of everything the binaries bundle, with the exact versions, written at build time by
`scripts/licenses.py` from the build environment (the licence files of the installed distributions, Python's
LICENSE.txt, PyInstaller's COPYING.txt) and, for what that environment does not carry (the libraries linked into
uv's Python builds, the Visual C++ run-time), from the upstream texts in `packaging/licenses/`. Each entry says
where the sources are. The build fails if anything bundled has no licence text. On Windows the binaries leave out
the Universal C run-time, which ships with Windows 10 and later.

| Software | Licence | In | Source |
|---|---|---|---|
| Python 3.12 (interpreter and standard library) | Python Software Foundation License 2.0 | all | <https://www.python.org/> |
| Software incorporated in Python, as Python bundles it: OpenSSL 3 (`ssl`, `hashlib`), libffi (`ctypes`), expat, zlib, libmpdec, bzip2, XZ Utils, HACL* | Apache-2.0, MIT, MIT, zlib, BSD-2-Clause, bzip2-1.0.6, 0BSD, MIT | all, per the modules each binary uses | listed in THIRD_PARTY_LICENSES.txt |
| PyInstaller bootloader and run-time | GPL-2.0 with the bootloader exception (the built programs may use any licence) | all | <https://github.com/pyinstaller/pyinstaller> |
| Microsoft Visual C++ runtime (`VCRUNTIME140.dll`; Windows) | Microsoft Visual C++ Redistributable licence | all on Windows | <https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist> |
| Pillow | MIT-CMU (HPND) | the plugin | <https://github.com/python-pillow/Pillow> |
| The libraries Pillow's wheels bundle: FreeType, HarfBuzz, libjpeg-turbo, libpng, zlib, libwebp, libtiff, Little CMS, OpenJPEG, libavif (with AOM and dav1d), Brotli, Zstandard, XZ Utils and others, depending on the system | FreeType Project License (or GPL-2.0), MIT, IJG / BSD-3-Clause / zlib, libpng, zlib, BSD-3-Clause, libtiff, MIT, BSD-2-Clause, BSD-2-Clause, MIT, BSD-3-Clause, 0BSD, ... | the plugin | listed with their full texts in Pillow's wheel licence file |
| websocket-client | Apache-2.0 | the plugin | <https://github.com/websocket-client/websocket-client> |

The command line needs neither Pillow nor the WebSocket client (`cli.spec` leaves them out); on Linux, where MiraBox
Stream Dock does not run and only the command line is built, it holds nothing but Python's own files. None of the
bundled software is under the LGPL or another licence that asks for its sources to be offered with the binaries, so
the releases carry no source packages; to use other versions of this software, build the binaries yourself from
this repository.
