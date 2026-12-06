# biwenger_tools scripts

Package scripts run by hand. They call providers, so they run on the lock, never on
the Mac's Python (`../.claude/CLAUDE.md`); `schedule_bid.py` is stdlib only and
starts `snipe_bid.py` from `venv-scripts/`, a venv built from the lock. The draft and season-rollover tools live
in their skills (`../.claude/skills/`).

| Script | What it does | Runs |
|---|---|---|
| `snipe_bid.py` | Places one market bid on a free agent (minutes before the close, or at once), within the puja máxima; retries, reads it back, logs it to `auto_bid_log` as manual, warns on a negative balance and reports to your own chat (`--apply` to bid) | launchd, via `schedule_bid.py` |
| `schedule_bid.py` | Schedules `snipe_bid.py` on this Mac at a given time with launchd and keeps the Mac awake for it; `--cancel` removes it | hand |
| `league_compare.py` | Ranks every squad by value, projection and real points, to your own chat (`--write` to send) | hand |
