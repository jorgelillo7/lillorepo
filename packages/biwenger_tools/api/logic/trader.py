"""Which players to sell and to buy on price streaks. Pure: no I/O.

Sell the squad's fallers and the bench that will not do much, buy the
market's risers, and let the one pay for the other, inside the owner's limits:
the starters of the best eleven are never sold — good players are kept for
their points and only the rest rotates on price — the squad must still field
an eleven that plays, and on the eve of a
round the wallet may not end below zero. Away from a round it may go negative
down to a limit, because the whole squad is on sale every day and something
sells by the next morning.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from html import escape

from core.constants import MADRID_TZ
from core.sdk.telegram import NBSP, rich_table
from packages.biwenger_tools.api.logic import lineup
from packages.biwenger_tools.api.logic.price_history import streak
from packages.biwenger_tools.api.player_formatting import CANNOT_PLAY, availability


@dataclass(frozen=True)
class Rules:
    sell_after_falls: int
    buy_after_rises: int
    buy_margin: float
    buy_min_sf: int
    max_squad: int
    min_squad: int
    # A bench player projected below this is sold whatever his price does.
    dead_sf: int
    # A signing is not sold for this long, on price or projection.
    hold_days: int = 0
    # Biwenger locks a signing's clause this long: a new keeper cannot be
    # claused, so the old one is kept as free cover until it ends.
    clause_lock_days: int = 0
    # An absence that misses this many rounds is a sale; a shorter one is held.
    absence_rounds: int = 2
    # A player priced at or above this is never sold for an absence: a star's
    # price comes back with him. 0 protects nobody.
    star_price: int = 0
    # Never sell the only reserve of an outfield line.
    keep_line_reserves: bool = False
    # No buy from a club the squad already holds this many of; 0 is no cap.
    max_per_club: int = 0
    # Sell the keeper the eleven leaves out, once the starting keeper's clause
    # lock has ended. Off, every keeper sale is only advised.
    sell_spare_keeper: bool = False
    # A player scoring this many points a game over at least `keep_min_games`
    # is not sold for a falling price or a low projection: a slump passes and
    # his price comes back. 0 protects nobody.
    keep_ppg: float = 0.0
    keep_min_games: int = 0


@dataclass(frozen=True)
class Move:
    row: dict
    amount: int
    streak: int
    reason: str = ""


@dataclass(frozen=True)
class Plan:
    sells: list[Move]
    buys: list[Move]
    cash: int
    cash_after: int
    floor: int
    round_eve: bool
    held: list[tuple[dict, str]] = field(default_factory=list)
    skipped: list[tuple[dict, str]] = field(default_factory=list)
    waiting: list[Move] = field(default_factory=list)
    # Keepers the rules would sell: reported as advice, never sold.
    advised: list[Move] = field(default_factory=list)


def round_eve(rounds: list[dict] | None, now: float) -> bool:
    """Whether a round's first match still to be played falls tomorrow or the
    day after, Madrid time. A bid placed this morning settles around 07:00
    tomorrow, and nothing sells to repair a negative wallet, so a bid two days
    out still lands red at the kickoff. The day of the match itself is not an
    eve: that morning's bids settle after it has started, and the rule is the
    balance at the exact moment the round starts.

    Only rounds still `pending` start; the games left in one already under way
    do not. A postponed round stays `pending` with most of its games played,
    so only games not yet played count. An unreadable calendar answers True,
    the careful side.
    """
    starts = round_starts(rounds, now)
    if not starts:
        return True
    today = datetime.fromtimestamp(now, MADRID_TZ).date()
    near = {today + timedelta(days=1), today + timedelta(days=2)}
    return any(datetime.fromtimestamp(s, MADRID_TZ).date() in near for s in starts)


def round_starts(rounds: list[dict] | None, now: float) -> tuple[float, ...]:
    """When each pending round starts, soonest first: the first of its games
    not yet played. The eleven freezes there, so these are the rounds a
    player out until a given day misses."""
    starts = [
        min(unplayed)
        for r in rounds or []
        if r.get("status") == "pending"
        and (
            unplayed := [
                g["date"]
                for g in r.get("games") or []
                if g.get("date") and g["date"] > now and g.get("status") != "finished"
            ]
        )
    ]
    return tuple(sorted(starts))


def best_eleven_ids(rows: list[dict]) -> set:
    """The ids the lineup search would start today. Works on copies."""
    result = lineup.solve_lineup([dict(r) for r in rows])
    return {row["bw_id"] for row, _ in (result or {}).get("starters") or [] if row}


def has_eleven(rows: list[dict]) -> bool:
    """Whether `rows` field a full eleven of players the projection expects to play.

    Works on copies: the lineup search marks the rows it is given.
    """
    result = lineup.solve_lineup([dict(r) for r in rows])
    starters = (result or {}).get("starters") or []
    return len(starters) == 11 and all(
        row is not None and lineup.plays(row) for row, _ in starters
    )


def _days_held(row: dict, now: float) -> int | None:
    signed = row.get("acq_date")
    return None if not signed else int((now - signed) // 86_400)


# A player sold or claused is not bought back for this long.
REBUY_DAYS = 14


# Without a calendar, an absence this long stands in for `absence_rounds`.
LONG_ABSENCE_DAYS = 14

_RETURN_DAY = {"principios": 5, "mediados": 15, "finales": 25}
_STALE_DAYS = 60
_MONTHS = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre "
    "noviembre diciembre"
).split()
# Jornada Perfecta's statuses for a player who is out or may be.
_ABSENT = CANNOT_PLAY | {"doubt"}


def star_price(prices: dict[int, int], rank: int) -> int | None:
    """The price of the `rank`-th most expensive player, or `None` when the
    catalogue holds fewer."""
    ordered = sorted(prices.values(), reverse=True)
    return ordered[rank - 1] if len(ordered) >= rank else None


def absence_days(jp_player: dict | None, now: float) -> float | None:
    """Days until an absent player is expected back, from Jornada Perfecta's
    `estimatedReturn` ("Finales de noviembre", "Vuelta indefinida", "Vuelta
    inminente"): `inf` for indefinite, 0 for imminent or a date already past,
    `None` when he is not absent or no estimate is given.

    An estimate up to `_STALE_DAYS` past is stale and reads as back; an earlier
    date is next year's, so the new year never turns a stale estimate into a
    long absence.
    """
    jp = jp_player or {}
    if jp.get("status") not in _ABSENT:
        return None
    text = (jp.get("estimatedReturn") or "").strip().lower()
    if not text:
        return None
    if "indefinida" in text:
        return float("inf")
    if "inminente" in text:
        return 0
    words = text.replace(" de ", " ").split()
    if len(words) != 2 or words[0] not in _RETURN_DAY or words[1] not in _MONTHS:
        return None
    today = datetime.fromtimestamp(now, MADRID_TZ).date()
    month = _MONTHS.index(words[1]) + 1
    day = _RETURN_DAY[words[0]]
    back = next(
        d
        for d in (date(y, month, day) for y in range(today.year - 1, today.year + 2))
        if (today - d).days <= _STALE_DAYS
    )
    return max(0, (back - today).days)


def _long_absence(row: dict, now: float, rules: Rules, kickoffs=()) -> bool:
    """Out for `rules.absence_rounds` rounds or more, counted on the rounds'
    first kick-offs so an international break costs nothing — or, without a
    calendar, for `LONG_ABSENCE_DAYS`. Never a player priced at
    `rules.star_price` or more."""
    days = absence_days(row.get("jp_player"), now)
    if days is None:
        return False
    if rules.star_price and int(row.get("price") or 0) >= rules.star_price:
        return False
    if days == float("inf"):
        return True
    if not kickoffs:
        return days >= LONG_ABSENCE_DAYS
    back = now + days * 86_400
    return sum(1 for k in kickoffs if now < k < back) >= rules.absence_rounds


def _deadwood(row: dict, rules: Rules, now: float = 0.0, kickoffs=()) -> bool:
    """A bench player who would play and still projects under `dead_sf`, or
    one out for `LONG_ABSENCE_DAYS` or more. A suspension or a short injury
    zeroes the projection for a match or two; it says nothing about the
    player — Pape Gueye, sent off on 24/10, read as deadwood until this."""
    if _long_absence(row, now, rules, kickoffs):
        return True
    if availability(row.get("jp_player")) == "out":
        return False
    if absence_days(row.get("jp_player"), now) is not None:
        return False
    return lineup.projected_sf(row) < rules.dead_sf


def _good_season(row: dict, rules: Rules) -> bool:
    """Whether his season output says a slump is only a slump."""
    per_game = row.get("points_per_game")
    return bool(
        rules.keep_ppg
        and per_game is not None
        and per_game >= rules.keep_ppg
        and (row.get("games") or 0) >= rules.keep_min_games
    )


def bench_lines(rows: list[dict]) -> set:
    """The outfield lines the squad has a reserve for: a player outside the
    best eleven whom the projection expects to play, in any line he can play.
    The keeper's line is left out — a second keeper is a sale of its own."""
    starters = best_eleven_ids(rows)
    return {
        line
        for r in rows
        if r["bw_id"] not in starters and lineup.plays(r)
        for line in _lines(r)
    } & {lineup.DEF, lineup.MID, lineup.FWD}


def _lines(row: dict) -> set:
    """Every line a player can be fielded in: his position and `alt_positions`."""
    return {row.get("position_id"), *(row.get("alt_positions") or [])} - {None}


def eleven_to_hold(elevens: dict[date, tuple[set, bool]], yesterday: date) -> set:
    """The starters to hold besides today's: the newest eleven in `elevens`
    computed with the Oráculo blend on, else `yesterday`'s, else none.
    Today's eleven may run on JP alone, and only an eleven computed the same
    way says the player lost his place."""
    blended = [day for day, (_, on) in elevens.items() if on]
    if blended:
        return set(elevens[max(blended)][0])
    return set(elevens.get(yesterday, (set(), False))[0])


def plan_sells(
    squad: list[dict],
    history: list[dict[int, int]],
    rules: Rules,
    now: float = 0.0,
    kickoffs: tuple = (),
    recent_eleven: frozenset | set = frozenset(),
) -> tuple[list[Move], list[tuple[dict, str]], list[dict], list[Move]]:
    """`(sells, held, keep, advised)`: the players to sell at today's price — the
    fallers, and the bench projected below `dead_sf` whatever his price —
    weakest projection first, and why the others stay. Never a starter of the
    best eleven, nor of `recent_eleven` (`eleven_to_hold`) — the projection
    switches source around every round, and a switch must not sell a
    starter — never below
    `min_squad` — an eleven and a bench — never one whose sale leaves no
    eleven that plays, never one with a good season (`keep_ppg`) for a
    slump, and never anyone signed less than
    `hold_days` ago — auto-bid signs at the same floor `dead_sf` reads, so a
    few points of projection noise must not undo a signing days later. A
    keeper left out of the eleven goes too, whatever his price: a manager's
    only keeper cannot be claused, a second one exposes both. A keeper the
    rules would sell lands in `advised` instead and stays in `keep`: keepers
    are the owner's call."""
    starters = best_eleven_ids(squad)
    keepers = [r for r in squad if r.get("position_id") == lineup.GK]
    starting = [r for r in keepers if r["bw_id"] in starters]
    # While the starter is new he cannot be claused anyway, so the old keeper
    # costs nothing as cover — and a clause on him pays above his value.
    covering = any(
        (d := _days_held(r, now)) is not None and d < rules.clause_lock_days
        for r in starting
    )
    spare_keepers = (
        {r["bw_id"] for r in keepers if r["bw_id"] not in starters}
        if len(keepers) > 1
        else set()
    )
    keeper_cover = spare_keepers if covering else set()
    fallers = sorted(
        (
            (row, s)
            for row in squad
            if (s := streak(history, row["bw_id"])) <= -rules.sell_after_falls
            or _deadwood(row, rules, now, kickoffs)
            or row["bw_id"] in spare_keepers
        ),
        key=lambda rs: (lineup.projected_sf(rs[0]), rs[1]),
    )
    keep = list(squad)
    sells: list[Move] = []
    advised: list[Move] = []
    held: list[tuple[dict, str]] = []
    for row, s in fallers:
        if row["bw_id"] in starters:
            held.append((row, "titular del mejor once"))
            continue
        if row["bw_id"] in recent_eleven:
            held.append((row, "titular de un once reciente"))
            continue
        long_absence = _long_absence(row, now, rules, kickoffs)
        if availability(row.get("jp_player")) == "out" and not long_absence:
            # Suspended or briefly injured: out of the eleven and falling in
            # price for a reason that ends soon. Selling then is selling at
            # the bottom.
            held.append((row, "no puede jugar ahora; se valora cuando vuelva"))
            continue
        if row["bw_id"] in keeper_cover:
            held.append((row, "cubre al portero nuevo mientras está protegido"))
            continue
        days = _days_held(row, now)
        spare = row["bw_id"] in spare_keepers
        dead = _deadwood(row, rules, now, kickoffs)
        if days is not None and days < rules.hold_days:
            held.append((row, f"fichado hace {days} días, protegido {rules.hold_days}"))
            continue
        if len(keep) - 1 < rules.min_squad:
            held.append((row, "plantilla mínima"))
            continue
        rest = [r for r in keep if r["bw_id"] != row["bw_id"]]
        if not has_eleven(rest):
            held.append((row, "sin él no queda un once que juegue"))
            continue
        if (
            rules.keep_line_reserves
            and not spare
            and bench_lines(keep) - bench_lines(rest)
        ):
            # One injury in his line and the eleven would play a man short.
            held.append((row, "único suplente de su línea"))
            continue
        if not spare and not long_absence and _good_season(row, rules):
            held.append(
                (row, f"buena temporada ({row['points_per_game']:.1f} pts/partido)")
            )
            continue
        falling = s <= -rules.sell_after_falls
        if spare:
            why = "segundo portero: con dos, los dos se pueden clausular"
        elif long_absence:
            back = (row.get("jp_player") or {}).get("estimatedReturn")
            why = f"baja larga: vuelve {str(back).lower()}"
        elif dead:
            why = f"proyección baja (SF {lineup.projected_sf(row)})" + (
                f", {-s} días bajando" if falling else ""
            )
        else:
            why = ""
        move = Move(row, int(row.get("price") or 0), s, why)
        if row.get("position_id") == lineup.GK and not (
            spare and rules.sell_spare_keeper
        ):
            advised.append(move)
            continue
        keep = rest
        sells.append(move)
    return sells, held, keep, advised


def plan_buys(
    keep: list[dict],
    market: list[dict],
    history: list[dict[int, int]],
    *,
    wallet: int,
    floor: int,
    rules: Rules,
    already_bid: frozenset | set = frozenset(),
    recently_owned: frozenset | set = frozenset(),
) -> tuple[list[Move], list[tuple[dict, str]], int]:
    """`(buys, skipped, wallet_after)`: the risers to bid on while the wallet
    stays at or above `floor` — the thinnest line first, then the best
    projection; a versatile player counts on every line he can play. Bids
    already waiting count towards `max_squad`. Never a goalkeeper: a manager's
    only keeper cannot be claused, a second one can. A riser with a bid
    already waiting is left alone and listed in `skipped`, and so is one the
    squad held in the last
    `REBUY_DAYS` (`recently_owned`): buying back the player just sold is the
    same player for more.
    `max_per_club` counts the best eleven's starters, the bids waiting and the
    day's buys — never the bench, so weak reserves cannot block a good one."""
    owned = {r["bw_id"] for r in keep}
    risers = [
        (row, s)
        for row in market
        if row["bw_id"] not in owned
        and row.get("position_id") != lineup.GK
        and (s := streak(history, row["bw_id"])) >= rules.buy_after_rises
        and lineup.projected_sf(row) >= rules.buy_min_sf
    ]
    line = Counter(p for r in keep for p in _lines(r))
    starters = best_eleven_ids(keep)
    clubs = Counter(
        r.get("team_id")
        for r in [r for r in keep if r["bw_id"] in starters]
        + [m for m in market if m["bw_id"] in already_bid]
        if r.get("team_id") is not None
    )
    buys: list[Move] = []
    # Named rather than dropped: a riser auto-bid already bid on is one the
    # trader wanted too, and leaving him out made its summary read as wanting
    # other players.
    skipped: list[tuple[dict, str]] = [
        (row, "ya tiene puja tuya esperando (auto-bid o manual)")
        for row, _ in risers
        if row["bw_id"] in already_bid
    ]
    risers = [(row, s) for row, s in risers if row["bw_id"] not in already_bid]
    skipped += [
        (row, f"lo tuviste hace menos de {REBUY_DAYS} días")
        for row, _ in risers
        if row["bw_id"] in recently_owned
    ]
    risers = [(row, s) for row, s in risers if row["bw_id"] not in recently_owned]
    while risers:
        row, s = min(
            risers,
            key=lambda rs: (
                min((line[p] for p in _lines(rs[0])), default=0),
                -lineup.projected_sf(rs[0]),
                -rs[1],
            ),
        )
        risers.remove((row, s))
        if len(keep) + len(already_bid) + len(buys) >= rules.max_squad:
            skipped.append((row, "plantilla llena"))
            continue
        club = row.get("team_id")
        if (
            rules.max_per_club
            and club is not None
            and clubs[club] >= rules.max_per_club
        ):
            skipped.append((row, f"ya hay {clubs[club]} de su equipo"))
            continue
        bid = round(int(row.get("price") or 0) * (1 + rules.buy_margin))
        if wallet - bid < floor:
            skipped.append((row, "no cabe en el saldo"))
            continue
        wallet -= bid
        buys.append(Move(row, bid, s))
        line.update(_lines(row))
        if club is not None:
            clubs[club] += 1
    return buys, skipped, wallet


def plan(
    squad: list[dict],
    market: list[dict],
    history: list[dict[int, int]],
    *,
    cash: int,
    round_eve: bool,
    negative_limit: int,
    rules: Rules,
    committed: int = 0,
    already_bid: frozenset | set = frozenset(),
    now: float = 0.0,
    recently_owned: frozenset | set = frozenset(),
    kickoffs: tuple = (),
    recent_eleven: frozenset | set = frozenset(),
) -> Plan:
    """The day's sells and bids, the sells assumed sold at today's price. Bids
    already waiting (`committed`) are spent; `floor` is the lowest the wallet
    may end at."""
    sells, held, keep, advised = plan_sells(
        squad, history, rules, now, kickoffs, recent_eleven
    )
    floor = 0 if round_eve else -negative_limit
    buys, skipped, wallet = plan_buys(
        keep,
        market,
        history,
        wallet=cash + sum(m.amount for m in sells) - committed,
        floor=floor,
        rules=rules,
        already_bid=already_bid,
        recently_owned=recently_owned,
    )
    return Plan(
        sells, buys, cash, wallet, floor, round_eve, held, skipped, advised=advised
    )


def one_player_sale(offer: dict) -> bool:
    """Whether the offer buys exactly one player outright. A loan, or an offer
    for several, is not worth what its amount says against one price."""
    players = offer.get("requestedPlayers") or []
    return (
        len(players) == 1
        and offer.get("type", "purchase") == "purchase"
        and not offer.get("offeredPlayers")
    )


def sale_offers(
    sells: list[Move], inbox: list[dict], min_share: float
) -> list[tuple[Move, dict]]:
    """For each planned sell, the best received offer for him alone worth at
    least `min_share` of his price. Offers for anyone else, or for him with
    others, or on loan, are never returned."""
    taken = []
    for move in sells:
        pid = move.row["bw_id"]
        offers = [
            o
            for o in inbox
            if one_player_sale(o)
            and o["requestedPlayers"] == [pid]
            and (o.get("amount") or 0) >= move.amount * min_share
        ]
        if offers:
            taken.append((move, max(offers, key=lambda o: o["amount"])))
    return taken


def _eur(amount: int) -> str:
    return f"{amount / 1e6:.2f} M".replace(".", ",")


def report(result: Plan, live: bool, keeper_dry_run: bool = False) -> str | None:
    """The Telegram summary, in Spanish, HTML-escaped, or `None` when nothing
    moves. `keeper_dry_run` says the advised spare keeper would be sold once
    keeper sales go live."""
    title = "🤖 <b>Mercado automático</b>" + (
        "" if live else " — <i>simulación, no se ha tocado nada</i>"
    )
    verb_sell, verb_buy = ("Vendo", "Pujo") if live else ("Vendería", "Pujaría")
    if not (result.sells or result.waiting or result.advised or result.buys):
        return None
    lines = [title, ""]
    if result.round_eve:
        lines.append(
            "⚠️ La jornada empieza en dos días o menos: el saldo no puede "
            "quedar en negativo."
        )
    lines.append(f"Saldo {_eur(result.cash)} → {_eur(result.cash_after)}")
    lines.append("")
    lines.append(
        f"<b>{verb_sell}</b>"
        if result.sells or result.waiting
        else f"{verb_sell}: nadie"
    )
    for m in result.sells:
        why = m.reason or f"{-m.streak} días bajando"
        lines.append(f"• {escape(m.row['name'])} — {_eur(m.amount)}, {why}")
    for m in result.waiting:
        lines.append(
            f"• <i>{escape(m.row['name'])}: a la venta, sin oferta aceptable aún</i>"
        )
    for row, why in result.held:
        lines.append(f"• <i>se queda {escape(row['name'])}: {why}</i>")
    if result.advised:
        lines.append("")
        lines.append(
            "<b>Vendería el portero</b> (prueba: aún no vende porteros solo)"
            if keeper_dry_run
            else "<b>Te aconsejo vender</b> (portero: lo vendes tú)"
        )
    for m in result.advised:
        why = m.reason or f"{-m.streak} días bajando"
        lines.append(f"• {escape(m.row['name'])} — {_eur(m.amount)}, {why}")
    lines.append("")
    lines.append(f"<b>{verb_buy}</b>" if result.buys else f"{verb_buy}: por nadie")
    for m in result.buys:
        lines.append(
            f"• {escape(m.row['name'])} — {_eur(m.amount)}, {m.streak} días subiendo"
        )
    for row, why in result.skipped:
        lines.append(f"• <i>{escape(row['name'])}: {why}</i>")
    return "\n".join(lines)


def report_rich(result: Plan, live: bool, keeper_dry_run: bool = False) -> str | None:
    """`report` as rich-message HTML: each list of moves a table of player,
    amount and reason; what stays and what is skipped as paragraphs. `None`
    when nothing moves."""
    if not (result.sells or result.waiting or result.advised or result.buys):
        return None
    verb_sell, verb_buy = ("Vendo", "Pujo") if live else ("Vendería", "Pujaría")

    def amount(m: Move) -> str:
        return _eur(m.amount).replace(" ", NBSP)

    def falling(m: Move) -> str:
        return escape(m.reason) if m.reason else f"{-m.streak} días bajando"

    def table(rows: list[list[str]]) -> str:
        return rich_table(rows, header=["Jugador", "Importe", "Por qué"], right=(1,))

    def italic(items: list[str]) -> str:
        return "".join(f"<p><i>{item}</i></p>" for item in items)

    title = "<h3>🤖 Mercado automático</h3>" + (
        "" if live else "<p><i>Simulación, no se ha tocado nada.</i></p>"
    )
    parts = [title]
    if result.round_eve:
        parts.append(
            "<p>⚠️ La jornada empieza en dos días o menos: el saldo no puede "
            "quedar en negativo.</p>"
        )
    parts.append(
        f"<p>Saldo {_eur(result.cash).replace(' ', NBSP)} → "
        f"{_eur(result.cash_after).replace(' ', NBSP)}</p>"
    )
    if result.sells:
        parts.append(f"<p><b>{verb_sell}</b></p>")
        parts.append(
            table(
                [[escape(m.row["name"]), amount(m), falling(m)] for m in result.sells]
            )
        )
    elif not result.waiting:
        parts.append(f"<p>{verb_sell}: nadie</p>")
    parts.append(
        italic(
            [
                f"{escape(m.row['name'])}: a la venta, sin oferta aceptable aún"
                for m in result.waiting
            ]
            + [f"se queda {escape(row['name'])}: {why}" for row, why in result.held]
        )
    )
    if result.advised:
        parts.append(
            "<p><b>Vendería el portero</b> (prueba: aún no vende porteros solo)</p>"
            if keeper_dry_run
            else "<p><b>Te aconsejo vender</b> (portero: lo vendes tú)</p>"
        )
        parts.append(
            table(
                [[escape(m.row["name"]), amount(m), falling(m)] for m in result.advised]
            )
        )
    if result.buys:
        parts.append(f"<p><b>{verb_buy}</b></p>")
        parts.append(
            table(
                [
                    [escape(m.row["name"]), amount(m), f"{m.streak} días subiendo"]
                    for m in result.buys
                ]
            )
        )
    else:
        parts.append(f"<p>{verb_buy}: por nadie</p>")
    parts.append(
        italic([f"{escape(row['name'])}: {why}" for row, why in result.skipped])
    )
    return "".join(parts)
