# wishlist — design

A family gift list opened from a WhatsApp link, mostly by grandparents, aunts and
uncles on a phone. They come with one question: which of these is still free? The
page answers it at a glance, then gets out of the way of one button, **Lo regalo yo**.

## The signature: stickers on the photos

The state of a gift is a sticker on its photo, slightly tilted, as a shop would mark a
box: **Reservado** (yellow, a clock) or **Comprado** (green, a tick), and **Lo has
reservado tú** / **Lo has comprado tú** on the browser that did it. A favourite wears a
gold ribbon, **★ Favorito**, across the top corner. A free gift carries nothing, so the
free ones are the clean photos. The card body only says when, and offers what that
browser can do next.

Stickers and ribbon are drawn by `list.js` (`sticker()`, the `.ribbon` span) outside the
photo's link, so the link's name stays the gift's.

## Tokens

All in `web/app.css`, as custom properties on `:root`, with a dark value under
`prefers-color-scheme: dark`. Navidad is the default; `:root[data-theme="…"]` swaps the
accent, the page tint and the banner for Cumpleaños and Neutro.

| Token | Light | Dark | Role |
|---|---|---|---|
| `--page` | `#f1f5f2` (pine tint; lilac `#f7f3fb`, sea `#eff5f7`) | `#111613` | The page, tinted by the occasion |
| `--card` | `#ffffff` | `#1b211d` | Cards, sheets, the search field |
| `--ink` / `--ink-2` / `--muted` | `#1d211f` / `#4a524d` / `#5c655f` | `#eef2ef` / `#c4ccc6` / `#98a39c` | Titles; text; labels and times |
| `--line` / `--line-strong` | 13 % ink / `#87918b` | 13 % ink / `#6f7a73` | Hairlines; the edge of a control (3:1) |
| `--accent` / `--on-accent` | red `#b3261e`, purple `#6d3fb3`, teal `#1f6f8b` / white | `#ff7b70`, `#c3a6f0`, `#7cc9e3` / near-black | The occasion: the main button, the recipient switch, the free dot, `theme-color` |
| `--reserved`, `--bought` (+ `-soft`) | ochre, green | lighter | The state chips' dots and tints |
| `--gold` / `--on-gold` | `#f2c14e` / `#3b2a00` | same | Favourites only: ribbon, card edge, the count in the switch |

Checked: `--muted` is 5.5:1 on the page; the accent buttons 5.7:1 or more; the stickers
9:1 or more; the gold ribbon 8.2:1; the control edges 3.3:1 light and 3.7:1 dark.

## Type

- **Fredoka** (500–700, latin subset in `web/fonts/` with its OFL): the title, the
  subtitle, section headings, the stickers. Rounded, like the toys on the list.
- **The system face** for everything else: the text loads with the page.

No all-caps labels anywhere, the admin table's headers included.

## Layout

- **The banner** keeps each occasion's pattern (snow, confetti, stripes) and holds the
  occasion's icon, the title, the subtitle and one sentence of instructions. It is kept
  short so the first gifts show on the first screen of a phone.
- **The filters** are a search field and up to three short rows (Para, Tipo, Estado),
  each a row of chips that wraps to a second line when it does not fit, so no chip
  hides behind a sideways scroll. The recipient row is a solid switch in the accent;
  kind and state are lighter chips, the state's with their colour dot. A row with one
  option hides itself.
- **The grid** is two columns on a phone and an auto-fill of 14rem above 40rem. With one
  recipient the card leaves the recipient's name out.
- **/admin** uses the same tokens without the banner: a plain header, a toolbar and a
  table. Each row's state is the list's own sticker; one action leads («Marcar
  comprado» on a reserved gift) and «Borrar» is drawn in `--danger`. Where the table
  does not fit its container (under 48rem, a container query) every row folds into a
  card: photo and name, the sticker, who and when, the lead action full width and the
  rest in a wrapping row, so no action sits off screen.

## Behaviour that the design relies on

- No inline styles: the CSP is `style-src 'self'`. The stickers' glyphs are fixed SVG
  strings in `list.js`; every visitor-typed value goes in with `textContent`.
- `theme-color` follows the occasion's `--accent` (`applyTheme` in `list.js`).
- The page follows the system's light or dark; there is no toggle.
- Nothing moves on its own; nothing lifts on hover.
- Text is sized for older readers: body 17 px, nothing under 13 px, chips 44 px tall and
  buttons 48 px. The page opts into the system's text size (`<meta name="text-scale">`).
- A failure is said in the one alert (`#error`, `role="alert"`) between the banner and the
  filters, in the page's own plain words; it stays in the page and only its text changes,
  and a button to try again sits beside it, never inside it. A list that did not load shows
  no filters and no «Ningún regalo encaja». Gifts whose reservations could not be read show
  «Ahora no se sabe si alguien lo ha reservado.» and a disabled «Lo regalo yo» where a state
  would be, and the Estado row is left out: a clean photo means free only when it was read.
- Marking bought, undoing it and releasing each ask first, in a sheet with the gift's
  photo and two full-width answers; the safe one («No, volver») has the focus.

## Looking at it

`npm run dev` serves the site on a local D1 at http://localhost:8787 (admin credentials
in `.dev.vars`). Reserve and buy from the page, or set another occasion from `/admin`
→ **Ocasión**, to see every state and look.
