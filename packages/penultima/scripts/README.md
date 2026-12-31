# penultima scripts

Run through `npm run …` (see `../package.json`). CI only typechecks and tests the
package; these run by hand.

| Script | What it does | Runs |
|---|---|---|
| `icon.py` | Draws the home-screen icons into `web/` from the page's own drawings in `web/icons.js`, with Playwright (`npm run icon`) | hand |
| `evening.py` | Plays an evening with three phones in a browser (a pot, two rounds, the bill), on `npm run dev` or, after a deploy, with `--site` on the live page; each run opens one table | hand |
| `hard_photos.py` | Draws photos of invented tickets that are hard to read (faded, creased, curled, dim, tilted…, in eight layouts), reads them with the page's own reader in a browser on `npm run dev`, and counts those read right, warned and wrong in silence; `--seed` draws others, `--only faded,long` some of them, `--out` keeps those not read right. A minute or two for each seed | hand |
| `mishaps.py` | Goes through what goes wrong while a ticket is read or a round is paid: a download that is cut, a file that is no photo, a reader that breaks, a tab the phone closes, an answer that is lost, two people paying at once; `--browser webkit` for Safari's engine; each run opens one table | hand |
