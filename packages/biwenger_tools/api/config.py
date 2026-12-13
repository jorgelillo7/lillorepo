import os

from dotenv import load_dotenv

from core.utils import load_json_secret
from packages.biwenger_tools.constants import (  # re-exported for callers
    LEAGUE_ID,
    NON_PLAYING_MEMBER_IDS,
)
from packages.biwenger_tools.sdk import biwenger as biwenger_sdk

# Silence unused-import: both are re-exports, read as `config.<NAME>`.
_ = (LEAGUE_ID, NON_PLAYING_MEMBER_IDS)  # noqa: F841

load_dotenv()


# Production secrets:
#   BIWENGER_CREDENTIALS_JSON  → email, password, jp_auth_token
#   TELEGRAM_BOT_CONFIG_JSON   → bot_token, chat_id
# Local dev: individual env vars as fallback.
_BIWENGER_CFG = load_json_secret("BIWENGER_CREDENTIALS_JSON")
_TELEGRAM_CFG = load_json_secret("TELEGRAM_BOT_CONFIG_JSON")

BIWENGER_EMAIL = _BIWENGER_CFG.get("email") or os.getenv("BIWENGER_EMAIL") or ""
BIWENGER_PASSWORD = (
    _BIWENGER_CFG.get("password") or os.getenv("BIWENGER_PASSWORD") or ""
)
TELEGRAM_BOT_TOKEN = (
    _TELEGRAM_CFG.get("bot_token") or os.getenv("TELEGRAM_BOT_TOKEN") or ""
).strip()
TELEGRAM_CHAT_ID = (
    _TELEGRAM_CFG.get("chat_id") or os.getenv("TELEGRAM_CHAT_ID") or ""
).strip()
# The league's supergroup, where the draft runs. `TELEGRAM_CHAT_ID` above is the
# owner's chat (a group of the owner and the bot): anything addressed to the
# seven presidents goes here instead, and the operational draft scripts all
# mean this one.
TELEGRAM_DRAFT_CHAT_ID = (
    _TELEGRAM_CFG.get("draft_chat_id") or os.getenv("TELEGRAM_DRAFT_CHAT_ID") or ""
).strip()

# --- BIWENGER API URLs (derived from core for the user's league) ---
LOGIN_URL = biwenger_sdk.LOGIN_URL
ACCOUNT_URL = biwenger_sdk.ACCOUNT_URL
MARKET_URL = biwenger_sdk.MARKET_URL
LINEUP_URL = biwenger_sdk.LINEUP_URL
ALL_PLAYERS_DATA_URL = biwenger_sdk.ALL_PLAYERS_DATA_URL
LEAGUE_DATA_URL = biwenger_sdk.league_standings_url(LEAGUE_ID)
USER_SQUAD_URL = biwenger_sdk.manager_squad_url("{manager_id}")
CLAUSULAZOS_URL = biwenger_sdk.clausulazos_url(LEAGUE_ID)
ADMIN_TRANSFERS_URL = biwenger_sdk.admin_transfers_url(LEAGUE_ID)
LEAGUE_BOARD_ALL_URL = biwenger_sdk.league_board_all_url(LEAGUE_ID)
OFFERS_URL = biwenger_sdk.OFFERS_URL

# --- JORNADA PERFECTA (private API) ---
# Token sourced from BIWENGER_CREDENTIALS_JSON.jp_auth_token — it belongs to
# the JP mobile app and can't be rotated by us, but we keep it out of git.
JP_AUTH_TOKEN = _BIWENGER_CFG.get("jp_auth_token") or os.getenv("JP_AUTH_TOKEN") or ""
JP_COMPETITION = 1  # LaLiga
JP_SCORE_TYPE = 2  # SofaScore (Automanager system)

# --- AUTO-BID PAUSE (daily digest only) ---
# While today (Madrid) is before this ISO date, the daily digest skips the
# auto-bid step. The manual `POST /market/auto-bid` (bot's /pujar) always
# works. Empty string = never paused. Set the repository variable (the deploy
# replaces every env var, so a gcloud override lasts only until the next one):
#   gh variable set AUTO_BID_PAUSED_UNTIL --body 2027-08-20
AUTO_BID_PAUSED_UNTIL = os.getenv("AUTO_BID_PAUSED_UNTIL", "")

# --- MARKET TRADER (daily digest only) ---
# Sells the squad's price fallers and bids on the market's risers. `live` lists
# the squad, accepts the planned sells' offers and places the bids; `dry_run`
# plans and reports to Telegram without touching Biwenger; `off` skips the step
# (the day's price snapshot is still stored). Set the repository variable; the
# deploy replaces every env var, so a gcloud override lasts only until then:
#   gh variable set TRADER_MODE --body off
TRADER_MODE = os.getenv("TRADER_MODE", "live").lower()
# The keeper the best eleven leaves out, once the starting keeper's clause lock
# has ended: a second keeper exposes both to a clause and holds money the
# market needs. `live` sells him through the trader (which must be live too);
# `dry_run` names him in the report as the sale it would make; anything else
# only advises, as before. Only the exact value `live` sells.
TRADER_KEEPER_SALE = os.getenv("TRADER_KEEPER_SALE", "dry_run").strip().lower()
# How far below zero the wallet may end away from a round's eve, in euros.
TRADER_NEGATIVE_LIMIT = int(os.getenv("TRADER_NEGATIVE_LIMIT", "1000000"))
TRADER_SELL_AFTER_FALLS = 2
# Sales stop here: an eleven, three reserves and two spare. At 14 every
# signing was matched by a sale and one injury left a line without cover.
# The league's fifteen is a draft rule only.
TRADER_MIN_SQUAD = 16
# A bench player projected below auto-bid's signing floor (T4) is sold
# whatever his price does: he will not do much, and his money buys a riser.
TRADER_DEAD_SF = 300
# Days a signing is kept through a falling price: auto-bid signs on projection,
# and selling him on the first dip buys high and sells low. A week: across the
# league's flips, the ones sold within seven days were up most often.
TRADER_HOLD_DAYS = 7
# Days back the trader looks for the last eleven computed with the Oráculo
# blend on, whose starters it holds: the blend is off while a round is in
# play, usually two or three mornings, and an older eleven means little.
TRADER_ELEVEN_LOOKBACK_DAYS = 4
# A player scoring this many points a game, over at least five games, is not
# sold for a falling price or a low projection: a slump passes and his price
# comes back.
TRADER_KEEP_PPG = float(os.getenv("TRADER_KEEP_PPG", "5.5"))
TRADER_KEEP_MIN_GAMES = 5
# Biwenger locks a signing's clause for two weeks.
CLAUSE_LOCK_DAYS = 14
# An injured or doubtful bench player is sold once his expected return misses
# this many rounds, unless his price reaches the star line: the price of the
# `TRADER_STAR_RANK`-th most expensive player in today's catalogue, or
# `TRADER_STAR_PRICE` when the catalogue is not read. A star's price comes back
# with him.
TRADER_ABSENCE_ROUNDS = 2
TRADER_STAR_RANK = 40
TRADER_STAR_PRICE = 6_400_000
# Signings stop at this many players from one club: a bad day for a club costs
# every player you own from it. Auto-bid and the trader both read it.
MAX_PLAYERS_PER_CLUB = 3
TRADER_BUY_AFTER_RISES = 3
# The league's median overpay on a market buy is +1.7 %; a little over it wins
# the uncontested ones without chasing the contested.
TRADER_BUY_MARGIN = 0.03
TRADER_BUY_MIN_SF = 300
# The squad is listed daily at this percent of its market value; a planned
# sell takes the best offer for him alone worth at least this share of it.
TRADER_LIST_PERCENT = 100
TRADER_MIN_SALE_SHARE = 0.95

# --- DAILY LINEUP (daily digest only) ---
# The digest sets the best lineup on Biwenger every morning. Off switches the
# step off without a deploy; the manual `POST /lineups/auto-pick` (bot's
# /alinear) is never affected, and stays the way to re-align closer to kickoff.
DAILY_LINEUP_ENABLED = os.getenv("DAILY_LINEUP_ENABLED", "true").lower() != "false"
# The same switch for the lineup the kick-off tick sets; the tick's other
# checks keep running when it is off.
KICKOFF_LINEUP_ENABLED = os.getenv("KICKOFF_LINEUP_ENABLED", "true").lower() != "false"


# In a round split over months, a player whose game is played in another week
# has no number for it: he is valued on his number for another game, capped by
# his season points per game, times this. Below 1 because the game is far off
# and he may be injured, dropped or gone by then. Set by hand, not measured.
LINEUP_STAND_IN_WEIGHT = float(os.getenv("LINEUP_STAND_IN_WEIGHT", "0.85"))

# A player Jornada Perfecta leaves out of its projected XI still starts when
# his projection clears this, because JP is guessing the lineup and a guess
# about a 659 is worth less than the 659. Below it he keeps the old treatment:
# ranked under everyone certain to play, but still ahead of an empty slot.
# Tunable without a deploy — the right value is a judgement, not a measurement:
#   gcloud run services update biwenger-api \
#     --update-env-vars LINEUP_SUB_STARTS_ABOVE=400
#
# The default is what production actually runs. It read 350 for a while and the
# service read 300, so the number in the repo was one nobody executed and the
# backlog spent that time asking whether 350 was right.
LINEUP_SUB_STARTS_ABOVE = int(os.getenv("LINEUP_SUB_STARTS_ABOVE", "300"))

# What the rebuild leaves in the account, if anything. Zero by default: the
# money a raid pays out lands in this same balance, so it is already the money
# the plan is spending, and a clausulazo is paid in cash rather than against
# `max_bid` — which is exactly what guarantees the manager is never left having
# to sell to settle up. Hoarding part of it buys the chance to retaliate at the
# price of a squad that cannot field an eleven, and the squad wins.
#
# Kept as a knob rather than deleted: a manager who would rather hold fire can
# set one, and the planner treats it as a preference, spending into it when it
# is what stands between them and a legal eleven.
EMERGENCY_CASH_FLOOR = int(os.getenv("EMERGENCY_CASH_FLOOR", "0"))

# When a rival's clause is worth paying (`logic/clause_rails.py`), read by
# `/recomendar`, `/emergencia` and the pre-freeze proposal. What is paid over
# the player's value goes to the seller on the day. Gain is the best eleven's
# projection plus its captain's.
CLAUSE_MAX_VALUE_RATIO = float(os.getenv("CLAUSE_MAX_VALUE_RATIO", "1.25"))
LEADER_MAX_VALUE_RATIO = float(os.getenv("LEADER_MAX_VALUE_RATIO", "1.10"))
CLAUSE_MIN_GAIN_PER_M = float(os.getenv("CLAUSE_MIN_GAIN_PER_M", "25"))

# The one-tap clause proposal ninety minutes before each clause freeze
# (`logic/clause_offence.py`). It only proposes; `off` silences it.
CLAUSE_PROPOSALS = os.getenv("CLAUSE_PROPOSALS", "on").strip().lower()

# The evening's last tick reviews the day's waiting bids
# (`logic/bid_recheck.py`): `dry_run` reports the bids hit by news and the free
# cash, `off` skips it. There is no `live` yet: withdrawing a bid needs a call
# the SDK does not have.
BID_RECHECK = os.getenv("BID_RECHECK", "dry_run").strip().lower()

# How long an approved rebuild plan stays executable. Clause values move, so a
# basket approved and forgotten is a basket priced against a market that no
# longer exists.
REBUILD_PLAN_TTL_SECONDS = int(os.getenv("REBUILD_PLAN_TTL_SECONDS", "1800"))

# Whether an offer the algorithm rejects gets its own Telegram message.
# Listing a squad on the market returns one offer per player, so the inbox
# answers with fifteen notifications to say "no" fourteen times. Off by
# default: rejected offers collapse into a single no-button digest, which
# still names every one and its price. Set to 0 to get a message per offer
# back — the same knob, no deploy:
#   gcloud run services update biwenger-api \
#     --update-env-vars OFFERS_MUTE_REJECTED=0
OFFERS_MUTE_REJECTED = os.getenv("OFFERS_MUTE_REJECTED", "1") not in ("0", "false", "")

# Offers the morning digest may accept without the owner's tap: scored ACEPTAR,
# for a player outside the best eleven and the saved lineup, never a keeper,
# with the squad left above `TRADER_MIN_SQUAD`, an eleven that plays and a
# reserve in every line. `live` accepts; `dry_run` keeps the card and says it
# would have; anything else leaves every offer to the owner. Only the exact
# value `live` accepts.
OFFERS_AUTO_ACCEPT = os.getenv("OFFERS_AUTO_ACCEPT", "dry_run").strip().lower()

# --- ORÁCULO BLEND (see logic/custom_prediction.py) ------------------------
# A second opinion nudges the JP-based projection; it never replaces it. All
# five knobs are env-tunable without a deploy, calibrated against a real
# squad rather than guessed.

# Which Oráculo points the blend reads. `all`: its number for every player,
# from the one route that has it (LaLiga Fantasy scale, read as a ranking by
# the percentile map). `lists`: SofaScore points for the ~40 players on its
# lists, which leaves a full table under `ORACULO_MIN_COVERAGE` and so on
# Jornada Perfecta alone. Anything else reads as `lists`.
ORACULO_POINTS = os.getenv("ORACULO_POINTS", "all").strip().lower()

# Weight given to the Oráculo side of the blend, once converted to JP's
# scale. 0.30 moves enough for real disagreement to matter without letting
# one odd read reorder the squad.
ORACULO_W = float(os.getenv("ORACULO_W", "0.30"))

# Caps how far the blend can move jp_sf, either way, as a fraction of
# jp_sf. A plain weighted average drags outliers toward the population
# median — a backup keeper at JP 12 came out 37 (+212%) purely for existing
# in Oráculo's feed. The clamp only bites on outliers; the body of the
# distribution is unaffected.
ORACULO_MAX_MOVE = float(os.getenv("ORACULO_MAX_MOVE", "0.25"))

# Bonus per qualifying shortlist a player is on, capped at 3 (so +9% max) —
# below the ±25% the blend itself can move. A shortlist mark is a hint,
# not a verdict.
ORACULO_LIST_BONUS = float(os.getenv("ORACULO_LIST_BONUS", "0.03"))

# Minimum share of the players Jornada Perfecta projects that Oráculo must
# have points for before the blend runs at all, decided once per request so
# every table reads the same projection. A partial blend is worse than none:
# whoever Oráculo happened to have looked at first jumps the queue for no
# reason anyone can see. With `ORACULO_POINTS=lists` the league stays under
# this floor and reads Jornada Perfecta alone; 0 blends whoever has points.
ORACULO_MIN_COVERAGE = float(os.getenv("ORACULO_MIN_COVERAGE", "0.60"))

# Below this starting-XI probability (%), damp Oráculo's contribution to
# the blend toward zero rather than reward it. `expectedPoints ==
# predictedPoints × chance` on the source API, so the number is already
# post-chance and adding a further chance bonus would double-count it.
ORACULO_CHANCE_FLOOR = int(os.getenv("ORACULO_CHANCE_FLOOR", "25"))

# --- GCP TARGETS (the api needs to trigger the scraper Cloud Run Job) ---
GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "biwenger-tools")
CLOUD_RUN_REGION = os.getenv("CLOUD_RUN_REGION", "europe-southwest1")
SCRAPER_JOB_NAME = os.getenv("SCRAPER_JOB_NAME", "biwenger-scraper-data")

# Deployed version metadata (set by CI, see deploy.yml). Used by /version.
GIT_COMMIT = os.getenv("GIT_COMMIT", "local")
DEPLOY_TIME = os.getenv("DEPLOY_TIME", "")

# --- SEASON ----------------------------------------------------------------
# Every season-scoped surface (draft Firestore layout, periódico bucket prefix)
# reads the web package's `TEMPORADA_ACTUAL` env var
# (packages/biwenger_tools/web/config.py) so all of them roll over together
# with a single deploy.yml bump.
CURRENT_SEASON = os.getenv("TEMPORADA_ACTUAL", "26-27")

# --- LEAGUE NEWSPAPER (see logic/periodico.py) -----------------------------
# Public bucket the web reads its front pages from — same default as
# `PERIODICO_BUCKET` in packages/biwenger_tools/web/config.py, which resolves
# the URLs on the other side.
PERIODICO_BUCKET = os.getenv("PERIODICO_BUCKET", "biwenger")

# --- DRAFT (annual snake draft, see logic/draft.py + logic/draft_service.py) ---
DRAFT_SEASON = CURRENT_SEASON

# Frozen closed-market CSV (see .claude/skills/draft). Read from a public
# bucket object rather than bundled into the image: the `python_service` macro
# only ships `templates/` and `static/`, and a corrected export must not need a
# new image the night before the draft. Warm instances cache the old copy, so a
# re-upload still needs a new revision (OPERATIONS.md) before the next pick.
DRAFT_MARKET_CSV_URL = os.getenv(
    "DRAFT_MARKET_CSV_URL",
    f"https://storage.googleapis.com/biwenger/draft/{DRAFT_SEASON}/market.csv",
)

# Offline fallback used when `DRAFT_MARKET_CSV_URL` is blank (tests, laptop).
DRAFT_MARKET_CSV_PATH = os.getenv("DRAFT_MARKET_CSV_PATH", "")

# Telegram user id allowed to call `/draft/undo`. Must be a *user* id, which is
# always positive — it cannot be derived from `TELEGRAM_CHAT_ID`, since the
# owner chat is itself a group and so carries a negative id that matches nobody.
DRAFT_ADMIN_TELEGRAM_ID = (
    _TELEGRAM_CFG.get("draft_admin_telegram_id")
    or os.getenv("DRAFT_ADMIN_TELEGRAM_ID")
    or ""
).strip()

# Gate on the Biwenger *writes* the draft makes (`transfer_player` /
# `revert_transfer`). Default False: validation, state and Firestore all
# run normally, but no player ever actually changes hands until this is
# flipped on for the live draft session.
_DRAFT_APPLY_RAW = os.getenv("DRAFT_APPLY_TO_BIWENGER", "false").strip().lower()
DRAFT_APPLY_TO_BIWENGER = _DRAFT_APPLY_RAW in ("1", "true", "yes")
