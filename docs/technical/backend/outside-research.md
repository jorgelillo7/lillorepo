# Outside research — what exists that could improve biwenger_tools

A survey of open-source tools, papers and commercial sites for fantasy
football, read in December 2026 against this package's weak spots. Auctions
were lost by small margins, the projection ranked our own players near
chance, and good players were sold in slumps. The question was whether
someone already does better, and what we could adopt. Every claim carries
its link; the open measurements it led to are in
[measurements.md](measurements.md).

## The answer

- **No better Biwenger system was found**, open or commercial, with a published
  evaluation. About 35 of the 141 GitHub repositories matching "biwenger" were
  read (the top by stars and the recently active ones). What exists are
  components and measurements worth borrowing, mostly for the market.
- **Projections have a low ceiling.** In Fantasy Premier League the best paid
  model explains about 15 % of the variance in a player's points, and a
  simulated perfect model explains the same. The one study on our target
  (pre-match SofaScore rating) reaches R² 0.10 against 0.05 for the player's
  season average. Inside one squad, with 11–16 players, a per-round Spearman
  has a sampling error of about ±0.28, so a single round says nothing.
- **The gap is the market**, as this repo had already measured: −38.5 M for us
  against +37 to +45 M for the two leaders.
- **No LLM-based fantasy system** has a credible evaluation. The one LLM use with
  a clear mechanism is turning press-conference news into availability flags.
  It matters only if Jornada Perfecta and Oráculo prove late on injuries.

## Biwenger and its sister games

| Project | What it is | Evidence | What to take |
|---|---|---|---|
| [russeus19/biwenger-moneyball](https://github.com/russeus19/biwenger-moneyball) | Read-only Biwenger decision engine (TypeScript). Projection = P(start) × minutes × points per appearance shrunk toward the position's trimmed mean (k = 4 games), × fixture. A signing is worth best eleven with him − without him, over every formation. Bid ceiling = that gain / λ, the shadow price of the budget (points per million the cash would buy elsewhere at a 1.15 auction premium), plus expected resale. Sales use the same equation reversed | Out of sample on 72 real players and 3–5 rounds: r 0.50–0.62 against 0.41–0.58 for a naive heuristic, MAE 2.1–3.5 against 2.6–3.75. The author says the real sample detects large errors but does not tune; the tuning was on a simulator | The value ceiling; shrinkage toward the position mean by sample size |
| [jorgehidpuy/biwenger-analytics](https://github.com/jorgehidpuy/biwenger-analytics) | Streamlit assistant for a 10-manager Biwenger league (Python). Stage A: gradient boosting on (auction, manager) pairs, rebuilt as of each auction's date, predicts who bids. Overbid: each manager's own overbid distribution shrunk toward the league's with K = 5 bids. P(win with b) = Π over rivals (1 − pᵢ + pᵢ·Fᵢ(b)), each rival capped at what he can raise | Temporal validation on 208 auctions: stage A AUC 0.716 against 0.573 for each manager's bid rate. The 25/50/75 % "win" bids won 30/59/78 % (quantile error 0.077, against 0.112 for flat league margins). Bid probabilities calibrated (14 % → 16 %, 24 % → 24 %, 36 % → 32 %). Half its auctions had a single bidder | The win-probability formula, with a logistic in place of boosting at our ~250 auctions |
| [jesus33lcc/laliga-fantasy-api](https://github.com/jesus33lcc/laliga-fantasy-api) (`docs/analisis/ESTRATEGIA.md`) | LaLiga Fantasy assistant; every signal tested against a random control | 197,041 player-days: yesterday's top-50 risers gain +2.36 % the next day against −0.12 %; a game over 10 points → +1.88 % next day, 1–3 points → −0.45 %; chance of starting adds little to points per game (0.431 against 0.420); last season's points beat this season's pace early (0.40 against 0.33) | The method, re-measured on our `price_snapshots`; another game's price algorithm |
| [orte/MisterGuru](https://github.com/orte/MisterGuru) (`docs/evaluation.md`, `docs/market.md`) | Mister Fantasy assistant, scoring includes SofaScore | MAE ~2.0, Spearman 0.34–0.53 over all players; LightGBM beat the simple model by 1.4 % and picked no better elevens. "The 11 most expensive" scored 188 against its recommended eleven's 187. Bids in 412 purchases: median ×1.04, p75 ×1.16, p90 ×1.41 | Price as a baseline ranker in the ledger; a signing score in one unit |

Read and not worth adopting: miguelmartt/biwenger-agent (fixed multipliers, no
calibration), jonortega20/fantasybot (LaLiga Fantasy; deterministic CLI driven
by an LLM runtime, no results), and other Biwenger wrappers, dashboards and
bots with no evaluation.

Commercial "ideal bid" tools publish no accuracy:
- [Analítica Fantasy "Puja ideal"](https://www.analiticafantasy.com/en/biwenger/puja-ideal) prices the resale path to the next fixture.
- [FútbolFantasy "puja rentable"](https://www.futbolfantasy.com/laliga/noticias/118057-fantasy-analytics-incorpora-la-puja-rentable-con-un-algoritmo-perfeccionado-para-cada-juego) gives no formula.
- [Comuniate's "mercado inteligente"](https://www.comuniate.com/mercado-inteligente/laliga-fantasy) covers LaLiga Fantasy only.
- [Asesorías Fantasy "Tu Puja Ideal"](https://asesoriasfantasy.com/tu-puja-ideal-fantasy/) applies a fixed ±20 % band.
- Biwtools and Biwinner show rivals' cash, which `league-cash` already does.
- [Comuniate's Biwenger market](https://www.comuniate.com/mercado/biwenger) shows each player's share of buys and sales where Biwenger provides it. That would be the cause of a price move, of which the streak is the effect.

Jornada Perfecta's own blog has nothing data-backed. Its market posts are from 2018 and are opinion: [toca vender](https://www.jornadaperfecta.com/blog/mercado-biwenger-bajada-toca-vender/) and [especular](https://www.jornadaperfecta.com/blog/especular-biwenger/). Its Patreon lists cannot be read.

## Projection models

- [FPL Review, "Ultimate Truth"](https://docs.fplreview.com/articles/ultimate-truth/): six real models on 3,730 predictions. The perfect model has RMSE 2.806 and R² 0.146, and the best real model 2.803 and 0.151. "Everybody scores 2.7" has RMSE 3.043.
- [OpenFPL](https://github.com/daniegr/OpenFPL) ([paper](https://arxiv.org/abs/2508.09992)): position-specific ensembles, comparable to FPL Review on seven gameweeks. It beats a last-5 average by 5–34 % RMSE. Its target is FPL points, so retraining it for our scoring is weeks of work for a few percent.
- [SofaScore rating prediction](https://github.com/almeidaota/sofascore-rating-prediction): Série A 2025, 11,977 player-matches. A random forest reaches MAE 0.374 and R² 0.10, against MAE 0.389 and R² 0.05 for the season average. For keepers nothing beats the baseline. A 0.4 rating error is about 2 points on our table, the error our projections already have.
- Form reverts to the season level:
  - [fpl-analyzer](https://github.com/andrewkwon0804-web/fpl-analyzer): last-5 MAE 2.71 against 2.52 for the season average. An eleven picked on form scored 45.6 a week, one picked on season average 53.0.
  - [A lineup-optimizer change](https://github.com/AkshitPareek/fpl-lineup-optimizer/pull/2): points per game shrunk toward last season raised the correlation from 0.24 to 0.31.
- Not applicable:
  - [AIrsenal](https://github.com/alan-turing-institute/AIrsenal), top ~10 %.
  - [open-fpl-solver](https://github.com/solioanalytics/open-fpl-solver), multi-week MIP for FPL's transfers and chips.
  - FPL datasets.

## Betting odds

- [Closing match odds](https://github.com/Marcussi02/epl-xpoints) beat Dixon–Coles by a small, significant margin (RPS 0.1947 against 0.2030).
- [Fed into a points model](https://github.com/jake-thewoz/fpl-stats/pull/256), odds changed accuracy "to the third decimal".
- [Goalscorer markets](https://docs.fplreview.com/articles/massive-data/) carry about 45 % margin and predict no better than models (goals R² 0.112–0.129).
- [The Odds API](https://the-odds-api.com/sports-odds-data/betting-markets.html) has LaLiga player props only from US bookmakers.
- Odds cannot price the SofaScore base, so a paid feed is not worth it. Free [football-data.co.uk](https://www.football-data.co.uk/) closing odds can test `team_outlook`.

## Auctions and selling

- Theory: in a first-price auction with budgets, the bid is min(shaded value, budget), from Che & Gale and [Kotowski, TE 2020](https://onlinelibrary.wiley.com/doi/full/10.3982/TE2982). A bid needs a value in euros, and no rival bids above his cash.
- [Bid shading by win-rate estimation](https://arxiv.org/abs/2009.09259) (Pan et al., 2020): fit P(win | bid) from past outcomes and bid the argmax of P(win) × (value − bid). The answer can be "do not bid".
- The optimizer's curse (Smith & Winkler, Management Science 2006): the option chosen for the highest estimate is overestimated on average. The remedy is shrinkage before choosing.
- Prices keep their direction for days while points revert. A regular starter's slump sells at the bottom, and a player who lost his place does not come back. Price alone cannot tell the two apart.

## LLM and agentic systems

None has a season-long evaluation. [MisterGuru](https://github.com/orte/MisterGuru) traces every figure in an answer back to its tools and extracts availability from pasted news. Multi-agent and self-rewriting projects report figures that do not reconcile, or that were tuned on the season they were scored on. The best-evaluated autonomous fantasy agent is still [Matthews, Ramchurn & Chalkiadakis, AAAI 2012](https://ojs.aaai.org/index.php/AAAI/article/view/8259): Bayesian planning that ranked around the top percentile of about 2.5 million real FPL players.

## What was taken up

Each was measured on this league's own data; the numbers are in
[measurements.md](measurements.md).

- **The win-probability bid**: backtested on 68 auctions, and not shown better than a flat share yet.
- **Fallers split by role**: on a first reading, with lookahead in points a game, fallers with 5.5+ a game held their price far better. The 5.5 line stays until the as-of reading.
- **The selection effect**: undetermined; the players auto-bid bid on score under the squad's baseline, on too thin and confounded a sample to act on.
- **Price momentum on our own prices**: it holds over the whole catalogue; whether it pays on the listings we can buy is still open.
- **`team_outlook` against closing odds**: as good as the bookmakers on 22 games.
