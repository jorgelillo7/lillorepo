<div align="center">

<img src="web/icon-192.png" width="112" alt="">

# La penúltima

**Rounds at a bar, from everybody's phone.**

[![Open the page](https://img.shields.io/badge/web-open-FF9F1C?logo=googlechrome&logoColor=white)](https://penultima.jorgelillo.workers.dev)
[![On Google Play](https://img.shields.io/badge/Google_Play-install-34A853?logo=googleplay&logoColor=white)](https://play.google.com/store/apps/details?id=com.jorgelillo.penultima)
[![CI](https://github.com/jorgelillo7/lillorepo/actions/workflows/ci.yml/badge.svg)](https://github.com/jorgelillo7/lillorepo/actions/workflows/ci.yml)

![JavaScript, no framework](https://img.shields.io/badge/JavaScript-no_framework-F7DF1E?logo=javascript&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Cloudflare Workers](https://img.shields.io/badge/Cloudflare-Workers_·_D1_·_Durable_Objects-F38020?logo=cloudflare&logoColor=white)
![Vitest](https://img.shields.io/badge/Vitest-6E9F18?logo=vitest&logoColor=white)

<img src="docs/screens.png" width="760" alt="Four screens: the round button, the drinks to choose from, the list for the bar and the bill">

</div>

"La penúltima": rounds at a bar, from everybody's phone. Somebody says "¡Otra ronda!",
each one at the table answers what they want, one list comes out to read at the bar,
and at the end the bill says who owes what to whom. Anyone with the table's link
is at the table: nothing to install, and nobody needs an account.

Its address is `https://penultima.jorgelillo.workers.dev`: a Cloudflare Worker on the
free plan that answers only `/api/*`, the page as static assets, each table's state
in D1, Cloudflare's SQLite, and one small Durable Object per table that passes each
change on to the open pages. Node, outside Bazel, like `wishlist`. The page text is in
Spanish.

## Stack

| Part | Made with | Why |
|---|---|---|
| Page | HTML, CSS and JavaScript modules, no framework and no build step | Loads fast on a bar's signal; what is in `web/` is what is served |
| Server | TypeScript on Cloudflare Workers | Always on, with no machine to look after, inside the free plan |
| Data | D1 (SQLite), one JSON document per table | A whole table is one row, so two taps at once cannot leave half a change |
| News at once | WebSockets, one Durable Object per table | A round reaches the other phones without them asking |
| The ticket's photo | [Tesseract](https://github.com/tesseract-ocr/tesseract) in WebAssembly, its Spanish model | Read on the phone: no photo is sent and no service is paid |
| Notifications | Web Push signed with VAPID | A standard: no Firebase and no server of its own |
| Android app | Kotlin, a [Trusted Web Activity](#android) | The same page full screen: a deploy updates it too |
| Tests | Vitest, with the Worker on Node's SQLite | The rules and the money run without the network |

## How it works

- **A table is a link**, `/m/<token>`: 128 random bits as 22 characters. D1 keeps only
  the token's SHA-256, and an address that does not exist answers 404. Opening a table
  asks for a name and nothing else; the invitation is a QR code drawn on the phone, a
  WhatsApp link and a button that copies the address.
- **A table has a name**, if somebody gives it one: a tap on its title asks for it
  (`name`, up to `LIMITS.tab` characters), anyone at the table can change it and
  everybody sees it. Without one, or with it emptied, it is "La mesa de" whoever
  opened it.
- **"Tus mesas".** Every table has a way back to the start page, which lists the
  tables this browser has sat at: its name, the day, how many are there, and what
  this phone owes or is owed, or that a round is open. Today's tables and the ones
  with money or a round pending come first (`sorted`); the settled ones of other days
  wait folded under "En paz". The list is kept in the browser (`web/tables.js`),
  never on the server; the link is all it takes to come back. It remembers every
  table with something pending and the latest `MOST` settled ones (`web/tables.js`). When
  the start page opens, the first `FRESH` tables and the `FRESH` not asked for longest
  are asked for their news, one request
  each, and one that no longer exists leaves the list. ✕ takes one off this list only,
  after asking, and says if there is money or a round pending; its link brings it back.
  On a phone's home screen, where a link from a chat opens elsewhere, the start page
  takes a pasted one.
- **Sitting down** is typing a name, unique at the table whatever its case and accents,
  or tapping a name already on the list ("¿Eres …?"), which takes that seat: for a second
  browser, a new phone or somebody who was added by hand. A name keeps its emoji whole
  and loses anything that cannot be seen. The Worker remembers the browser with a random
  id in an HttpOnly cookie (`COOKIE_AGE` in `src/app.ts`), set by the first read of a
  table, and the table keeps only its SHA-256 next to the person. Those hashes never
  reach a page. A browser that asks for its seat again, because the answer was lost,
  keeps the one it has.
- **A round** starts when anyone presses the bottle cap, after `TAKE_BACK` seconds in
  which «Ha sido sin querer» stops it and the server knows nothing. Every phone with the page open
  turns red with "¡Otra ronda!" and shows the drinks (`web/drinks.js`), "Otra cosa" for
  anything else, and a way to sit the round out. A wine, a soft drink, a water or a
  coffee asks which one, from the usual answers or typed, a cubata asks for the spirit
  and what goes with it, and each keeps that name on the list; a beer is just a beer.
  "Lo mismo" repeats that person's latest real drink. Two people calling at once open
  one round, because a call names the last round the phone knew.
- **Anyone orders for anyone.** Whoever has no phone at hand is ordered for from the
  list of those still missing, and "Alguien sin móvil" adds a person who stays for the
  following rounds. "Se ha ido", in the sheet that orders for somebody else, takes
  off the next rounds a person who left without saying so.
- **One phone carries the round.** Whoever called it sees who has ordered and who is
  missing and has "Voy a la barra" as the main button. Everybody else is done once
  they have ordered: the same lists are folded, and "Voy yo a la barra" is a link for
  when somebody else goes. A round called by mistake is taken back, by its caller on
  the spot or by anyone from the sheet that corrects a round, and counts for nothing.
- **The list for the bar.** Going to the bar closes the round and shows a paper ticket:
  the drinks grouped in the order of the menu, then the others as they were written,
  with who asked for each. The round keeps who closed it (`closer`), the first if two
  did, and that phone gets the questions about money. The screen stays lit while the
  round is on its way, where the phone allows it. An order that arrives then is kept
  and marked "¡De última hora!"; whoever has not ordered sees "¡Esperad, que yo
  también quiero!" first.
- **Who paid.** "¿Quién paga?", on the phone that closed the round, asks first what
  the bar charged and then who paid: "Pago yo", or "Paga otra persona" and a name. A
  round with no amount counts with the table's approximate prices. Both can be
  corrected afterwards, any order can be changed, and the other phones can note the
  payer too ("Apuntar quién paga").
- **The ticket's photo.** "Foto del ticket", where a round or a bill is noted, fills in
  the bar's prices by itself. The photo is read on the phone and goes nowhere: Tesseract
  compiled to WebAssembly (`web/vendor/`), served by the site itself and downloaded the
  first time somebody uses it ([sizes](OPERATIONS.md#the-ticket-reader)). `web/photo.js`
  finds the paper and, when it is in no doubt, goes straight to reading; it lays it flat between its four corners, evens out the light and tries
  several ways of reading it; `web/reader.js` is the worker with the program;
  `web/ticket.js` turns the text into lines, and uses quantity by price and the total to
  put right what was read badly; `web/match.js` says which line is which order. What is
  certain is taken, what is likely is suggested ("Creo que…", "Está bien", "No es eso"), and the rest
  is left for somebody to say; nothing on the ticket or ordered is dropped. The result is
  the sheet below, to be looked at before it counts. The table remembers what a name on
  the ticket was by the line it leaves noted.
- **The bar's prices.** "Poner los precios a mano", where a round or a bill is noted,
  lists what was ordered, one line per drink, and asks what one costs: it adds up by
  itself and each one pays exactly what they had, however the table shares (`lines`,
  `lineShares` in `web/money.js`). Everything can be put by hand: a line can be added for
  something nobody ordered, changed (what, how many, one price each or one for all, who
  had it and how much each) or taken away. A line left without a price is marked "a ojo":
  it takes its part of what the others leave of the total or, with no total, its
  approximate price. A total the prices do not add up to is shared in proportion only
  after somebody says so. The next round starts with the prices of before, marked as
  such and cleared in one tap in another bar; they never change an earlier round. An
  order that changes afterwards moves to its new line and the round is marked
  (`moved`) until somebody looks at its prices; prices sent for orders that have changed
  meanwhile (`seen`) are refused, and the page matches them again and says so
  (`followOrders` in `web/app.js`).
- **One bill at the end.** When the bar charges everything together, "Nos lo cobran
  todo al final" (`serve`) puts the round on the table with nobody paying it, and the
  table remembers it (`atEnd`): the following rounds ask only "Ya está pedida".
  "Ya tenemos la cuenta", in La dolorosa, takes one amount and who paid it (`bill`)
  for every round that is still owed, or only for the ones chosen when they were in two
  bars (`rounds`), and the rounds called after it wait for the next
  bill, up to `LIMITS.bills`. A bill already noted can be opened from "Ya pagado" and
  corrected. A bill is shared by how many of its rounds each one
  drank in, or by the approximate price of all they drank when the table shares by
  drink. A round in a bill cannot be paid on its own until the bill is undone
  (`unbill`, "Deshacer"). Paying the round just served ("Esta la pagamos ahora") goes
  back to paying as they go; putting an old round right does not.
- **The bill ("La dolorosa").** A round is shared in equal parts by whoever drinks in
  it; whoever passes pays nothing of it. The table can choose "Cada uno lo suyo"
  instead, and then each one pays in proportion to the approximate price of their
  drink: a price is only a weight, and the round's total is still what was typed. The
  choice is the table's, made by anyone, and holds for every round, those already
  paid included. It is chosen in La dolorosa and nowhere else, which says so when
  one drink of a round costs twice another. That way is an estimate and says so; the exact
  one is the bar's prices, above. The sheet where the payer is named only
  says how that round is shared and what comes to each one. Either way the approximate prices stand in for a bill nobody typed. Amounts
  are whole cents, and the cents left over go to the largest remainders, so the parts
  always add up. The table can change the approximate prices ("Precios a ojo"); an
  edit sends only the prices that were changed, so two people editing do not undo
  each other. Nothing about money is stored: `web/money.js` works the balances
  out again, in the page, from the rounds and the payments.
- **The pot.** "¿Ponéis bote?" (`put`), before the first round or in La dolorosa, takes
  what each one puts in and from whom; whoever notes it keeps the money. While it is
  open it is offered first in "¿Quién paga?", it is nobody's debt, and the header shows
  what is left. "Repartirlo" (`share`) closes it for good and turns it into ordinary
  debts: to its keeper it is money received, and its rounds are money they paid, so what
  is left over or was missing comes out of the same sums (`accounts`, `potOf`).
- **Lo mismo para todos** (`same`) orders the usual for everybody who has not answered.
- **"Cómo funciona"** (`web/help.js`) explains a round, the ways of sharing and the usual
  questions. The figures of its example come from `web/money.js`, like any table's.
- **Getting even.** The bill proposes the payments that leave everybody at zero, at
  most one fewer than people; "Hecho" records one and says so with a way to undo it, only while that debt is still
  owed, so two people noting the same payment note it once, and it can be undone.
  La dolorosa starts with what is left to note down and with this phone's own debts,
  whom it owes and who owes it; the others' payments, each one's balance, what was
  already paid and the rounds are folded under "Ver el detalle". The header shows
  this phone's balance. The payments can be sent to the group by WhatsApp.
- **One row per table.** D1 holds each table as one JSON document with a version
  (`migrations/0001_tabs.sql`). A write reads the row, applies a pure rule from
  `src/tab.ts` and updates it only if the version is still the one it read; otherwise
  it applies the rule again on what the other write left, after a short random wait
  so phones that clashed do not clash again, up to `ATTEMPTS` times. Each
  action carries a random id and the table remembers the latest ones, so an action
  sent twice counts once.
- **A tap counts once the server has answered.** The button waits with the request; one
  that did not arrive is kept exactly as it was, offered again ("Reintentar"), and sent
  again by itself as soon as the server answers. Only the latest one is kept, and only
  while the page stays open.
- **News at once.** A page on screen keeps one WebSocket open to its table
  (`/api/m/<token>/live`, `wire` in `web/sync.js`). Behind it is one Durable Object
  per table (`src/live.ts`), which holds the open pages' sockets and nothing else:
  when a write is stored, the Worker hands it the new state and it passes it on. It
  keeps no data, hibernates between changes, and takes `SOCKETS` pages at most. What
  goes to everybody says nothing of any browser; who the page is at the table and
  whether it is rung come only in the answers to its own requests, and `merge` keeps
  the two apart so that an answer arriving late never takes back newer news. The
  socket is only for listening: a tap is still a request, and D1 is still the truth.
- **And by asking, when the socket is not there.** The page says "ping" every `PING`
  and takes a socket that does not answer within `PONG` for dead, tries again each
  time later, and meanwhile asks for the state with the version it has, getting an
  empty 204 while nothing has changed. How often is `pace` in `web/sync.js`: quickly
  while a round is open, more slowly the longer nothing changes, and not at all after
  some hours. With a socket, the answer to each ping is the table's version, set by the
  object and sent by Cloudflare without waking it: a page that is behind asks once.
  It still asks every `CHECK`, for a change that never got to the object.
  A hidden page neither listens nor asks; coming back does both at once. If the
  Durable Object fails, the tap still counts and the pages find out by asking.
  `LIVE_SWITCH = "off"` in `wrangler.toml` turns the sockets off for everybody
  ([OPERATIONS.md](OPERATIONS.md#the-way-back)).
- **Limits.** `LIMITS` in `src/tab.ts` bounds names, the table's name, free-text drinks, people, rounds,
  payments, bills, amounts and the lines of the bar's prices; a body over `BODY_LIMIT` is refused. A write must come from the
  site's own page (`Origin` and `Sec-Fetch-Site`). The page loads nothing from another
  origin, is not indexed, sends no referrer, and puts everything a guest typed on
  screen as text, never as HTML.
- **Tables do not last.** Every change works out again when the table goes
  (`expires_at`): `KEPT_DAYS.even` days later if everybody is even,
  `KEPT_DAYS.pending` if somebody still owes or a round has no payer (`unsettled` in
  `src/tab.ts`). Past that time its address answers 404, and a daily task deletes it.
  At most `TABS_PER_DAY` tables are opened in any 24 hours, for everybody together;
  after that the page says there is no room for more today.
- **The owner's figures.** The same daily task (`src/daily.ts`, a cron in
  `wrangler.toml`) sends the owner one Telegram message with the day's counts:
  tables, phones, rounds. No name, drink or amount leaves the site. A day nobody used
  the page says nothing, except on Mondays. The owner is also told when the day's new
  tables reach `MANY_TABS`, `NEARLY_FULL` and `TABS_PER_DAY`, and can ask the bot at any time: `/ahora`,
  `/hoy`, `/semana` and `/gasto`, what is spent of the free plan (`src/bot.ts`, `src/spend.ts`). It answers that one chat. Without the bot's two secrets nothing
  is sent.
- **The free plan** is the budget: what a night costs, and what happens at the limit,
  is in [OPERATIONS.md](OPERATIONS.md#the-free-plan-budget).
- **Notifications.** "Avísame de las rondas" asks the phone for permission and gives
  the table that browser's push address. When a round is called, the Worker sends an
  empty Web Push, signed with VAPID (`src/push.ts`), to whoever is still there, has
  not answered and did not call it. The message carries nothing: the service worker
  (`web/sw.js`) asks the table who is calling and shows "¡Otra ronda!", and a tap on
  it opens the table. So no name and no table reaches Google, Apple or Mozilla. Only
  those push services are taken as an address, an address that no longer exists is
  forgotten, and a page is told whether it is rung, never anybody's address. It works
  in Android and desktop browsers; an iPhone rings only for the page added to the
  home screen, and the page explains how. Turning them off gives the push address up
  altogether, so no table rings that phone.
- **On an iPhone** the round arrives without vibration, which Safari does not have.
  Whoever has no notifications learns of a round only with the page open, so the list
  of those missing offers "Avisar por WhatsApp". The page added to the home screen
  does not share storage with Safari: there, tapping your own name takes the seat
  back.

Behaviour and its tests: [`openspec/specs/penultima/`](../../openspec/specs/penultima/).
Colours, type and drawings: [`DESIGN.md`](DESIGN.md).

## Layout

```text
penultima/
├── web/                  # The page: served as static files, never through the Worker
├── web/app.js            # Every screen and sheet
├── web/sync.js           # The API calls, the socket (`wire`, `merge`) and `pace`, how often
│                         #   the page asks for news without one
├── web/money.js          # Shares, balances, payments, the list for the bar
├── web/drinks.js         # The drinks and their weights; the Worker imports it too
├── web/icons.js          # The drawings: a glass per drink, the bottle cap
├── web/help.js           # What "Cómo funciona" says, and the table of its example
├── web/bell.js           # Asking to be notified: permission, the push address, `PUBLIC_KEY`
├── web/sw.js             # The service worker: shows the round that was called, nothing else
├── web/tables.js         # The tables this browser has sat at, and their order on the start page
├── web/qr.js             # The invitation as a QR code, loaded when its sheet opens
├── web/vendor/           # The QR code generator
├── web/fonts/            # Lilita One (latin subset) and its OFL licence
├── web/icon-*.png        # Home-screen icon and favicon (192, 512 px), apple-touch-icon.png,
│                         #   and badge-96.png, the mug a notification shows
├── web/_headers          # The page's CSP and security headers
├── src/app.ts            # Routes, the browser cookie, optimistic writes, the two caps
├── src/live.ts           # The Durable Object of a table: its open pages' sockets, no data
├── src/daily.ts          # The daily task: old tables deleted, the owner's figures by Telegram
├── src/bot.ts            # What the owner can ask the bot
├── src/spend.ts          # What is spent of Cloudflare's free plan, and the warning
├── src/push.ts           # Who to ring for a round, and the signed Web Push
├── src/tab.ts            # The rules of a table: one pure function per action, `LIMITS`
├── src/worker.ts         # Only exports the Worker, its daily task and the Durable Object
├── migrations/           # D1 schema: the one table, and when each row expires
├── scripts/icon.py       # Draws the icons from web/icons.js
├── scripts/evening.py    # Plays an evening with three phones in a browser, here or on the live site
├── scripts/hard_photos.py  # Draws photos of tickets that are hard to read, and reads them
├── scripts/mishaps.py    # What goes wrong while a ticket is read or a round is paid
├── tests/                # Vitest; the Worker runs against Node's SQLite
├── wrangler.toml         # Worker, assets, D1, the Durable Object, the crons and `LIVE_SWITCH`
├── docs/screens.png      # The screens at the top of this page
└── deploy/               # Pinned wrangler, kept apart from the test install
```

## Commands

```bash
npm ci                                   # once
npm test && npm run typecheck            # what CI runs
FUZZ=60000 npx vitest run tests/fuzz.test.ts   # 120,000 spoiled tickets, and each one read wrong in silence
npm run dev                              # local site with a local D1 at http://localhost:8787
npm run deploy                           # migrations + upload
python3 scripts/evening.py               # an evening with three phones, on `npm run dev` or --site
python3 scripts/mishaps.py               # lost signal, broken readers, two paying at once; --browser webkit
python3 scripts/hard_photos.py --seed 2  # 96 hard photos of tickets through the real reader, a minute or two
npm run icon                             # redraw the icons and the notification badge
```

Deploying, the budget, the switch for the live connection, the Telegram bot and
looking at the stored tables are in [OPERATIONS.md](OPERATIONS.md).

## Icon

The icon is the bottle cap with the caña on it, on the red of the shout. It has no
master image: `npm run icon` (`scripts/icon.py`) builds it from `capPath` and the caña
in `web/icons.js`, the same drawings the page uses, and writes `web/icon-512.png`,
`web/icon-192.png` (the manifest's, and the favicon) and `web/apple-touch-icon.png`
(180, iOS). It also draws `web/badge-96.png`, the white mug a notification shows in
Android's status bar. It needs Playwright, installed once outside the lock like the repo's other
browser scripts (`pip3 install playwright && python3 -m playwright install chromium`).
The repo's `scripts/generate_web_icons.py` is not used here: it cuts icons from
painted masters, and this one is drawn. A phone keeps the icon it saved, so a new one
shows only after the shortcut is added again.

## Android

The Android app is in the `lillo-android-apps` repo,
[`apps/penultima`](https://github.com/jorgelillo7/lillo-android-apps/tree/master/apps/penultima)
(`com.jorgelillo.penultima`): a Trusted Web Activity, which is this page drawn full screen by
the phone's browser, with an icon, the table links and the notifications as the app's own.
It holds no copy of the page, so a change here reaches it with the next deploy and needs no
release there. The page stays the only interface: iPhones and guests without the app keep
using the link.

The browser treats the app as this page's only if the page says so, in
[`web/.well-known/assetlinks.json`](web/.well-known/assetlinks.json): the app's package and
the SHA-256 fingerprint of each certificate its builds are signed with. With no fingerprint
there, or a wrong one, the app still opens the page, but with the browser's address bar, the
notifications are the browser's and a table's link opens in the browser.

**Adding a fingerprint.** An app installed from Google Play is signed by Google, not with
the upload key, so the one that matters is Play's: Play Console → the app → *Test and
release* → *App integrity* → *Play app signing* → *Settings* → "App signing key certificate"
→ "SHA-256 certificate fingerprint". Paste it, as printed (upper-case pairs with colons),
into `sha256_cert_fingerprints`:

```json
"sha256_cert_fingerprints": ["AB:CD:…:EF"]
```

Then `npm test` (it refuses a fingerprint that is not whole), deploy, and check:

```bash
curl -s https://penultima.jorgelillo.workers.dev/.well-known/assetlinks.json
```

A second fingerprint goes in the same list, for instance the upload key's (printed by
`scripts/new-upload-key.sh penultima` over there) to try on a phone a build that did not come
from Play. A fingerprint is public: it is not a secret. The Android side of the check is in
that app's `OPERATIONS.md`.

"Información", on the start page, links to the privacy policy the store asks for,
`https://jorgelillo7.github.io/privacy/penultima/`, which lives in the `jorgelillo7.github.io`
repo. It says what a table stores; change it when that changes.

What changed, release by release: [`release-notes.md`](release-notes.md).
