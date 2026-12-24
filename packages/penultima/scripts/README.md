# penultima scripts

Run through `npm run …` (see `../package.json`). CI only typechecks and tests the
package; these run by hand.

| Script | What it does | Runs |
|---|---|---|
| `icon.py` | Draws the home-screen icons into `web/` from the page's own drawings in `web/icons.js`, with Playwright (`npm run icon`) | hand |
| `evening.py` | Plays an evening with three phones in a browser (a pot, two rounds, the bill), on `npm run dev` or, after a deploy, with `--site` on the live page; each run opens one table | hand |
