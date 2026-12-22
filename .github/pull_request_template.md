## What and why

## Checks

- [ ] `uv run pytest -q`
- [ ] `uv run ruff check .` and `uv run ruff format --check .`
- [ ] `node --test "companion/test/*.test.mjs"` if the companion mod changed
- [ ] Pictures regenerated (`scripts/make_images.py`, `scripts/screenshots.py`) if the drawing changed
- [ ] `CHANGELOG.md` updated for user-visible changes
- [ ] Tests and tries used the simulator or temporary folders, never the real Claude Code configuration (`~/.claude`), account or network
- [ ] Claude Code's settings are still changed only after the person agrees, with a backup (`claude-monitor bridge`)
- [ ] User-facing text still says the plugin is unofficial and not affiliated with or endorsed by Anthropic
