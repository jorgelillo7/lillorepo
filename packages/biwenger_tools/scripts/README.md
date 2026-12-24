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
| `projections/opponent_effect.py` | Whether a fixture against Barcelona or Real Madrid sinks a player's points, and whether Jornada Perfecta already counts it (read-only) | hand |
| `projections/repair_matchday.py` | Re-collects one stored round's outcome from its whole matchday, postponed games included (`--round`, `--apply` to write) | hand |
| `projections/squad_gap.py` | Where each manager's points come from: the SofaScore base or the league's bonuses (read-only) | hand |
