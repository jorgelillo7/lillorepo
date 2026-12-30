# Project Release Notes

The incredible, and sometimes chaotic, evolution of our little big project.

### **v13.8 - Every Morning Says Something (December 2026)**

* **💸 The bids always report**: the digest says when nothing was bid, when Biwenger refused a bid and when the step failed, instead of staying silent. It also says when the trader does bid for a player auto-bid could not afford.
* **🧍 Starters are not sold in a hurry**: the trader holds the starters of the last eleven computed with every source, so a morning with half the data no longer puts one up for sale.
* **📋 The eleven comes after the sales**: the lineup is set once the trader has finished, and no longer leaves a gap where a sold player was.
* **🤝 Two players or a loan, your call**: those offers are marked DUDOSO, with the reason, and nothing accepts them alone. `/saldos` and `/movimientos` count loans.
* **🔁 A lost bid is checked first**: when Biwenger does not answer, the waiting bids are read before trying again, so a player is not bid for twice.
* **⏱️ The Clausulazo Burst to the second**: in its last five minutes, `/mercado` shows the second of each one.
* **📰 `/prensa` never comes up short**: new messages are added to the stored ones, which are no longer rewritten each time.

### **v13.7 - Telegram, Tidied Up (December 2026)**

* **🔕 Quieter mornings**: the bot only speaks when there is news.
* **🎨 Menus you can read**: a coloured three-row keyboard with the occasional actions behind ⚙️ Más; every help reads as a grouped menu; `/menu` brings the buttons back in every chat.
* **📋 Tables in the chat**: the lineup, parked offers, market moves and `/estado` arrive as compact tables.
* **🔒 Safer money buttons**: a clausulazo is paid once, from a fresh button, never on a pacted owner; the owner's chat obeys only the owner.
* **👥 Friends' chats**: buttons under the help, `/menu` to pin them, and a group keeps its access when Telegram turns it into a supergroup.
* **🏟️ A friendlier draft**: on your turn, your situation privately (money, what you still need, the most this pick may cost); ambiguous names answered privately; buttons that only work for their own pick; errors that say why; a guessed pick and an undo are confirmed first.

### **v13.6 - Kept Through a Slump (December 2026)**

* **🟥 A card ban is not a write-off**: auto-bid values a player out for a yellow or a red card by his season's points per game, and can buy him for his return instead of skipping him.
* **📉 A good season outlasts a bad week**: the trader no longer sells a falling player who averages 5.5 points a game over at least five games.
* **🗓️ The eleven is valued for the round it scores**: in a matchday split by postponed games, the lineup is no longer valued by the part already frozen.

### **v13.5 - Covered Before Kick-off (December 2026)**

* **🧯 The red-balance warning brings its own fix**: two days, one day and three hours before a round starts, if the waiting bids would leave the cash negative, the warning lists the fewest offers already in the inbox that cover the gap, never from the saved eleven, never a keeper, never below the minimum squad, each as a card you accept with one tap. It only proposes: selling stays your tap.
* **🎯 A bid placed by hand keeps to the same limits**: `snipe_bid.py` refuses an amount over the puja máxima (your own waiting bid on the player counts back in), says when winning would leave you in the red, and lands in the same bid log as auto-bid's, so the morning settles it. It can bid at once, too, when the app already shows several bids and a late one would only lose the tie.

### **v13.4 - Every Player Counted (December 2026)**

* **🧮 JP read whole**: it now answers 100 players a request, and the morning read only the first page, so on 4 December nine of the eleven went out at zero. Every page is read now.
* **📅 Split rounds say what is postponed**: the header reads "N aplazados al dd/mm" instead of "en juego".
* **📒 The ledger knows the whole league**: every manager's points and eleven, for every closed round, and a table of what each round holds.

### **v13.3 - A Morning You Can Read (December 2026)**

* **☀️ A shorter morning**: each message leads with what to do. A step with nothing to do is one line ("Pujas: ninguna", "hoy ni vendo ni pujo"), and the clauses message only says which stars to raise, or that you cannot afford to.
* **🔎 Tables you can read**: squads, the market, `/top` and `/saldos` keep their full type size. One long Oráculo line used to shrink a whole squad to a third of its size. `/top` grows instead of squeezing its rows.
* **🎨 The images match the web**: the pitch-green theme of the redesign, with the projection in blue so it never blurs with the red "no juega" for colour-blind readers.
* **🗓️ The calendar column is gone**: Biwenger stopped publishing how hard each fixture is, so the column that read "—" everywhere, its line in `/ofertas` and its tie-break in `/recomendar` are removed.

### **v13.2 - The Web, Up to Date (December 2026)**

* **📖 The rulebook looks like the rest of the web**: chapters that open and close, and a search that finds everything.
* **🗂️ Real tabs in Prensa and Competiciones**, which also work with the keyboard.
* **🌙 Dark mode done properly** for the calendar's colours and the «Más» and season menus.
* **⚡ Competiciones opens at once** with the last read, and refreshes behind it.
* **⏳ A loading ring** on a tab that takes a while, so a tap never looks ignored.

### **v13.1 - Hands Off (December 2026)**

* **©️ A captain every round**: the lineup counts the captain's double when it picks the eleven, prefers the one most likely to start, passes over a captain who scores less per game than the squad's median, and never goes out without one when the squad has somebody who can wear the armband.
* **🧤 The second keeper can go**: once the starting keeper's clause lock is over, the trader sells the one left out (`TRADER_KEEPER_SALE`, starts in simulation: the report says "Vendería el portero").
* **📥 Offers accepted without the tap**: an offer already scored ACEPTAR for a bench outfielder, with the squad keeping its floor, an eleven and a reserve per line (`OFFERS_AUTO_ACCEPT`, starts in simulation).
* **🎯 Clauses only when they are worth it**: `/recomendar`, `/emergencia` and a new proposal ninety minutes before each clause freeze only suggest a clause close to the player's value that puts a starter in your eleven; `/emergencia` names the best free agents first. Nothing is paid without your tap.
* **🔎 Real points as a check**: the morning flags squad players whose projection is far from what they have scored.
* **🌙 Evening bid review** at 23:30: bids on players ruled out since the morning, and cash still free (report only).
* **🗄️ The morning keeps what it reads**: every manager's lineup per round, the board archived daily, each bid's result, every manager's cash, and the digest's own decisions.
* **🔮 Oráculo for every player**: the second opinion used to reach only the ~40 players on its lists; the projection now blends its number for every player (`ORACULO_POINTS`, on; `lists` goes back). It blends only when Oráculo has points for most of the league that morning, for every table at once; otherwise they all read "solo JP". Clubs with an advanced or postponed fixture no longer lose their players' chance of starting, and the ledger keeps Oráculo's numbers for every player, with the hour they were read, so the blend can be graded.
* **📅 Matchdays brought forward**: when a few clubs play a later matchday midweek, Biwenger freezes that matchday's eleven at the first of those games and it also scores the games played months later. The lineup now reads the round's games from Biwenger, values the players who play that night on that game (Oráculo's number for it, since Jornada Perfecta is already on the weekend), values the rest on their season rather than on a borrowed fixture, never fields a club with no game in the round, and the message says how many of the eleven play later. The weekend's round keeps its own lineup.
* **🛡️ "Cláusulas" instead of "Se acaba la protección"**: the morning now lists your starters whose clause can be paid soon, with the clause against their value and who has the cash for it, and says which to raise and by how much: only the three best, only when a rival outside the pact reaches them, before the freeze. While clauses are frozen it lists what to lower to get 75 % back. You do it in the app; nothing is raised for you.
* **💾 Prices kept for 400 days**, not 60: the season's first prices were due to be deleted from Christmas on. The days already stored are re-stamped on the next morning.
* **📏 The Barcelona and Madrid measurement, redone**: it read points from a route whose numbers are not scores. On real results (rounds 10 to 14) defenders still sink against both: 4.8 and 2.1 points under their own mean.
* **🚨 An alarm** when the morning digest has not finished by 07:30 or the kick-off tick fails: a Telegram line, and an email once the Terraform is applied.

### **v13.0 - The League's Own App (2 December 2026)**

* **🏟️ A new look for the web**: the league's green and its trophy gold, the icon in the bar, a clear title on every page with the season beside it, and one set of drawn icons instead of emoji.
* **📱 A tab bar on the phone**: Tablón, Prensa, Mercado and Competiciones are one tap away at the bottom of the screen, the rest under "Más"; the season is always visible at the top. It works with JavaScript off.
* **📰 Salseo is now Prensa**: covers, chronicles and Mr. Lucen's facts live at `/prensa`; old links to `/salseo` still arrive.
* **📊 Tables that read like tables**: the H2H standings are one table on a phone, every column a swipe away and the points always in view, clausulazos are a ledger with aligned prices instead of a wall of cards, and the Tabla de Justicia shows clausulazos made and received side by side.
* **🗓️ A calendar that fits a phone**: an agenda of the days with something on, instead of a grid of clipped labels.
* **🧭 Honest dead ends**: a mistyped address gets a proper "this page does not exist", and an empty season says what will appear there.

### **v12.3 - Keepers Are Your Call (26 November 2026)**

* **🧤 The trader never sells a goalkeeper**: when a rule would sell one — the second keeper out of the eleven, a falling price, a low projection or a long absence — the morning report says "Te aconsejo vender (portero: lo vendes tú)" with his price and the reason, and no offer for him is accepted. He still counts in the squad; you sell him from the offers buttons or the app when you agree.

### **v12.2 - Dark When You Want It (26 November 2026)**

* **🌙 Dark mode**: the site follows the phone's or computer's setting, and a sun/moon button in the header picks the other one when you prefer.
* **⚡ Faster first paint**: styles are built once when the site is published instead of in every browser, so pages no longer download a compiler from a CDN.
* **🔤 No fonts from Google**: Roboto and Oswald come from the site itself, so opening a page tells no one else.
* **🔐 Stricter page security**: no inline style is accepted any more, and a browser warning on every page is gone.

### **v12.1 - Safer and Easier to Read (17 November 2026)**

* **🛡️ Nobody's title can break the page**: a crónica's title, an author or a team name containing HTML is shown as text in the search results and the Tabla de Justicia, never run as markup.
* **👓 Easier to read**: the light grey text is darker, and the green tabs and buttons with white text are a shade deeper.
* **⌨️ By keyboard**: a visible focus ring everywhere, the menu and the season picker say whether they are open, and every row of the Tabla de Justicia opens with Tab and Enter.
* **🪟 Windows that behave**: the calendar's event card, the enlarged cups and the rulebook's tables open as real dialogs — Esc, the back gesture or a tap outside closes them, and the images open from the keyboard too.
* **🎬 The video waits for you**: El Veredicto loads from YouTube only when someone presses play, without YouTube's cookies.
* **🔎 Private**: search engines are asked not to list the site; it is still reached by link as always.
* **📦 Lighter pages**: pages travel gzipped (the salseo was 221 KiB of HTML), and the icons and rulebook images are kept by the browser until they change.
* **🔐 Tighter session**: the admin's session cookie is bound to this exact site. Logging in once more after this deploy is expected.
* **🗂️ For screen readers**: every page names itself in a heading, every table header says it heads a column, and every search box and filter has a name.

### **v12.0 - Where the Money Went (9 November 2026)**

Sixth of seven, and the question was why. The answer was measured, not guessed: picking the eleven is league-average, the bonuses are worth two points a round, and the gap is a squad bought dear and sold cheap. This release stops the bleeding and lets the platform run without anyone opening the app.

* **📊 The diagnosis (the headline)**: `squad_gap.py` splits every manager's round into SofaScore base and the league's bonuses — the base explains 19 of the 22 points a round to the leader. The board then answered where the wealth went: with prizes taken out, the market made −38.5 M for us against +45 M and +37 M for the top two, almost all of it six August–September signings bought dear and sold weeks later. `docs/technical/backend/measurements.md` maps every open measurement on one page.
* **💸 Auto-bid stops buying on the way down**: a player whose price fell two days running is bid his price plus 1 % (never the bare value, which is every rival's bid), whatever his tier. It counts a closed round's unpaid prize as cash — 75 k × the mirror position's points, to the euro on round 11 — and runs a second time after the trader sells, so money raised at 07:15 is spent that morning. A player any bid of ours is already waiting on is skipped.
* **🤖 The trader sells sooner, and sells long absences**: a signing may be sold after a week instead of two (the keeper cover keeps the 14-day clause lock). A bench player out for two rounds or more — counted on each round's first kick-off, so an international break costs nothing — is sold; a shorter absence is held, and a star (6.4 M and up) never is. Jornada Perfecta's expected-return dates are read for the first time.
* **⏰ The lineup at the deadline**: Biwenger freezes the whole eleven at the round's first kick-off, not at each player's. A new Scheduler job asks every quarter hour and sets the lineup half an hour before; the 07:15 one stays as the floor. The daily digest itself moved from 09:00 to 07:15, right after the market turns over.
* **🔮 Oráculo, read in the right scale**: its predictions page serves Diario AS points, not SofaScore, and no public route gives SofaScore for every player. The blend now takes Oráculo only for the ~40 listed players it can price in SofaScore, Jornada Perfecta alone for the rest. Jornada Perfecta players are matched by Biwenger id (551 of 551) instead of by name.
* **📒 The ledger records what the next decisions need**: Jornada Perfecta for every player, each team's win and clean-sheet chances, both Oráculo scales, and every squad's eleven — so the captain question, the opponent effect (defenders lose 2–3 points against Barcelona and Madrid) and the blend can be graded on later rounds. Postponed rounds count as one matchday, and a round that can never be closed stops being retried.
* **📚 Two more API maps**: `docs/external/analitica-fantasy-api.yaml` and `jornada-perfecta-api.yaml`, beside Biwenger's.
* **🐛 Smaller fixes**: the trader names a riser it skipped because a bid is already waiting; Python 3.14.10 across Bazel and the base image.

### **v11.0 - The League Gets a Window (29 October 2026)**

Eleven clausulazos in five days. The owner's squad lost four starters on the way and still came out stronger, and from today a league mate reads the league's money from the same bot without seeing the owner's hand.

* **🪟 Public league info (the headline)**: chats on an allowlist (a mate's private chat, or a group the owner opens with him to follow what he asks) get `/saldos`, `/movimientos` (the board's trades, clausulazos and clause raises of the last 24 h), `/analizar` (rivals only: the owner's team is never offered and the api refuses it by id), `/top` and `/mercado`. Nothing that reads or acts on the owner's team. `/publico` manages the list: it names members from their draft `/soy`, and offers every chat that wrote without access with an "Autorizar" button, because the bot still never answers a stranger. Each command block shows only in its own chats: public, draft, and the owner's.
* **🛡️ A cache that holds when they hammer it**: every fresh read is paid from the owner's Biwenger account, so public reads share one Firestore document per answer, across Cloud Run instances. Taps that arrive during a read wait for it, and a failure is remembered for a minute so nobody taps through a 429. The owner's `/saldos` always reads fresh and refreshes it.
* **🏆 `/top`**: every squad's five best in one image, one block per manager under a header row, with club and clause. Players still under protection are greyed out, so the eye skips them, and red still means "does not play".
* **💰 `/saldos` sees the money in clauses**: a new column shows what each manager has sunk into raising clauses. Its 75 % refund now counts as cash when the bot works out who can pay your clauses, and Biwenger's "venta inmediata" is understood instead of flagged. The notes wrap, so the image no longer slides off centre.
* **⚖️ `/comparar` ranks the eleven, not the bench**: it used to sum every player, so an 18-man squad outranked a 14-man one with the better eleven. It now ranks the best eleven each squad can field, with the whole-squad sum beside it.
* **🤖 The trader and auto-bid, tightened by a live week**: no negative wallet two days before a round, because a bid placed then settles on the eve and nothing sells to repair it. The squad floor is 14, since the league's 15 binds only the draft. It never sells a player who cannot play, never buys back one it just sold, and parks offers in one line. Auto-bid bids on a T3/T4 only if he would start.
* **⚡ Half the morning's requests**: the digest read the calendar seventeen times and auto-bid logged in on its own. Now each round, the squad and the market are read once per digest, and auto-bid shares the digest's session: about 40 Biwenger requests a morning down to about 22.
* **🏁 The draft skill, rebuilt around how drafts are won**: it decides on tiers, starts and rivals' habits, reads last season's real points by name, and rehearses against the league with a mock draft. What rivals say during the season goes in `rivales.md`. Every season folder now reads at a glance: `plan.md`, `mi-draft.md` (what was actually taken), `historial.md`, with `analisis/` and `datos/` below. It stays out of the public repo, with a private, versioned copy in Cloud Storage (`sync.sh push|pull`).
* **🐛 Smaller fixes**: the client follows Biwenger's app-version bumps by itself (632 broke `/saldos`); a clausulazo the admin undid stops counting; the ⭐ next to a player names which Oráculo list it comes from.

### **v10.0 - The Market Trades Itself (22 October 2026)**

Three weeks ago the squad only moved when someone opened the app. Since today it buys and sells on its own every morning — and the three steps that touch the market finally agree with each other before they do.

* **🤖 The market trader, from a diagnosis to live (the headline)**: it started on 12/10 with the owner last on points and on squad value, and Biwenger prices moving in runs. The digest now stores every player's price daily (`price_snapshots`, 60 days) and, as of today, acts: it lists the squad at market value, accepts the best offer for the bench's fallers, sells a bench player projected under 300 or a spare keeper, and bids on market players rising three days. It never sells a starter of the best eleven, never goes below 15 players, never touches a signing under 14 days old, and never ends below zero on a round's eve — 1M below at most on any other day. Ten days of simulated plans shaped those limits: the first would have sold six of 17 and left a bare eleven. `TRADER_MODE=dry_run` stops it until the next deploy.
* **🤝 One squad, three hands**: auto-bid, the trader and the offers inbox used to decide alone. On 22/10 they would have sold the squad down to 13 and bid 7.26M on a second keeper. Now the trader runs before the offers, which count its sales as gone and hold back whatever would take the squad under 15 — still sent, saying why. Auto-bid bids on a keeper only if he would start (a second one makes both clausable), and the trader sells the one he replaces. A starter with cover no longer reads "fondo de armario".
* **💸 Auto-bid pays for value, measured three times**: shares went from +40/+20/+10/+5 % (27/09, to win) to +15/+8/+5/+3 % (12/10, for value) to **+15/+8/+6/+5 %** today. 196 priced auctions show rival bids bunching between +0 and +5 %, where T4 kept losing by 2,000 €. No more than three starters from one club, auto-bid and trader alike — the bench does not count.
* **📉 Two questions answered with data, and dropped**: should auto-bid wait while a target falls? After two days down, 90–94 % fall again (−1.4 %/day) — but a notable player always draws a rival bid, so no. Do prices rise Friday to Tuesday? The opposite: Thursday and Friday are the up days.
* **🏁 The draft skill catches up with the season**: it ranks on the projection production uses (JP blended with Oráculo), drops the injured and suspended, shows the next three fixtures, and reads price rises from `price_snapshots` instead of two exports. Backtested on 26-27 with this season's points, the archetype the old metric liked best finished fifth of six — so archetypes now rank on the whole fifteen, "Ultra equilibrio" is gone, and "Portería fuerte" and "Revalorización" are new. The skill runs through `bazel run`: the Mac's own Python got a 403 from Oráculo and quietly fell back to JP alone.
* **📋 A draft fifteen means a full bench**: the bot now checks the rule as the reglamento states it — any XI Biwenger accepts plus a keeper, a defender, a midfielder and a forward on the bench. A one-keeper fifteen used to pass.
* **📱 The web is an app**: installable on Android and iPhone, with the original icons and an offline page. The Copa Santa Claus shows its matches inside its own tab, by jornada, and a group's standings stay a table on a phone.
* **🐛 Smaller fixes that changed decisions**: offers *received* were being counted as bids *placed*, so the trader read itself 6M poorer; a postponed round made every day its eve; the clause-protection warning listed twelve players and went unread (now: only starters a rival can actually pay for); six more players reach their JP data through hyphenated slugs. The whole package is now type-checked by mypy.

### **v9.4 - Faster Checks, Honest Numbers (1 October 2026)**

Nothing new to tap in Telegram. A bug that would have broken next summer's draft is fixed, and the machinery that checks every change got faster and stopped flattering itself.

* **🐛 The draft would have crashed on its first pick (the headline)**: splitting the draft code in August dropped two lines that create the market and session caches. The first market read of a fresh server would have raised `NameError` — next pre-season, mid-draft. The tests never noticed, because each one created the caches before starting. Found by a type checker run while measuring this very work, fixed with a test that reproduces it, and the draft's spec now names it.
* **⚡ One tool instead of three, twice as fast**: Ruff replaces black (formatting) and flake8 (linting) and adds what nobody ran — import order. The check every pull request waits for went from 58–106 s to 25–45 s, and the tool itself from ~2.3 s to ~0.07 s. The version still comes from the lock, so the Mac and CI never disagree.
* **📊 Every pull request shows its coverage**: the tests now run instrumented and print a summary — **78.5 %** of the lines in tested files, per area, plus the 22 files no test touches (all one-off scripts), listed so the number cannot overstate. The first figure said 90.5 %: four suites were silently missing from it, and fixing them showed the real one. A new check stops a test from hiding its code from coverage again.
* **🧹 Two small traps closed**: `lint.sh --fix` now formats even when it finds something it cannot fix on its own, and the linter guide warns that Ruff joins strings split on purpose — it did, once, and the secrets check caught it.

### **v9.3 - The Memory Biwenger Doesn't Keep (30 September 2026)**

Last Christmas the first weeks of clausulazos vanished, and this year the numbers still did not add up: 109 clausulazos survive for 25-26, the first from 28 September — everything before was already gone. Two things did it. Biwenger purges every money movement at the season change (the board keeps eight years of chat and not one euro), and our own scraper mirrored its feed every Sunday, so whatever Biwenger forgot, Firestore forgot the next week. Not any more.

* **⚔️ Clausulazos are never deleted (the headline)**: the scraper only adds the ones it has not seen and never rewrites or deletes one. A team renaming itself no longer duplicates its history (a clausulazo is its date and price, not the names on it), a manual fix is not undone by the feed, and last season's leftovers are ignored in the weeks between our rollover in May and Biwenger opening the season in July.
* **🗄️ The board, archived**: every movement of money this season — transfers, market sales, admin moves, clause raises, bonuses, round prizes — is stored raw in Firestore every Sunday, append-only. Seeded today with the whole season: 253 movements, from the season start on 14 July.
* **💰 `/saldos` survives a forgetful Biwenger**: it rebuilds from the live board **plus** the archive. Tested against the real board with its first 30 days removed, the season start included: without the archive `/saldos` failed; with it, the same figures to the euro. When Biwenger has forgotten something the image says so; if the archive cannot be read, it says that instead of pretending.
* **📬 A Sunday message worth reading**: one line per collection with the season, news in bold and the total stored. Those totals only ever go up now — a number that drops is the alarm.

```
🧹 Scraper OK · 26-27 · 4s

💬 Comunicados · sin nuevos
⚔️ Clausulazos · sin nuevos · 6 en total
🗄️ Tablón · sin nuevos · 253 en total
```

* **🕳️ A money type nobody has seen yet**: the archive also keeps any board entry that carries an amount, not just the seven known types — so a loan or an exchange, the day Biwenger adds one, is kept for `/saldos` to learn from later. None exists in the league's board since 2017; it is a net, not a fix.
* **📄 Comunicados page by page, at the same price**: "← Más recientes · Página 3 de 14 · Más antiguos →" replaces the numbered links. Firestore charged for every message a page skipped (page 14 cost 98 reads); every page now costs 8–9. The first attempt at the "newer" direction returned the season's oldest page instead — the Python client flips the order but not the cursor — and it was caught by walking all 14 pages of 25-26 against production, both ways.
* **🗃️ Firestore, checked against Google's own guide**: every collection documented (four were missing), large fields no longer indexed, delete protection on the database, and team names escaped in document ids — a team renamed with a `/` would have stopped the Sunday scraper. The one practice we skip on purpose is written down too: there are no backups.
* **🧾 And the paperwork**: Artifact Registry is back inside the free tier (0.24 of 0.5 GB for the whole account), which closes the last item of the security audit.

### **v9.2 - The Locks Nobody Sees (29 September 2026)**

No new command this time. For three days the work went into what nobody sees: a security audit of the whole repo, every dependency brought current, and the plumbing underneath both. Forty-five pull requests, each merged on green checks and verified in production — and not one broke anything. The 09:00 digest arrived every morning, the last two on the new base.

* **🔑 The admin door was open to anyone with the repo (the headline)**: the web's session key and `/admin` password were committed to `web/BUILD.bazel` in October 2025 and never changed. With the key, anyone could forge an admin session without knowing the password. Both are rotated and the old values are dead everywhere; the new password lives in `biwenger-secrets` (and the local `web/.env`).
* **🪪 Every service runs as itself**: all of them ran as the project's default account, which holds Editor on the whole project — a bug in any public service, even the Chuck Norris bot, meant the project. Seven accounts now hold only what each touches (the table is in the README), the schedulers included, and the default account holds nothing. The first digest under the new identity: 200 in 72 s.
* **🧱 A second wall in the browser**: both webs send HSTS, nosniff, no-framing and referrer headers, and a nonce-based Content-Security-Policy — a script without the page's nonce does not run, and whatever the browser blocks is logged. The 25 `onclick=` attributes had to go for that, rewired through one dispatcher. Checked in headless Chrome over 17 production pages: nothing blocked, every button works, and an injected script is stopped and reported.
* **🚧 Limits you could walk past**: the `/admin` login limiter keyed on a header the client writes, so a fresh fake IP per request skipped it. It keys on the address Cloud Run saw now — proven live, blocked on the eleventh attempt.
* **🙈 A token in the docs**: the Jornada Perfecta app token sat in the reverse-engineering guide, and most of it in three other places. It is JP's, embedded in every copy of its app, so it cannot be rotated from here; it is redacted, the guide stays for the day it has to be extracted again, and lint now refuses any credential written into a URL — GitHub's scanner never knew this one's format.
* **🔒 Smaller doors, all shut**: an unset webhook secret no longer opens the webhook; dev servers listen on loopback only; the buckets can be read but no longer listed; a teammate can upload cup images and nothing else; CI deploys only from `master`, with every action pinned to a commit; Dependabot alerts are on.
* **🐍 Python 3.14 and every dependency current**: 3.13 left bugfix support on 1 October. On the way: `cryptography` (a HIGH advisory), `soupsieve` (two ReDoS), the whole Google stack, every patch — and `google-auth-oauthlib` removed, since nothing imported it. 71 packages, zero known vulnerabilities, none behind PyPI; the Mac runs the same 3.14.7.
* **⚡ Cold starts cut in half**: the base image is amd64-only (what Cloud Run runs) and ships compiled bytecode. The first request after a cold start went from 6.0–7.4 s to 3.3–3.7 s, and the base shrank from 204 to 127 MB. The matplotlib font cache is built in too.
* **📜 Errors you can actually find**: log lines carry the `severity` Cloud Logging reads — before, every application error was filed as `DEFAULT`, invisible to an error filter. gunicorn's own lines and Flask's crash reports are JSON too.
* **🗝️ One secret per package, no key files**: the web reads the competitions workbooks as its own account through a shared Drive folder; the service-account key is gone, and the account sits at 3 of 6 free secret versions.
* **💶 Free, measured properly**: Artifact Registry's free tier is per billing account, not per project — two projects each "under 0.5 GB" were over it together. The cost script sums the account now.
* **📚 A paper trail**: runbooks checked against production, a service-account table in the README, a guide to deploy your own copy, the auto-bid calibration script, and an upgrade procedure written from this run — including the two times a check lied and how to catch it.

### **v9.1 - The Other Wallets (27 September 2026)**

The league hides every balance but your own. This release rebuilds all of them — to the euro — from the league board, and three things followed from being able to see the money: a warning before one of your players becomes clausable, bids calibrated against what rivals actually pay, and a morning digest that only speaks when there is something to act on. It started as a read of four outside Biwenger projects; the ideas that survived are below, and the ones that did not are written down with why.

* **💰 Everyone's cash and max bid (the headline)**: `/saldos` sends one image with every manager's balance and maximum bid, full euros, richest first. Biwenger publishes every movement of money on the league board, and the starting balance is the draft's 50M, so cash is the sum. It was checked against two real screens before shipping: your own `/account`, and Cebollitas' app — **22.816.000 €** both ways, and his *Puja máxima* matched once his three open bids came off. The max bid is cash + ¼ of the squad (`maximumBid = quarterTeam`), and it is an upper bound, because a rival's pending bids are blind to everyone else. Rebuilt on every call, nothing stored, and your own balance is re-checked against Biwenger each time, printed on the image.
* **🧾 Two traps the euro-exact check found**: a score correction **republishes the whole round** — Jornada 3 appears twice on the board, and counting both overstated a balance by exactly 5.325.000 €. And a negative `clauseIncrement` is not a mistake but the 75 % refund on lowering a clause or selling the player. Anything the rebuild does not recognise — the league allows loans and exchanges, and neither has happened yet — is named in red on the image instead of guessed at. The live run also found what no test could: the board answers `lang=es` with a 400.
* **🔓 A warning before a protection ends**: the obvious alert — "who is at risk" — was measured first and dropped. Every one of your fourteen players was reachable by three rivals from cash alone, so it would have repeated the same fourteen names every morning. Instead the digest speaks only when a clause lock ends within a day **and** someone can pay it, naming rivals in two tiers: from cash, or only by going negative (which costs them the round if they do not fix it before kick-off). Pacted managers are marked, not hidden. First real case: Parrott, 29/09 at 07:06. The standing picture moved to `/saldos` instead: your three best projections with their value, clause and who reaches it.
* **🔕 A quieter 09:00**: the squad-value ranking left the digest (`/comparar` has it on demand, and it cost a squad read per manager), and the offers step now speaks only for an offer worth accepting. Six to eight messages became about four — a briefing that is always long trains you to skim past the one that matters.
* **💸 We were overpaying, by a lot**: Arda Güler and Camello both went to Rayo, and the post-mortem read 137 resolved auctions off the board. A bid of +5 % over the price wins about three in four under 5M; contested stars go for +20–35 %. The old ladder — the whole wallet for T1, `min(price × 1.7 / 1.5 / 1.2, price + 5M / 2M / 500K)` below — paid **6,36M above the runner-up** across the eight auctions it won (Valverde alone: 14,85M against 11,61M), and still lost Güler. First the cut-offs moved (800/600 → 700/550: only two players in LaLiga reached T1, and sixteen days of logs held one T2), then the shares: **T1 +40 %, T2 +20 %, T3 +10 %, T4 +5 %**. A top-tier bid short of cash now bids the whole wallet instead of skipping the player — with the new shares alone, Güler would not even have been bid on.
* **🗓️ How hard the next five games are**: Biwenger publishes its own fixture difficulty per side, weeks ahead. Every player table now carries a `Calendario (5)` column (`fácil 34`, `difícil 59`), each offer gets a line with it, and `/recomendar` uses it to break near ties (on day one: Leo Román over Courtois, Natan over Marcos Alonso). It is advisory everywhere — no bid reads it — and it stays out of `/alinear` on purpose: the projection already prices the next opponent. Games are ordered by kick-off, never by round number, because a postponed round sits among later ones. The bands are 45/55, since five averaged games pull to the middle and 40/60 left no club at all `difícil`.
* **📐 Room for it**: `Racha` is gone — nobody read it — and `Jugador` stopped being the widest column in the table, sized now to the 22 characters every name is cut to.
* **🤝 Two buttons**: 💰 Saldos and 🤝 Pacto on the menu. Pacto opens a picker rather than calling the API, so adding the label alone would have crashed on tap; a test now fails if any menu button has nowhere to go.
* **📚 The Biwenger API map, refreshed**: the board's money-moving entries, the league settings that matter (the hidden balance, the quarter-team max bid, the clause refund), your own pending bids, the price history and the fixture difficulty. The spec had declared OpenAPI 3.0.3 while using 3.1 and did not validate; it does now.
* **🧪 The ledger backfill stops trusting an old cache**: a player cached before a round was played had no report for it, so Jornada 7 read as "no data" until the cache was cleared by hand. Such a player is now fetched again, once.
* **🗑️ Read and rejected**: an ILP lineup solver (the exhaustive search over fourteen formations is already exact), bidding at market close (bids are blind, so a late one hides nothing), a flat calibration factor (it cannot change which eleven is picked), captain differentials (the 3M cap leaves no room) and a price-trend signal (too little on top of what `/ofertas` already weighs).

### **v9.0 - The Second Opinion (20 September 2026)**

Since v1.0 every decision this project makes has come from one voice. Jornada Perfecta picked the eleven, priced the bids, ranked the clausulazos and chose what to sell, and when it was wrong nothing in the system could tell. This release adds a second — Analítica Fantasy's Oráculo — and blends it into a single number every reader shares: the photos, the offers, the clausulazos, the emergency, `/comparar`, the auto-bid and the morning lineup.

A major because of what it changes underneath rather than what it adds on top. Every projection in the system now has two sources behind it, a scale conversion between them, and a rule for what happens when the second one is thin or absent.

Most of what follows is not the feature. The feature was a few days; the errors were the rest, and they are the part worth reading.

* **🔮 One number, with both sources beside it (the headline)**: `Proyección` carries the blend, and the table now shows the `JP` and `Oráculo` readings it came from. A blend nobody can take apart is a blend nobody trusts. `—` and `0` are kept apart — never rated is not rated-as-unplayable — and shortlist membership renders as stars, capped at three so the bonus cannot outweigh the blend.
* **📐 The conversion was wrong twice, and the second time the owner found it in production**: the two scales were bridged by a single multiplier, the median of `jp_sf / oraculo_points`. That assumes proportionality, and Oráculo has a floor: the ratio is 133 among players projecting 400+, 91 below, and 15 for one at JP 12. With ~540 players, mostly substitutes, **they set the median** — so the top of Oráculo's range was under-converted and the blend dragged good players *down*. It now maps by **percentile**: the reading converts to the JP value at the same rank. Run against a real squad it redistributes instead of deflating (one defender +39, another −39, deltas summing to about −5).
* **🪞 Before that it was mis-scaled per photo**: `conversion_factor` was recomputed from whichever rows a table happened to render. Measured on one squad: 127.8 whole, 133.2 for its first half, 102.9 for the second. The same player read 462, 469 or 431 depending on who shared his table — and `/comparar` ranks seven squads against each other, so every manager was measured with a different ruler. Fixing that consistency is what exposed the modelling error underneath it.
* **🧮 The blend was computed in the layer that draws**: `image_formatter` owned it, so every consumer that is not a photo — offers, clausulazos, emergency, `/comparar`, auto-bid, the lineup — silently read raw JP. Migrating readers one at a time was changing the source of a value nobody handed them. The blend moved to where rows are **built**, and the six call sites became one line each.
* **💸 The chollos trade**: Oráculo's `chollos` shortlist ranks by price, not quality, which is why it earns no projection bonus and gets its own path instead — bid `price + 150K` on every one in the day's market, let it rise, sell. The bid is weak on purpose: anyone who actually wants the player outbids it, so the ones that land are the ones nobody else bid on. `CHOLLO_MAX_BIDS=0` switches it off without a deploy, because it is the one path that spends money on players nobody intends to field.
* **🗓️ …and it would have fired on Fridays only**: the chollo was recognised by matching against the *projections*, which fill up as the matchday approaches — 67 players three days out, 497 on the eve — while the shortlists are published from the start. Monday to Wednesday the player was on the list, in the market, and invisible. The shortlists are now indexed on their own names. Caught by the owner reading the shipped design, with every test green.
* **🚫 The captain's goal weight was designed, tested, and dropped**: the plan was to prefer a cheap player with a real chance of scoring. The captain **doubles**, and doubling is monotonic — it cannot reorder anybody. `E[2X] = 2E[X]`, so in expected points the best captain is the highest projection, which is what the code already returned. Our own acceptance example proved it: 11.70 against 7.96 once captained, a gap the extra goal chance is worth 1.72 of. The test written first is what surfaced it; fitting the weight until the example passed would have buried it. The real argument is variance, not expectation, and it needs the live H2H scoreline.
* **👁️ `provider_watch` was going to be deleted for never catching anything**: checking that claim before deleting found **27 events across three matchday mornings**. The season starting is what woke it. It caught a fixture status nothing modelled and a disagreement between providers — Biwenger `discarded` with "Asuntos incompatibles con la práctica deportiva" against JP's fieldable `other`. A second projection source does not replace it: Oráculo disagreeing about a *number* is the blend's business, a provider reporting a *state* nobody models is a different question.
* **↩️ And then its finding was acted on wrongly, and reverted the same day**: `finished` arrived with the season and the lineup was changed to treat it as unplayable, on the argument that it was safe whichever way Biwenger locks a player. That rule was **asserted from memory** — the repo's first ground rule covers exactly this — and the case it missed drops a settled player out of the eleven, taking his banked points with him. The actual rule, now written down: Biwenger freezes the eleven at the matchday's first kick-off, so from Saturday the daily run is building *next* week's lineup and a played fixture is stale input either way.
* **🧹 `log_promotions` removed**: it recorded which promoted substitute reached the eleven and whom he displaced, but neither provider exposes what either then scored, so it logged the bet and never the outcome. About one a year — a decade of logs is one data point. The question it was collecting for now says what it actually waits on, which is a way to read real points.
* **📜 Biwenger's rules are written down, because guessing them cost a revert**: nine screenshots of the app's `REGLAS` screen, transcribed into [`biwenger-official-rules.md`](../../docs/technical/backend/biwenger-official-rules.md) and referenced from `openspec/project.md`. It settles three rules the code already depended on without stating: the lineup is registered **before** the matchday begins, an unoccupied position costs **−4**, and a negative balance at kick-off scores **nothing at all** for the round. It also separates what Biwenger fixes from what a league configures — including the scoring system, which this league customises.
* **🥅 And that immediately found a constant that had been wrong for a year**: `GOAL_BONUS` held `{POR 10, DEF 7, MED 5, DEL 4}`. The reglamento's art. 2.2 and Anexo I publish `{POR 6, DEF 5, MED 4, DEL 3}` — all four wrong, and every lineup tie broken with them since. The correction costs a claim: it was argued that magnitudes split a tie the direction could not, and that argument rested entirely on the invented numbers. The real ladder is evenly spaced, so a swap moving one man back and another forward **nets to zero**. The tie needed a real answer instead — the eleven that moves fewer players wins, because each displacement is a bet that the goal bonus decides the round.
* **💾 Six of six**: the billing account sat at nine Secret Manager versions against a free tier of six, all three excess in one `be_water` secret that had accumulated same-day iterations. Disabling them first was the wrong move and the repo's own cost script said so in a comment — billing counts every non-destroyed version. Destroyed, and the account is back inside the tier.

* **📒 What was projected, against what was scored**: four numbers decide the lineup every morning and none had a measurement behind it, while the projections were overwritten each matchday and lost as they went. One Firestore document per round now stores the per-player projections **and two elevens** — the blended one and the one Jornada Perfecta alone would have picked. Rounds where they agree teach nothing, so only the disagreements are data. Both halves are automatic: the projection is captured while the round has not kicked off, and the outcome of one finished round is collected per run, oldest first. The verdict rule lives under test rather than in the reporting script, and refuses to conclude anything until there are enough differing rounds — the whole point was to stop deciding by feel, so a premature number defeats it. [How to read it](../../docs/technical/backend/projection-ledger.md), including why replaying weights on the same data invalidates them, and why "no distinguishable difference" is a result rather than a failure.
* **🕳️ Three stacked defects, found because eight rounds all read zero**: the backfill reported `0 pts reales` everywhere. Biwenger's `reports(*)` had quietly stopped expanding nested objects, so every report arrived as `{"home": true}` — the draft skill's script had been broken the same way, silently, since August. Worse, a missing report scores **zero** through `personalizado`, which is the same number as a dreadful afternoon, so nothing in the output could tell an empty read from a bad squad. And the disk cache kept serving the broken responses after the fix. All three closed, and the middle one now says so out loud: a round missing any fielded player's report is refused rather than stored short.

* **🔭 The watcher sees the market too**: `provider_watch.observe` had only ever been handed the squad, about twenty players. It now also sees the market rows on the way past, which is where an unmodelled value is most likely to appear first.

### **v8.5 - Friendly Fire (15 September 2026)**

`/emergencia` spends one irreversible call, and nothing stopped it spending that call on a friend. Fixing it meant deciding what a pact *is* — advice or a rule — and the answer turned out to be both, differently, in the two flows that share a candidate pool. The rest of the release is a backlog swept item by item, where the recurring finding was that several lines had been asking about numbers and triggers that no longer existed.

* **🤝 A per-manager non-aggression pact (the headline)**: `/pacto` opens one toggle per rival, and `/emergencia` never proposes a protected manager's player again. `/recomendar` still lists them, flagged — it is advice about the whole market, and you decide whether a pact still holds. That asymmetry ruled out the obvious implementation: `filter_affordable` is **shared**, so a veto there would have hidden them from both. All **three** pool sites are gated, including rebuild *execution*, whose `else` branch re-picks a substitute and would otherwise have signed around a pact edited after approval.
* **🗓️ The pact outlives the season**: stored at `pactos/actual`, deliberately not keyed by season the way rebuild plans are. Season-keyed it would empty itself at every rollover in silence and fail **open** — the new year's first `/emergencia` proposing the very manager it protects.
* **⏳ `/pacto` answers the tap**: three separate defects made a working picker feel broken — no toast, a webhook that fetched inline (one slow call away from a retried webhook and a duplicated picker), and **two Biwenger round trips per tap**, because the toggle already returns the refreshed list and the bot re-read it anyway.
* **🏆 The Liga H2H champion exists outside the rulebook**: art. 3.5 proclaims one and `SPECIAL_TOURNAMENTS` had no slug. `champion()` returns `None` twice over — an unfinished season is not a title, and a tie art. 3.4 cannot break here must not become a coin toss presented as one. Reaching it needed the two name universes joined first: the reglamento prints `Lillo`, Biwenger holds `Jorge`, and a table (not a normalisation rule) now crosses them, with a test that fails the build if the calendar gains a name nobody mapped.
* **⚖️ The draft can price a cameo honestly**: Aspas took 143 points across 32 appearances having started 10, and on raw `sf` he outbids a regular starter. `--starts-penalty` discounts that — and is **off by default**, because the draft is annual and irreversible. It exists so the two fifteens can be compared before either is bought.
* **📏 The bar in the code is the bar that runs**: `LINEUP_SUB_STARTS_ABOVE` defaulted to 350 while production ran 300, so the backlog spent months asking about a number nobody executed. Twelve months of logs hold exactly one promotion, and 350 would have prevented it.
* **🔍 Two silent sensors, verified rather than assumed**: zero disagreements and zero `break` sightings could mean "never happened" or "never logged". They are wired and not swallowing exceptions — but `_watch_disagreement` cites a 1-in-481 rate measured league-wide while only ever seeing ~20 squad rows, which is one sighting per two dozen lineups. "A season to count" was optimistic by an order of magnitude.
* **🧹 Two items closed by writing down what was already true**: `decide_offer` is not retried, because accepting an offer moves money and a lost reply is indistinguishable from a lost request. And splitting `core` was waiting for "a second package needing a domain-model layer" — `be_water` arrived and wrote its own, so that trigger could never fire.

### **v8.4 - The Sheet Decides (27 August 2026)**

The Lloros Awards page had rendered empty for a year. The cause was a service-account key someone disabled during a cleanup, but the reason nobody fixed it for twelve months is the interesting part: every competition needed its own sheet id, its own GitHub secret and its own deploy, so nothing about those pages was ever one edit away from working. This release publishes the **Liga H2H**, retires that shape, and hands the page over to the spreadsheet.

* **🤝 The Liga H2H is on the site (the headline)**: 35 matchdays, standings and the full fixture calendar, from the spreadsheet the organiser already keeps. Chapter III of the reglamento existed in the rulebook and nowhere else.
* **📋 The sheet is an input form, not a data source**: only the two scores per match are read. The calendar comes from `constants.H2H_ROUNDS`; results, points, difference and the whole classification are computed here from arts. 3.3 and 3.4. That was not tidiness — the sheet's own classification is a `SORTBY` rendering `#NAME?`, **and** it orders by points-for where the reglamento orders by victories. Reading it would have published a wrong table. The computed standings were checked against the sheet's `COUNTIFS` block: identical for all seven presidents.
* **🎯 A tie it cannot break is marked, not invented**: art. 3.4's third criterion is the season's Liga Regular total, which is not in this spreadsheet. Two presidents level on points, difference and wins get an *empate técnico* marker rather than a fabricated rank.
* **🧮 A row that disagrees with the calendar loses its scores, loudly**: `Equipo 1`/`Equipo 2` are read as a checksum against the reglamento's own fixture list. Reorder a row and the page names the mismatch instead of landing 78–43 on the wrong duel for the rest of the season.
* **🗂️ Competiciones: the tabs are the workbook's tabs**: configuration now holds one entry per season — a list of workbook ids — and nothing about what is inside them. Each tab classifies itself (`Jornada | Partido` is the H2H block, `Nombre de la liga` in A1 is a table). **Adding a competition is adding a tab**: no code, no secret, no deploy. It works — a `MPV` trophy nobody told us about appeared on the site by itself.
* **🎄 A group stage is several tables, and used to be one**: a tab holding `GRUPO A` and `GRUPO B` has a header row each; the old reader took the first as the only one and rendered GRUPO B's header as though it were a team. Live all along, invisible only because the pages were dark.
* **🔇 Nothing is dropped in silence any more**: `get_sheets_data` skipped any tab under six rows without a word, so a half-written competition looked exactly like one that did not exist. Retired. What the reader ignores, the page now names.
* **📱 Card-per-row on a phone**: standings and every competition table follow `DESIGN.md` below `md:`. Copa Castolo grows a column per matchday and would have reached 36 by May — which is the sideways scroll this removes.
* **⚡ One read serves the whole page**: every tab of a workbook arrives in two API calls via `batchGet` instead of one call per tab, cached five minutes for all visitors and rendered server-side. Switching tabs is a class toggle — no request, no spinner. `/admin` flushes the cache for whoever just typed a score.
* **🛟 A failed read serves the last good one**: stale, with a banner. The first attempt synthesised a calendar on failure and thereby gave an H2H tab to a season that never played the competition. Stale-but-real beats fresh-but-wrong.
* **🧹 Retired with it**: the Ligas Especiales (the league dropped them; 25-26 stays readable as archive), a Sheets round trip `/reglamento` made on every visit and handed to a template that never mentioned it, two award endpoints resolving their season from the session cookie, and spreadsheet cells going straight into `innerHTML`.
* **🔑 6/6 again**: auditing the free tier while wiring the secrets turned up a billing account at **8 active Secret Manager versions against a free tier of 6** — `INFRA.md` had claimed 6/6 for months. One secret carried three versions while everything read `:latest`. The repo-wide runbook documented rotating a secret without destroying the one it replaced, which is how they got there; it now says both halves.

### **v8.3 - What the Draft Actually Was (8 August 2026)**

The 105 picks are in and the squad is a 2-5-7-1 — seven midfielders, one forward. The generator that was supposed to propose it could only ever build a 2-5-5-3. That gap, and what it turned up underneath, is most of this release: three separate places where the code held a rule the game does not have.

* **🧩 The squad shape is searched, not assumed (the headline)**: `archetypes.build()` filled one hardcoded 2-5-5-3 and handed back whatever came out. It now searches the **41 shapes** that hold fifteen players and can field an eleven, keeping the strongest XI. The classic shape is inside the search space, so the answer is never worse — a property the tests pin. On the real 26-27 ranked CSV **every archetype improves and none picks 2-5-5-3**; "2 galácticos + despojos" went from 3824 to 5548.
* **⚽ Two formations Biwenger offers and we did not know about**: the app's *Estrategia* picker lists fourteen; the api knew twelve, missing **3-2-5** and **5-1-4**. Not cosmetic — `composition_ok` gates draft picks, so a squad with a single midfielder was declared unable to field a legal eleven, citing a floor of "at least 2 MID" that 5-1-4 disproves. Same family as the multi-position bug that blocked a live pick. `/alinear` can now propose both, and a test pins the set against the app.
* **🧷 One formation list instead of two**: the draft skill kept its own copy and had drifted to seven entries. It now imports production's, for the reason `squad_is_legal` already gave — *"so the two cannot drift apart"*. Only one of the two rules had been following it.
* **🔗 Proof the bot and the api agree**: `/comparar` shipped with a route, a menu button, a help line and no dispatch branch — reachable by tapping, dead when typed. Two green suites, one broken feature, because nothing crossed the boundary between them. A new in-process suite drives a Telegram webhook through the real path (command parsing → route table → Flask routing → the real action → the real renderer), faking only Biwenger and Jornada Perfecta. Deleting the branch again fails **four of its five tests**.
* **🛡️ A guard for the gap between the lock and the image**: Bazel resolves `requirements_lock.txt`; production runs whatever `docker/Dockerfile.base` pip-installs. They agreed only by discipline, and the failure mode is green tests plus an `ImportError` at cold start. `scripts/check_base_sync.py` now checks it in CI, deriving runtime-versus-dev from pip-compile's own `# via` annotations rather than a list that would rot like the thing it guards. It immediately caught a runbook that regenerated `requirements.in` over six of the seven module files.
* **🎯 CI runs the tests a change can break**: every pull request ran all ten suites, including documentation-only ones. Targets now come from `rdeps` over the build graph — be_water alone for a be_water change, all ten for `core/`, **none for docs**. Build files and CI itself fall back to everything, since `rdeps` cannot see them. A docs PR's Test job went from **89s to 21s**; `master` still runs `//...`, so nothing deploys having been tested selectively.
* **🧱 The build macro knows a job from a service**: `python_service` took nine unvalidated keyword arguments; a string where a list belongs surfaced far from the BUILD file that caused it. It now takes validated structs and fails naming the parameter. `scraper_job` — the last hand-rolled BUILD, sixty lines of the macro rewritten by hand — builds through `python_job`, which exists because a Cloud Run Job never listens and should not be handed a `PORT`.
* **📄 Decisions written down instead of re-argued**: why the images are a fat base plus source layers and **not** distroless, with the measurements (41.0 MB against 21.4 MB, on a registry using 159 of 512 free MB) and the trigger that would reopen it. Also the honest correction that there is no revision rollback: the cleanup job keeps one digest per service, so recovery from a bad deploy is revert-and-redeploy, not a traffic switch.

### **v8.2 - The Draft, Measured (4 August 2026)**

Shipped mid-draft, which is how most of it was found. The squad builder ranked players by a projection of a scoring system this league does not use, the plan was written once and never revisited, and the draft had no notion of being over. Three assumptions, all wrong, all corrected against the 105 picks actually happening in the room.

* **📊 Real points instead of a projection (the headline)**: Jornada Perfecta projects *SofaScore*; this league scores *Personalizado*, and the measured ratio between them ranges from **0.225 to 0.610** — no constant makes them comparable. `fetch_real_points.py` now computes each player's true total from per-match `rawStats` for a bounded shortlist, and the generator ranks on that where it has it and on a **per-line calibrated** projection where it does not. The gap is not academic: Dmitrović was the *sixth* goalkeeper by projection and the *first* by real points, and Sadiq projected 152 against 91 real.
* **⏱️ Starts, not appearances**: a substitute's total does not transfer to a starting slot — every play and win bonus in this league needs **more than 65 minutes**. Iago Aspas scored 143 points across 32 appearances having started 10 of 38. Rankings now surface starts and minutes-per-game alongside the total, which is what turned a 0.66M defender with 19/38 starts into a better buy than a dearer one with 14/38.
* **🔒 The draft now ends**: after the final pick the bot happily kept accepting `/pick` and `/deshacer` — and `/deshacer` is a real `release_player` + `apply_bonus`, so run in October it does not undo a draft pick, it **sells a player mid-season**. The last pick now closes the draft and a closed draft rejects both writes before ever contacting Biwenger. `open.py` and the new `close.py` bracket the whole thing, dry-run by default.
* **🔁 A plan you recalibrate, not a plan you follow**: `final-decision.md` rots with every rival pick — by pick 73 half its names were gone. Two new read-only scripts fix that: **`board.py`** recomputes what you hold, what you can still afford (reserving the cost of every mandatory slot you have not filled) and who is free, straight from Firestore; **`risers.py`** diffs two market exports to show who the league is actually buying, which in pre-season is pure demand and the closest thing to a starting-XI leak.
* **📦 A history that feeds next year**: `close.py` writes `history/{season}.md` and a machine-readable `.csv` the next draft reads, plus a versioned exclusions file recording **why** each player was cut. Both are committed; everything else the skill produces stays local. Firestore only holds 26-27 onwards, so 27-28 is the first draft with a real reference model.
* **🙅 A column that stopped lying**: the availability model claimed to predict whether a specific pick would survive to your turn. It divided by the players of that band who *end up drafted* rather than the ones who *exist*, and flagged Gerard Moreno as unreachable at pick 17 — he went undrafted across all 105. Two rewrites failed too (a draft consumes a fifth of the market; nobody buys a price band in quality order), so it now reports the measured drain, `gone/supply`, and claims nothing more.
* **🗂️ Skills scoped to their package**: the Biwenger-specific `draft` and `season-rollover` skills moved out of the repo root into `packages/biwenger_tools/.claude/`, where Claude Code prefers them when you work inside that package. Operational scripts got grouped by subject (`scripts/draft/`, `scripts/scraper/`) instead of sharing one flat folder.

---

### **v8.1 - Specs, and Tests That Bite (26 July 2026)**

No new buttons — this one hardens the foundations. The behaviour the platform *must* keep was scattered across test docstrings, memory and ops docs; now it lives in one place, the coverage gauge that read zero reads real numbers, and the auto-bid engine got put through a gauntlet that hunts tests which only *look* like they protect you.

* **📐 Behaviour specs, one source of truth (the headline)**: a new `openspec/` folder (the tool-agnostic [OpenSpec](https://github.com/Fission-AI/OpenSpec) convention, markdown only, no CLI) captures *what each capability must do* as `Requirement` + `WHEN/THEN Scenario`, one folder per package. The biwenger surface is fully specced — `auto-bid`, `clausulazo-emergency`, `clausulazo-recommendations`, `daily-digest` (the SLO as a requirement), `offers-inbox`, `auto-pick-lineup`, `team-analysis`, `league-scraper`, `web-dataviz` and the whole `telegram-commands` bot (33 tests, previously zero spec). Every scenario links the test that verifies it; `OPERATIONS.md` now points here for the *what* and keeps only the *how*.
* **📊 The coverage gauge actually works**: `bazel coverage` reported `LF:0` for every file — the `rules_python` toolchain had no coverage tool wired, a false green. One line in `MODULE.bazel` (`configure_coverage_tool`) fixed it; real line coverage is **~80% repo-wide** now, and `docs/operations.md` documents the command.
* **🧬 Mutation-testing pilot on auto-bid**: 259 mutants, 68% killed on the first pass. Triaged the survivors — most are cosmetic (log strings, dict keys) and left alone on purpose; three were real untested boundaries, now covered: the `SF > 200` summary threshold, the zero-cash fallback, and a `continue`-vs-`break` that a mid-list unmatched player had been masking. The ad-hoc runbook lives in `docs/operations.md`.

---

### **v8.0 - The League Reboots, the Repo Grows Up (16 July 2026)**

Biwenger reset the league on 14 July. The daily digest met an empty squad, crashed inside matplotlib, and took the market analysis down with it — the exact single-point-of-failure this release kills. Around that incident, an audit-driven hardening spree: CI on every PR, real branch protection, keyless deploys, zero plaintext secrets. The league starts from scratch; the repo has never been more grown-up.

* **🔄 Season 26-27 survival (the headline)**: Empty squads crashed `build_table_image` and the whole digest with it. Fixed twice over: the renderer now draws a placeholder for empty tables, and each digest section runs isolated — a dead section posts a one-line note and the rest still arrives. Verified live (`my_team: 0, market: 15`). New league member Manu joins `LEAGUE_MEMBERS`.
* **⏸️ Auto-bids paused until September**: New `AUTO_BID_PAUSED_UNTIL` (default `2026-09-01`, env-overridable). The digest skips bidding and posts a pause note instead; `/pujar` stays manual; it re-enables itself on the date. A malformed date fails open.
* **🛂 CI on PRs + branch protection**: `ci.yml` gates every PR with lint + the full test suite; `master` requires green checks, `enforce_admins` on, direct pushes bounce (tested live). The documented "master exception" is gone — rules are for everyone, urgent takes the same path.
* **🔐 Keyless deploys (WIF)**: All six auth blocks swap the long-lived `GCP_SA_KEY` for GitHub OIDC → 1-hour SA tokens. GitHub secret deleted, exportable key disabled. Verified with a full 5-module deploy; timings unchanged.
* **🤫 Flask secrets out of plaintext**: `SECRET_KEY`/`ADMIN_PASSWORD` move from the visible revision spec into `flask-web-config-regional`. GitHub secret list down to 3, all in active use.
* **⚖️ MIT LICENSE + 📜 OpenAPI spec**: The public repo is now legally reusable, and the reverse-engineered Biwenger API we consume is documented in `docs/external/biwenger-api.yaml`.
* **💰 First-ever charge, killed**: July's cents came from 5 stale *disabled* secret versions (disabled still bills; destroyed doesn't). Destroyed, cost checker hardened. €0.00 expected from August.
* **🧹 Sweep**: Python 3.13 in CLAUDE.md, Teams Analyzer out of the ops index, fossil `pytest.ini` deleted, `PENDING.md` refreshed with owner-tagged follow-ups.

---

### **v7.3 - The Lost Episodes (25 June 2026)**

Written in hindsight: between The Red Button and the season reset, a steady stream of work shipped without ever getting its release notes. This entry is the paper trail catching up.

* **🗓️ Season 26-27 rollover, the code half (26 May)**: `TEMPORADA_ACTUAL=26-27` across configs and CI, the 25-26 **palmarés auto-built into Firestore** by the new `fetch_palmares` script, and `LEAGUE_MEMBERS` born in core as the stable user_id → real-name map.
* **🎯 Auto-bid tier engine v2 (24 May)**: New T4 tier (SF 300-400 → price+500K), every non-T1 bid now `min(price × multiplier, price + cap)`, inclusive lower boundaries, a 0-1000 € anti-bot jitter, and a 90-day TTL on the Firestore bid log.
* **📬 `/ofertas` — offers inbox (24-25 June)**: Received offers scored (price vs cf-base value, SF, starter status) with inline ✅/❌ buttons. Opinionated: a T2 score alone is a REJECT (loss aversion), and `is_starter` reads Biwenger's real saved lineup.
* **🚑 Digest timeout hardening (23 June)**: The 22-23/06 silent-failure incidents got per-photo text fallbacks and a top-level failure notification. Silent failures became loud ones.
* **⌨️ Persistent reply keyboard (24 May)**: The bot's main menu becomes an always-visible keyboard pill instead of the inline `/menu`.
* **📱 iOS home-screen icon (24 June)**: Proper icon + app title when the web is added to the home screen. Small thing, feels native.
* **📊 STATUS.md + the single SLO (24 May)**: A living maturity report and one measurable promise: the 09:00 digest lands end-to-end in ≤ 5 minutes.
* **🧹 Data-layer last rites (26 May + 11 June)**: The CSV serialization layer deleted for good; `firestore-surgery` joins `scripts/` for scraper recovery.

---

### **v7.2 - The Red Button (2 June 2026)**

Getting clausulated wrecks your planning. Now there's a red button: `/emergencia` looks at your cash, your squad and what was just taken from you, proposes who to clause in return, and waits for an explicit Yes before touching Biwenger. Cash-justo (no margin), the right position, irreversible — with a confirmation step on top.

* **🚨 `/emergencia` (the headline)**: New bot command + `POST /emergency/clausulazo/{preview,execute}`. Detects clausulazos against you in the last 24h and proposes a target using the same SF-affordable-in-position logic as `/recomendar`, but with cash-justo (`target = cash`, no dynamic margin) because the op is irreversible. The preview carries inline `✅ Sí, clausular` / `❌ No, cancelar` buttons; tapping Sí executes with the exact `player_id`/`owner_id`/`amount` you saw, no recomputation (if your cash changed between preview and confirm, Biwenger rejects and we surface the error cleanly). No cancels without touching anything.
* **🔎 Selector when ambiguous**: A live probe of the transfer board revealed that Biwenger packs multiple clausulazos into a single entry with one shared `date` — and the order inside the entry is not chronological, so when there's >1 clausulazo against you the "most recent" is not determinable from the JSON. The fix: when there's >1 loss or 1 multi-position loss in 24h, the preview becomes a **selector** that lists each loss with its position and offers a "✅ Reforzar X" button per affected line (plus "🌍 Línea más mermada" as an override). Your tap pins the position and the api re-renders the Sí/No preview. For a single single-position loss the flow goes direct.
* **💸 Auto-bid: distinct icon for "out of cash"**: The daily bid summary now separates budget skips (`💸 Sin pasta para Bellingham · T2 (SF 720) · puja 14.000.000 € > cash 3.000.000 €`) from tier-floor skips (`⏭️ Saltado Aramburu (SF 248 < 300)`). Before, both rendered as `⏭️ Saltado` with a plain reason and a T2 SF 750 player blocked by budget looked the same as a trivial low-tier discard — the difference matters at a glance. If three candidates queue up and the first is too expensive, the loop still moves on to the next one as before; only the rendering changes.
* **🆕 SDK `place_clausulazo`**: `BiwengerClient.place_clausulazo(player_id, amount, seller_user_id)` → `POST /api/v2/offers` with `{to: <seller>, type: "clause"}`. Requires `amount >= clauseValue` and an open clause window; the most common 400/403 messages get mapped to readable errors. Probed live against real clausulazos (Iago Aspas and Pubill say hi).
* **🧱 Responsibilities split**: `emergency.py` carved into `clausulazo_detection.py` (what was taken from you, which squad line is weakest, which outfield positions are touched) + `clausulazo_candidates.py` (already had `gather_rivals`/`filter_affordable`, now also owns `pick_top_in_position`) + `emergency.py` (flow + UX only). Each with a clear contract, and `clausulazo_candidates` is shared 100% with `/recomendar` — the "which rival can I clause" logic lives in exactly one place.
* **🛠️ `format_euros` in core**: Three identical copies of `_euros` (in `auto_bid`, `recommendations`, `emergency`) collapse into a single `core.utils.format_euros`. Same for the private `_sf_of` in recommendations → the public `sf_of` from `clausulazo_candidates`. Same render, one source.
* **🔒 CI: lock master deploys**: The Deploy to Cloud Run workflow had no top-level `concurrency`, so two PRs merged 10s apart (#124 and #125) ran deploys in parallel; the older build finished last and silently overwrote the newer one — the api ended up at `3f7abeb` (PR #124) even though #125 merged after, and `/emergency/*` routes 404'd with both deploys reporting "success" in green. Fix: `concurrency: { group: deploy-master, cancel-in-progress: false }` at the workflow root. No merge loses its deploy.
* **🎛️ Preview preserved on confirm**: Tapping `✅ Sí, clausular` no longer overwrites the preview with an "executing…" line — now it only strips the buttons (via the new `edit_message_reply_markup` helper) and the preview with the context of what you approved stays readable in the chat history. The "executing…" and the success message land as fresh sends below it.
* **🏷️ Bot autocomplete with `/emergencia`**: `setup_commands.py` (which CI runs after every bot deploy) now registers `/emergencia` in the command list. The handler worked before, but the command didn't show up when typing `/` in Telegram.

---

### **v7.1 - Auto-bid at Dawn (24 May 2026)**

Wake up, brew coffee, open Telegram: 🛡️ Mi equipo, 🛒 Mercado, 💸 Pujas automáticas — in that order, every morning at 09:00 Madrid, all triggered by a single Cloud Scheduler tick. The new auto-bid walks the daily free-agent market, scores every candidate against SofaScore via Jornada Perfecta, and bids by tier until cash runs out. Zero clicks. Just bids.

* **💸 Tiered auto-bid (the headline)**: New `logic/auto_bid.py` + `POST /market/auto-bid` endpoint. Tier table over Biwenger's cf-base `price`:
  - **SF > 800** → all-in (`remaining_cash`, price-agnostic — never leave cash on the table)
  - **600 < SF ≤ 800** → `price + 5M` (aggressive)
  - **400 < SF ≤ 600** → `price + 2M`
  - **SF ≤ 400** → skip
  Walks candidates SF-DESC, skips when target_bid > remaining_cash (no downsizing), continues past per-bid 4xx so a single rejected offer doesn't abort the loop.
* **🔗 Chained into the daily digest**: Single cron, single process. `digests.run_daily` calls `auto_bid.run_auto_bid()` after sending the two PNGs — guarantees the chat reads squad → market → bids in that order. Wrapped in a broad try/except: a broken auto-bid run must not invalidate the digest already sent.
* **🔁 Idempotency via Firestore**: Each placed bid writes to `auto_bid_log/{YYYY-MM-DD}/bids/{player_id}`. The run reads today's log up-front and skips any player already bid — so when Cloud Scheduler retries a transient 5xx, we don't double-bid the players that already went through.
* **🤖 Manual trigger `/pujar`**: New bot command + 💸 Pujar button in the inline menu. Dispatches the same `/market/auto-bid` endpoint for ad-hoc runs (useful for testing without waiting for the cron, or re-running after a manual cash injection).
* **🆕 SDK `place_market_bid`**: `BiwengerClient.place_market_bid(player_id, amount)` → `POST /api/v2/offers` with `{to: null, type: "purchase"}`. The `to: null` marker is the differentiator for computer-owned daily-market players; user listings (`to=<seller_id>`) are explicitly out of scope.
* **🛡️ JP cache fingerprint hardened**: The freshness probe used to read `updated_at` of a single player. JP writes the league in a batch over a few minutes, so each player has its own timestamp inside the batch window — sampling just one was brittle when the top-priceIncrement player happened to be a no-op in the latest refresh. Now probes 5 and takes `max(updated_at)`. Cost: ~1 KB vs ~200 B, the false-negative rate drops to vanishing.
* **📊 Scraper notify now counts clausulazos**: The post-run Telegram ping went from "🧹 Scraper OK · 1 mensajes nuevos · 15s" to "🧹 Scraper OK · 1 mensaje nuevo · 104 clausulazos · 15s". Visibility into a number that previously required opening the web to find out.
* **🩹 CI fix**: bot setup-commands step installs `python-json-logger` so it can import `core.utils.get_logger`. Silent failure pre-fix; loud success post-fix.

---

### **v7.0 - Welcome, Mrs. Firestore (21 May 2026)**

The data layer grows up. Two years of CSVs on Google Drive — funky `.csv` files downloaded and parsed on every page load, mounted SA keys, the occasional silent stale read — are gone. Firestore is now the only data backend: scraper writes, web reads, with server-side queries, composite indexes, and ADC (no SA key file). The web layer feels instant. The scraper is dual-write no more. Cost stays at €0/month (free tier covers our league traffic by orders of magnitude).

* **🔥 Firestore SDK + domain**: New `core.sdk.firestore` wraps the `google-cloud-firestore` client (get / set / list / query / count / batch_write / delete_collection). Domain models gain `from_firestore()` / `to_firestore()` symmetric with the CSV helpers; new `Palmares` model joins the family. Schemas, indexes and read-cost reference live in `docs/firestore.md` — one place to check.
* **📥 Scraper writes only to Firestore**: `comunicados/{season}/messages` keyed by SHA-256 of (date + content) — deterministic and idempotent. `participacion`, `clausulazos`, `tabla_justicia` get the wipe+bulk-write treatment so deletions upstream propagate cleanly. Drive uploads retired.
* **🌐 Web reads Firestore with server-side queries**: `repository.py` runs typed Firestore queries directly, including a composite index for `messages` (filter by category + order by date desc) so pagination doesn't pull the world. Palmares is sorted client-side because `__name__ DESC` is not auto-indexed.
* **🔐 ADC instead of an SA key**: Cloud Run compute SA gets Firestore access at project level — no key file mounts, no `GOOGLE_APPLICATION_CREDENTIALS` env var. The web image used to set GAC pointing at the Drive SA; flipping that on for Firestore was a silent regression we hit and fixed. Drive SA (`biwenger-tools-sa-regional`) still mounts because Sheets API needs it for ligas especiales / palmares — to be repointed when the Drive folder is purged.
* **🔁 Backfill script**: `scripts/backfill_firestore.py` seeds Firestore from the existing CSVs. Re-runnable (wipe + write). Kept post-migration as a recovery tool in case the DB ever needs a rebuild.
* **🐍 `python-base` image rebuilt**: `google-cloud-firestore` + `grpcio` baked in. Matplotlib restored on the api side (the rebuild had dropped it).
* **📋 `/menu` with inline keyboard**: `/menu` (and `/start`) now post a clickable inline keyboard with the main actions instead of forcing the user to remember the slash commands. Tapping a button fires the same dispatcher as the text command. `/analizar` opens a manager picker as a second keyboard.
* **📣 Scraper notify + `/scrapper` bot command**: The scraper Cloud Run Job now pings Telegram when it finishes (success or error), and the bot exposes `/scrapper` to queue an execution on demand.
* **🛡️ `/alinear` hardening**: Captain MV cap is checked against the **cf-base price**, not `owner.price` (the per-league live MV) — Biwenger's server validates against cf-base, so picking a 3M-cf player at 1.6M owner.price was getting rejected silently. Fixed at the row builder level.
* **💰 `/recomendar` polish**: `maxBid` computed client-side (`cash + 25% of squad MV` — verified against the Biwenger UI to the euro). Dynamic margin proportional to cash (40% rounded to nearest 500k, clamped to [2M, 10M]). Spanish-style euro format and a sharper cash+margin affordability filter.
* **🚑 CI recovery**: `deploy.yml` gains a `workflow_dispatch` trigger so a missed GH push event can be replayed manually (`gh workflow run "Deploy to Cloud Run" -f deploy_<mod>=true`). Fewer "the deploy didn't fire" moments.
* **🧹 Sweep**: Translation pass on the remaining Spanish docs. `core.sdk.gcp.{find_file_on_drive, upload_csv_to_drive, download_csv_as_dict, get_file_metadata}` retired. `docs/TODO.md` deleted (superseded by `.claude/plans/`). Hermetic black/flake8 via bazel.

---

### **v6.0 - The API Era (18 May 2026)**

The Telegram bot stops fanning out to a Cloud Run **Job** and starts calling a real HTTP **Service**. Five business modes — analyze, my team, market, auto-lineup, daily digest — now live behind RESTful endpoints in `biwenger-api`. The job that spent 5–10 s of cold start on every `/alinear` is gone. A new `/recomendar` command tells you whom to grab if you get clauselazo'd. Six PRs, end-to-end.

* **🆕 `biwenger-api` (Cloud Run Service)**: new package `packages/biwenger_tools/api/`. Flask + gunicorn, `--no-allow-unauthenticated`. Endpoints (English, RESTful):
  - `GET /health` (NOT `/healthz` — Google Frontend reserves it on `*.run.app`)
  - `GET /version` · `{service, commit, deploy_time}`
  - `GET /teams` · all managers + market (was `/analizar`)
  - `GET /teams/mine` · my squad (was `/myteam`)
  - `GET /market` · transfer market (was `/mercado`)
  - `POST /lineups/auto-pick` · pick + apply lineup (was `/alinear`)
  - `POST /digests/daily` · cron-only daily digest
  - `GET /budget/recommendations[?top=N]` · **new** — top affordable clausulazo targets per position
* **💡 `/recomendar` — "if I get clauselazo'd, who do I grab?"**: pulls cash + `maxBid` from `/account`, walks every rival squad, filters clausulable players whose clause ≤ max bid, groups by primary position, returns top 3 per position. Multi-position players appear once (under their primary) with a `[multi: MED]` badge — never duplicated. Text message, not PNG.
* **🤖 Bot ↔ API auth**: bot calls api with a Google-signed ID token (`fetch_id_token` against the metadata server). Compute SA has `roles/run.invoker` on `biwenger-api`. Same for Cloud Scheduler.
* **📦 Package rename + cleanup**: `packages/biwenger_tools/telegram_bot/` → `bot/`. `packages/biwenger_tools/teams_analyzer/` deleted entirely. Cloud Run service `biwenger-telegram-bot` → `biwenger-bot`. Cloud Run Job `biwenger-teams-analyzer` deleted. Net topology shrinks from 6 to 5 deployed units (4 services + 1 job).
* **🚏 `/healthz` lesson learned**: Google Frontend on `*.run.app` reserves the exact path `/healthz` and returns its own 404 before the request reaches the container. `/HEALTHZ` (uppercase) goes through. `/health` works. Renamed across PR 2.
* **♻️ Row builder reuse**: `build_squad_rows` carries both formatted strings (`Clausulable`, `Cláusula` — for the PNG renderer) and raw values (`clause_value`, `clausulable_now` — for the JSON recommendations endpoint). One source of truth, two consumers.
* **🧹 Sweep**: READMEs, `docs/operations.md`, `docs/gcp.md`, `AGENTS.md`, CLAUDE.md, skills updated. Orphan Artifact Registry images (`telegram_bot`, `teams_analyzer`) removed. `scripts/check-gcp-costs.sh` and `scripts/clean-images-artifact.sh` re-run green against the new topology.

---

### **v5.2 - Bulletproof /alinear (17 May 2026)**

After v5.0 wired up `/alinear`, real-world use surfaced rough edges: a multi-position squad timed out the 300 s job, "no convocado" players left empty slots that Biwenger penalised, ties between formations were broken arbitrarily, and a flaky PUT to Biwenger occasionally failed silently. This release closes all of them.

* **♻️ Memoised lineup search**: `pick_lineup` now caches `(remaining_players, remaining_slots)` states across the backtracking. A squad of 12 with multi-position players that previously timed out the Cloud Run Job completes in under a second.
* **🎯 Global SF maximisation + back-bias tiebreaker**: The picker compares whole assignments lexicographically by `(sum of SF, back-bias)`. When two formations tie on SF, the one placing more players further back wins — capturing the per-position goal bonus the SF score doesn't model (DEF +7, MID +5, DEL +4).
* **⚠️ "No convocado" demoted to last-resort fallback**: Players JP flags as not in the matchday squad used to be hard-excluded, leaving slots empty and costing -4 each. They now score `SF=1` — only chosen when no real alternative exists. Better 0 points than -4.
* **🔁 Retried Biwenger lineup PUT**: `set_lineup` now retries transient network failures (2 s / 5 s / 10 s backoff). Permanent 4xx errors (e.g. invalid captain) fail fast. If all retries fail, the bot sends a clear error to Telegram instead of going silent.
* **🪲 Squad breakdown logging**: When `/alinear` returns `None`, the analyzer logs why — counts of `injured`, `suspended`, `doubt`, `no_match`, `not_in_lineup`, `no_jp`, `available`, plus names grouped by primary position. Debuggable from Cloud Logging instead of guessing.
* **📦 `/version` on both bots**: New command shows SHA + deploy time for the bot service, and for the Biwenger bot also the analyzer-job's `updateTime` (formatted in Madrid local time, not raw RFC3339).
* **🧹 `lineup.py` refactor**: `pick_lineup` decomposed into smaller pure helpers (`_sf`, `_is_available`, `_is_uncalled`, `_back_bias`, `_pick_reserves`, `_pick_captain`). Worked-example docstring with the multi-position case that motivated the exhaustive search.

---

### **v5.1 - The Return of Chuck (10 May 2026)**

A bot that first went live on 6 October 2015 — commit message: *"appbot example"* — is back. It spent a decade dormant in a public GitHub repo, originally built to experiment with Node.js, Heroku, and the Telegram Bot API. It now lives in this monorepo, rewritten in Python, deployed on Cloud Run, and sharing the same Bazel infrastructure as everything else. Same jokes. Different everything else.

* **🤜 Chuck Norris Bot resurrected**: New package `packages/chucknorris_bot` — Python/Flask rewrite of the [original 2015 Node.js bot](https://github.com/jorgelillo7/ChuckNorrisJokesBot). Supports `/random`, `/science`, `/food`, `/animal`, `/dev`, `/start` and `/help`. Facts served by [chucknorris.io](https://api.chucknorris.io), secured with Telegram webhook secret validation, deployed on Cloud Run.
* **🌐 Landing page recovered**: The original Bootstrap + jQuery + Angular frontend is gone. In its place: a pure CSS dark-mode landing — near-black background, `CHUCKBOT` in Black Ops One with a red glow, command grid, and an origin card telling the 2015 → 2026 story. No JS, no frameworks, no images.
* **🔑 Webhook secret newline fix**: Cloud Run mounts secrets with a trailing newline; `config.py` now strips both token and webhook secret to avoid silent 401 mismatches on every Telegram update.
* **🎨 DESIGN.md**: Design system documented — colors, typography, component rules — following the same format as `biwenger_tools/web`.

---

### **v5.0 - Interactive Bot & Automatic Lineup (10 May 2026)**

The analyzer grows a brain and a mouth. A dedicated Telegram bot service wires up five commands, and the new `/alinear` engine picks the best eleven for you — backtracking across every formation, respecting positions, injury statuses, and a captain price cap the Biwenger API actually enforces. Teams are now delivered as pixel-perfect PNG tables instead of plain text.

* **🤖 Telegram Bot Service**: A new Flask Cloud Run Service (`telegram_bot`) receives webhooks from Telegram and fans out to Cloud Run Jobs — one per command, one per mode. Validated by `X-Telegram-Bot-Api-Secret-Token`; silently ignores any chat that isn't yours.
* **📋 Five Commands, Zero Friction**: `/analizar` (all squads + market), `/myTeam` (just yours), `/mercado` (market only), `/alinear` (auto-lineup), `/help` (command list). Each sends an immediate ACK ("⏳ recibido, procesando…") so you know the request landed, and reports any Cloud Run error back to the chat.
* **🧠 `/alinear` — Lineup Optimizer**: Backtracking search over 12 formations picks the assignment that maximises total SF predict score. Multi-position players are assigned to their most defensive eligible slot first. Reserve slots follow Biwenger's PT/DF/MC/DL positional order. Captain must have a market value strictly below 3 M€ (excluding unknown-price players) — the API rejects anything else.
* **🖼️ PNG Table Images**: Squad and market tables are now rendered as images with `matplotlib` rather than plain-text messages. Columns auto-fit; colours, fonts, and layout are consistent across every report.
* **🔒 Clausulable Data**: Rival squad tables now include two extra columns — whether the player's clause is currently activatable and for how many days the lock runs. Derived from `owner.clauseLockedUntil` in the Biwenger squad endpoint.
* **🚀 CI Levels Up**: `teams_analyzer` gets its own deploy step in the pipeline. Artifact Registry cleanup now uses `roles/artifactregistry.repoAdmin` (previously `writer`, which lacks delete) — the clean-images script finally runs without PERMISSION_DENIED. GH Actions runners bumped; Python libs upgraded.
* **🧹 Dead Code Purge**: Text/CSV formatting paths that predated the PNG switch are removed. No feature flags, no backwards-compatibility shims — just less code.

---

### **v4.2 - Selenium Goes Home (3 May 2026)**

The teams_analyzer trades its browser for a single HTTP call. Selenium and
Analítica Fantasy are out; the Jornada Perfecta private API is in. Around
that swap come a domain-model rollout, a richer Biwenger SDK, lint in CI,
and a long overdue dead-code purge.

* **🛑 Selenium goes home**: The Selenium + Analítica Fantasy path is gone from `teams_analyzer`. Previously ~600 browser actions to load tables, paginate and read cells; now one request to `https://www.jornadaperfecta.com/api/fitness-daily`. Net: a faster, simpler, fragility-free analyzer.
* **🕵️ Token captured with Frida**: New doc in `docs/technical/reverse-engineering/frida-android-intercept.md` walks through how the JP private API was discovered and how the token was extracted from the Android app's JS bundle. If it ever rotates, recovery is < 1 minute and Frida-free.
* **💬 From CSV file to Telegram messages**: The analyzer no longer ships a CSV via `sendDocument`. It now posts a series of formatted text messages (HTML, traffic-light emoji per player) — own squad, market top-N, one per rival manager, splitting if a chunk exceeds the 4096-char limit.
* **🧱 Domain models applied**: `LeagueMessage`, `Participation`, `Clausulazo` and `JusticeEntry` leave the drawer. Consistent `from_csv_row`/`to_csv_row` on every model; the scraper writes models, the web reads them typed. Makes the eventual Firestore migration a one-layer change instead of touching every call site.
* **🏗️ Biwenger SDK levels up**: Public URL constants, helpers for `league_*` / `manager_squad_url`, and `BiwengerClient.get_all_board_messages()` / `get_all_clausulazos()` (the paginators that used to live as standalone helpers in `scraper_job`). Zero URL duplication between packages.
* **🧹 Tech cleanup**: pytz → stdlib `zoneinfo`; `send_telegram_notification` retired (no callers); three obsolete `*_CSV_URL` env vars purged from the workflow, `BUILD.bazel` and `deploy.sh`; broken `web/Makefile` deleted; gunicorn launcher uses the canonical module path instead of a `sys.path` hack.
* **✅ Lint in CI**: new `flake8` + `black --check` job runs before tests, with versions pinned to the lockfile. Pipeline is now `lint → test → deploy`. Documented in `docs/setup/linter.md`.
* **🧪 Tests with less posturing**: audit of the 12 test files → 4 removed (assertions on "the method was called" rather than outcomes), 8 hardened to verify content instead of just the method calls, 9 new ones covering error paths the old suite never touched (auth raises, JP unreachable, JP fetch fails mid-flow, empty squad, price-increment branches).

---

### **v4.1 - The Clausulazo Hunter (25 April 2026)**

The Salseo gets smarter. Clausulazos — those jaw-dropping transfer fees that shake the league — are now a first-class citizen: detected by the scraper, processed with proper logic, and showcased in their own section of the web. A round of refactors and a translation sprint round out the release.

* **🌶️ New "Clausulazos" Section in Salseo**: Cesiones is out, Clausulazos is in. The Salseo page now features a dedicated section to highlight the biggest transfer fees in the league, with a fresh UI to match.
* **🔄 Clausulazos Logic Moves to the Scraper**: Detection and processing of clausulazo messages is extracted from the web and moved into `scraper_job/logic/processing.py`, where it belongs. The web now just displays what the scraper has already classified — cleaner, faster, and properly tested.
* **🧪 New Processing Tests**: The new `logic/processing.py` module comes with a full test suite (`test_processing.py`), ensuring clausulazo detection is reliable across edge cases.
* **🏗️ Web Bazel Refactor**: The web's `BUILD.bazel` is slimmed down significantly. A new `Makefile` and `entrypoint.sh` are introduced to simplify local development and container startup, reducing the cognitive overhead of working with the web module.
* **🌍 Docs Now in English**: All READMEs and documentation across the project have been translated to English, making the codebase more accessible and consistent.

---

### **v4.0 - Welcome, Mr. Bazel (30 September 2025)**

A total re-architecture that transforms the project into a **monorepo** managed by **Bazel**, Google's build system. Was it necessary? Not really. Did we want to push cutting-edge technology and see how far we could take it? Absolutely. This change lays the foundation for a faster, more scalable, and more professional project than ever.

* **🧱 Unified Monorepo**: Goodbye to separate modules! All the code (`core`, `web`, `scraper_job`, `teams_analyzer`) now lives in a single repository. This simplifies dependency management and ensures total consistency across the project.
* **🚀 Ultra-fast Builds and Tests**: **Bazel** is implemented to manage builds, testing, and deployments. Thanks to its advanced cache system, only what has actually changed is rebuilt and retested, drastically reducing wait times.
* **📦 Dependencies: The Best of Both Worlds**: A hybrid dependency system is adopted. For local development and testing, Bazel uses its internal graph (`@pypi//...`) for maximum speed and hermetic builds. For the final Docker image, a more traditional and robust approach is used: packaging `requirements_lock.txt` and running `pip install` on container startup. This gives us the reproducibility of a lock file and the universal compatibility of pip, avoiding complex packaging issues.
* **🐳 Docker Images with Bazel**: Traditional `Dockerfile`s are replaced by `oci_image` rules inside Bazel. Image definitions now live alongside the source code, creating a fully integrated and consistent workflow.
* **🧹 Cleanup and Consolidation**: Redundant config files (`pyproject.toml`, `Dockerfile` in migrated modules) are removed to consolidate `BUILD.bazel` as the single source of truth.
* **🌱 From Project to Platform: The Monorepo Expands**: With the power and scalability of Bazel, the repository is no longer exclusive to Biwenger. The current architecture becomes a **robust, reusable template** for launching new projects of any kind, leveraging all the established infrastructure, dependency management, and GCP deployment. The logical next step: turning this project into a hub for future ideas and experiments.

---

### **v3.2 - The Tireless Verifier (5 September 2025)**

A vital update for project robustness, introducing a complete testing system to guarantee code reliability and the stability of existing features.

  * **🧪 A step further in code quality:** A **solid unit testing system** is implemented using **`pytest`** across all modules (`core`, `scraper_job`, `teams_analyzer`, `web`). This ensures every project component works as expected.
  * **🛡️ Comprehensive coverage:** Tests include validation of the Biwenger client, Google Cloud services, data processing, scraper logic, and web application endpoints.
  * **✅ Improved workflow:** With tests in place, we can introduce new features and refactor code with full confidence, knowing any regression will be caught automatically.
  * **🎉 We finally have tests!** A major milestone for the project, bringing us closer to more professional and sustainable development practices.
    A project without tests... it felt wrong :O, better late than never (even if the tests were AI-assisted)


---

### **v3.1 - The Definitive Sync (3 September 2025)**

An update that consolidates the project architecture and simplifies the development workflow, eliminating the most common configuration errors and laying the groundwork for future expansions.

* **⚙️ Unified Development Environment**: The Python virtual environment is centralised to a single `venv` at the project root. This crucial change resolves dependency conflicts between modules and ensures the linter, formatter, and interpreter all work consistently.
* **📦 Simplified Dependency Management**: By consolidating the `venv`, installation commands are simplified, removing the need to activate and deactivate multiple environments. All dependencies are now installed in one place, improving consistency.
* **✅ Local and Cloud Continuous Integration**: Execution, image building, and deployment processes have been verified and optimised for all modules (`web`, `scraper_job`, `teams_analyzer`), ensuring they work seamlessly in both local (Docker) and Google Cloud Platform environments. (minus teams_analyzer)
* **🔗 Consistent Imports and Code Style**: `core` module imports and code style rules with **Flake8** and **Black** have been validated, ensuring the project maintains its quality and cohesion across new features.

---

### **v3.0 - The Tactical Spy and the Architect (22 August 2025)**

A major update that not only introduces a new analysis tool but also rebuilds the project's foundations to make it more robust and scalable.

* **🚀 New `teams-analyzer` Module**: A new standalone tool for deep tactical analysis of the league, designed to be run locally.
* **🕵️ Advanced Scraping with Selenium**: The analyser extracts performance data and coefficients from specialist sites like "Analítica Fantasy" and "Jornada Perfecta".
* **📊 360º Analysis**: The script evaluates all league squads and free agents on the market, providing a complete view of the competition.
* **📬 Telegram Notifications**: On completion, the script automatically sends the `analisis_biwenger.csv` report to a configured Telegram chat.
* **🏗️ Major Architectural Refactor**: A key milestone! A deep code restructuring creates reusable modules in the `core` directories (for API clients like Biwenger and Google) and `logic` (for data processing). This change drastically reduces code duplication, improves maintainability, and lays the foundation for future project expansions.

---

### **v2.5 - The Time Traveller (18 August 2025)**

A fundamental update that turns the web into a historical archive, allowing smooth and intuitive navigation between different seasons.

* **✈️ Multi-Season Navigation:** The star feature! A dropdown menu in the header lets you select and view data (`Comunicados`, `Salseo`, `Participación`, `Ligas Especiales`) from any past season.
* **💾 Multi-Season Scraper:** The `get_messages.py` script is now season-aware. It generates and updates CSV files with a season suffix (e.g. `comunicados_25-26.csv`), keeping each year's data perfectly isolated and preserved.
* **⚖️ New "Fair Play" Section:** A complete rules page is created with a navigable index, dynamic content (like the Special Leagues list), and an improved layout for reading the rules.
* **🖥️ Improved Admin Panel:** The "VAR (Admin)" section now shows the status of files for the season currently being viewed and warns if any dynamic files have not been updated for more than 7 days.
* **📱 UI/UX Improvements:** Navigation menu display on mobile devices is fixed to prevent text being cut off or overlapping, and dropdown menu positioning issues are resolved.


### **v2.0 - The Definitive Portal (12 August 2025)**

A key re-architecture to make the project more robust, secure, and easy to maintain — laying the foundations for the future.

* **🚀 (Beta) New "Special Leagues" Section:** The most anticipated feature. The web can now read and display data from special competitions directly from a **Google Sheet**, allowing extremely simple manual management and updates.
* **⚙️ Configuration Externalisation:** Both the scraper and the web app now use a `config.py` file to manage their parameters. Sensitive credentials and data are loaded securely from a `.env` file locally or from Secret Manager / environment variables in the cloud.
* **🐛 Stability Fixes:** Bugs related to message categorisation and date sorting are resolved, ensuring data is always processed and displayed correctly.

### **v1.5 - The Intelligent Portal (12 August 2025)**

A massive update focused on data intelligence and feature expansion, making the web faster and more complete.

* **✨ New Message Categorisation:** The script now analyses announcement titles and classifies them automatically as `comunicado`, `dato`, or `cesion`, adding a new column to the CSV.
* **⚡️ Participation Optimisation:** A new file, `participacion.csv`, is generated automatically by the scraper. The web now reads this pre-processed file, making the "Participación" tab load instantly.
* **🌶️ New "Salseo" Section:** A new page is created dedicated to "Curious Facts" (Mr. Lucen) and "Clausulazos", with filters to switch between both categories.
* **📊 Improved Participation Table:** The participation section is completely redesigned to show a detailed breakdown of the number of announcements, facts, and clausulazos per player.
* **📄 Pagination on the Home Page:** A pagination system is implemented on the "Comunicados" section to handle a large volume of messages in an orderly way.
* **🔍 Global Search:** The search bar on the home page and "Salseo" now searches across all messages, not just those visible on the current page.

### **v1.0 - The Automaton (07 August 2025)**

The definitive version (for now)! The project reaches maturity with full automation and a professional architecture.

* **✨ Full Automation!** The data collection script is now a **Cloud Run Job**, scheduled to run automatically every week with **Cloud Scheduler**. No more manual runs!
* **🔒 Maximum Security:** All sensitive credentials (Biwenger, Google Drive) have been moved to **Google Secret Manager**. The code is clean of secrets.
* **🏗️ Decoupled Architecture:** The project is officially split into two parts: the **automated scraper** (the job) and the **web application**, each with its own lifecycle.
* **🐛 Bug Fixes:** Permissions and `gcloud` configuration errors are resolved for a robust deployment.

### **v0.5 - The Portal (06 August 2025)**

The web application evolves from a simple page to a complete portal for the league.

* **🎨 New Design:** A cleaner, more elegant visual theme is implemented, improving readability on all devices.
* **📊 New "Participación" Section:** A page is added showing a ranking of announcements published by each participant, with a sortable table.
* **🏆 New "Palmarés" Section:** A section is created to show the history of winners, podiums, and other curiosities from past seasons, read from a second CSV file.
* **🐛 Data Fixes:** Logic to correctly identify announcement authors is improved and formatting issues in the Palmarés section are resolved.

### **v0.4 - Cloud Connection (05 August 2025)**

A crucial step: we separate the data from the application to make the system more flexible and scalable.

* **☁️ Google Drive Integration:** The Python script is modified to upload the `biwenger_comunicados.csv` file to a Google Drive folder.
* **🌐 Cloud Reading:** The Flask application now reads data directly from a public CSV URL in Google Drive, instead of a local file.
* **🚀 Deployment Preparation:** The web application is containerised with **Docker** and prepared for deployment on **Cloud Run**.

### **v0.3 - The Museum (04 August 2025)**

The first visual interface is born for reading announcements in a friendlier way than a plain CSV.

* **🐍 The Web is Born:** A basic web application is created with **Flask**.
* **🎨 First Interface:** An HTML template is designed with **Tailwind CSS** to display announcements in cards.
* **🔍 Search Functionality:** A JavaScript search bar is added to filter announcements in real time.

### **v0.2 - The Collector (03 August 2025)**

The script evolves into a functional backup tool.

* **💾 CSV Saving:** The script now saves all extracted data (date, title, author, content) to a `biwenger_comunicados.csv` file.
* **🔄 Update Logic:** The script becomes smart: it reads the existing CSV and adds only new announcements, keeping the file always up to date and sorted.
* **🆔 Unique ID:** A hash system is implemented to assign a unique ID to each announcement, preventing duplicates.

### **v0.1 - The Spark (02 August 2025)**

The origin of everything. A single Python script with a clear goal.

* **🔑 Login:** The script can authenticate with Biwenger using local credentials.
* **📊 Basic Extraction:** It connects to the Biwenger internal API to obtain basic league data, such as the name and number of participants.
* **💻 Console Output:** All information is displayed directly in the terminal.
