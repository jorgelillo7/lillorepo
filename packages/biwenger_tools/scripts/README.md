# biwenger_tools scripts

Package scripts run by hand. They call providers, so they run on the lock, never on
the Mac's Python (`../.claude/CLAUDE.md`). The draft and season-rollover tools live
in their skills (`../.claude/skills/`).

| Script | What it does | Runs |
|---|---|---|
| `league_compare.py` | Ranks every squad by value, projection and real points, to your own chat (`--write` to send) | hand |
