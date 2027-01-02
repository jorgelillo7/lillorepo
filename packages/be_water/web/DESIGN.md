---
name: Be Water
description: Open catalogue of Spanish mineral waters, read like the analysis printed on the bottle
colors:
  bg: "#f3f7fa"
  surface: "#ffffff"
  surface-2: "#e9f0f5"
  line: "#d9e3ea"
  line-strong: "#7d8f9d"
  ink: "#0f2233"
  ink-2: "#3a4d5c"
  ink-3: "#566979"
  bar: "#0b3a66"
  brand: "#0a5a9c"
  fav: "#c0263e"
  class-1-muy-debil: "#1b6aa0"
  class-2-debil: "#0f6e63"
  class-3-fuerte: "#8a5300"
  class-4-muy-fuerte: "#a3362a"
  class-0-desconocida: "#566979"
typography:
  family: Instrument Sans (variable width 75–100, weight 400–700)
  label-face: "700 at width 75%: wordmark, titles, figures"
  text-face: "400 / 600 / 700 at width 100%: everything else"
rounded:
  s: 0.375rem
  m: 0.625rem
  l: 0.875rem
---

## Overview

A catalogue read mostly on a phone, in a shop aisle or at a petrol station:
which of these bottles is mine? Every bottle already answers that on its side,
in a panel of minerals in mg/L under one classification, and the site reads
the same way: a condensed figure, a class, a list of values with where each
came from.

It is the sibling of the Lloros League web (`packages/biwenger_tools/web/DESIGN.md`):
the same frame (a coloured app bar, a tab bar on the phone, tokens with a light
and a dark value, one icon set), with its own colour, face and signature.

## The signature: the mineralization scale

One element carries the identity: the **scale**, four equal segments, one per EU
class (muy débil under 50 mg/L, débil to 500, fuerte to 1500, muy fuerte above),
with a mark where the water's dry residue falls. Its own class's segment is lit
in the class colour; the others stay pale. It is on every tile, on the ficha
(with the class names under it) and on the profile (the class of your
favourites, no mark).

- The position is `scale_position(tds)` in `domain.py`: logarithmic inside a
  segment, never outside its own class. The template macro is `scale()` in
  `_icons.html`; the mark's place travels as `data-left` (no style attribute).
- Nothing else on the page is that loud. Spend no second accent near it.

## Tokens

Every colour is a CSS custom property with a light and a dark value, in
`tailwind.config.js` (`tokens`). Components (`tailwind.input.css`) and the
utilities of the same name (`text-ink-3`, `bg-surface-2`, `border-line`,
`text-brand`…) read them. A hex colour in a template stays light in dark mode:
use a token.

| Token | Light | Dark | Role |
|---|---|---|---|
| `--bg` | `#f3f7fa` | `#08131d` | Page |
| `--surface` / `--surface-2` | `#ffffff` / `#e9f0f5` | `#0f1e2b` / `#162838` | Cards; sunk areas, tracks |
| `--line` / `--line-strong` | `#d9e3ea` / `#7d8f9d` | `#22374a` / `#6a8296` | Hairlines; the edge of a control (3:1) |
| `--ink` / `--ink-2` / `--ink-3` | `#0f2233` / `#3a4d5c` / `#566979` | `#e8f0f6` / `#bccbd7` / `#8ea3b4` | Titles and figures; running text; labels, the lightest text may be |
| `--bar` / `--on-bar` / `--on-bar-2` | `#0b3a66` / `#fff` / `#c5d9ea` | `#0a2742` / `#fff` / `#a9c4dc` | App bar, `theme-color`, the splash |
| `--brand-fill` / `--on-brand` / `--brand-ink` / `--brand-soft` | `#0a5a9c` / `#fff` / `#0a5a9c` / `#e1eef8` | `#5fb0ee` / `#04192b` / `#7cc0f2` / `#12314c` | Primary button, links, meters, the current tab |
| `--fav` / `--fav-soft` | `#c0263e` / `#fbe7ea` | `#ff8b9b` / `#3a1820` | Favourites only |
| `--ok-*`, `--warn-*`, `--danger-*` | | | "✓ etiqueta" and done; "a mano", stale and warnings; errors and blocking |
| `--tN-ink` / `--tN-soft` / `--tN-fill` | | | Mineralization class N (0 unknown, 1–4): text, tint, the lit segment |

The colours come from the icon: the deep blue of its tile is the bar, the pale
bottle the page. The classes are one ordinal ramp, blue to teal to ochre to
rust, light to heavy, so the order reads without the legend.

Rules:

- **A class colour means that class.** Set `data-tone="{{ label | tone }}"` on
  the element and the component reads `--tone-ink`, `--tone-soft` and
  `--tone-fill`; never write a class colour by hand. No safelist needed.
- **Blue is the site, not a class.** Buttons, links and the current tab are
  brand; muy débil is its own, lighter blue.
- **Text pairs are checked.** Every text token is 4.5:1 or more on the surface
  it sits on, in both schemes (`--ink-3` on `--surface-2` is the tightest:
  4.9:1 light, 5.8:1 dark); `--line-strong` is 3.3:1 and 4.2:1 against the card.
- **State is never colour alone**: a pressed filter inverts, the current tab
  has a pill or an underline, a favourite has a filled heart and the word.

### Dark mode

The site follows the system until the reader pins the other scheme with the
sun/moon button in the app bar; it works as Biwenger's (§ Dark mode there).
Only `white` and `slate-*` are still remapped by
`tools/bazel/tailwind_dark_palette.js`; the templates are written in tokens.
Bottle photos are dimmed slightly (`brightness(.9)`). The photo viewer over its
dark backdrop uses fixed colours (`text-[#fff]`) on purpose. Never write a
`prefers-color-scheme` query in a template: it would ignore the button.

## Typography

One family, **Instrument Sans**, served from `static/fonts/` (latin subset,
variable width and weight, OFL beside it). Its width axis is the second voice:

- **The label face**, `font-stretch: 75%` at 700 (`.page-title`, `.section-title`,
  `.readout__value`, `.stat__value`, the wordmark): narrow and tall, like the
  figures on a bottle.
- **The text face**, normal width at 400/600/700: everything else.

| Step | Class | Size |
|---|---|---|
| Page title | `.page-title` | `clamp(2rem, 1.6rem + 1.8vw, 3rem)` |
| The ficha's residue | `.readout--big` | `clamp(3rem, 2.4rem + 2.5vw, 4.25rem)` |
| Section title | `.section-title` | 1.5rem |
| Tile's residue, stat | `.readout__value`, `.stat__value` | 2rem / 1.75rem |
| Body | — | 1rem, line-height 1.5 |
| Label, metadata | `.row__meta`, `.hint` | 0.8125rem |

- Figures are tabular wherever they stack (`.num`, tables, readouts).
- Labels are sentence case. No all-caps, no letter-spaced micro-labels.
- Running text is capped near 68 characters (`.prose-col`, `.page-lede`).

## Layout

- `.shell`, 70rem, 1rem gutters on a phone and 1.5rem from 48rem; the app bar
  and the page share it.
- A page starts with `.page-head`: `<h1 class="page-title">`, an optional
  `.page-lede`, and on the right its controls or figures (the home's three
  stats, the community's period switch).
- Tiles sit in `.waters`, an auto-fill grid of 17rem minimum: one column on a
  phone, three on a wide screen.
- Forms and single cards are `.narrow` (40rem).

## Navigation

One `<nav aria-label="Principal">` with one list (Modern Web Guidance,
`navbar`): Catálogo, De viaje, Comunidad, Mi perfil, and Añadir when signed in.

- **Under 60rem** it is a tab bar fixed to the bottom
  (`env(safe-area-inset-bottom)` kept clear); the app bar holds the mark, the
  theme button and the account button.
- **From 60rem** the same list sits inline in the app bar.
- The current page carries `aria-current="page"`: a soft pill behind its icon
  on the phone, a white underline in the bar.
- **The way in is the profile.** Signed out, the bar shows "Entrar", which
  opens `/perfil#entrar`: the nickname form and Google's button. The bar holds
  no form, because a field and Google's iframe beside the navigation did not
  fit a phone. Signed in, the bar shows the nickname (with a lock when linked
  to Google) as a link to the profile, and signing out is its own icon button
  beside it, so tapping your name never signs you out.
- Administration and "De dónde salen los datos" are in the footer.

## Icons

One set in `templates/_icons.html`: an inline sprite (`sprite()`, once per page)
and `{{ icon("name") }}`. 24 px grid, 2 px stroke, `currentColor`, sized in `em`,
`aria-hidden`: the text beside them or an `sr-only` label carries the name.
**No emoji**, in templates or in data: an achievement names its icon in
`community.ACHIEVEMENTS`. The "✓" of "✓ etiqueta" is a typographic mark, not an
icon, and stays.

## Components

All in `tailwind.input.css`, `@layer components`.

- **Water tile** (`_water_card.html`, `.water`): photo or bottle icon on the
  class tint, name, place, the residue readout, the scale, and chips (class, con
  gas, marca blanca). The whole tile is one link; hover darkens its edge and
  underlines the name. No shadow, no lift. Carries `data-name`, `data-min`,
  `data-gas` and `data-foreign` for the home's filters.
- **Readout** (`.readout`): the residue in the label face and the class colour,
  with "mg/L de residuo seco".
- **Analysis** (`.analysis`): the composition as rows of name, meter (scaled to
  the highest value recorded of that mineral) and value with its source link
  (`.src--label` "✓ etiqueta", `.src--manual` "a mano").
- **Filters** (`.filter`): pill buttons whose pressed state is `aria-pressed`
  (or `aria-current` when they are links); the class filters carry the class
  swatch. A script only flips the attribute.
- **Segmented** (`.segmented`): two links that change how one list is read
  (Histórico / Este mes, Según mi perfil / Todas).
- **Breadcrumbs** (`.breadcrumb`): an `<ol>` in `<nav aria-label="Migas de pan">`,
  separators drawn by CSS with empty alt text, the current page a link with
  `aria-current="page"`.
- **Card** (`.card`), **rows** (`.rows` + `.row`), **table** (`.table` in a
  focusable, named `.table-wrap`), **stats** (`.stats` + `.stat`), **meter**,
  **chip** (`data-tone`, `--brand`, `--fav`, `--warn`, `--danger`), **rank**,
  **fold** (`<details>` with a `.chevron`), **btn** (`--primary`, `--warn`,
  `--quiet`, `--danger`, `--fav` with `aria-pressed`), **field**, **check**,
  **fieldset** with a floated `.legend`.

### States

- `.empty`: icon, `.empty__title`, `.empty__text` saying what is missing and
  what to do. Never a lone grey sentence.
- `.alert` (`--error`, `--warn`, `--ok`): icon plus text. Flash messages use it.
- `.overlay`: the "Leyendo la etiqueta…" screen while a label is read; the icon
  pulses only without reduced motion.
- `not_found.html`: the site's 404, inside the frame.
- `static/offline.html`: the service worker's page with no network. It is a
  static file with hashed styles, so it repeats the bar and the tokens by hand:
  change it when they change, and bump `CACHE` in `sw.js`.

## Motion

Page changes cross-fade (`@view-transition`, 160 ms) without reduced motion. A
chevron turns when its fold opens. Nothing else moves.

## Installed app

`theme-color` is `--bar` in each scheme; the manifest's `theme_color` and
`background_color` are the light `--bar`, so the splash is the icon on its own
blue.

## A value to look at twice

`field--doubt` paints a field the label reader filled but is not sure of in the
warning pair (`--warn-soft`, `--warn-ink`), with "Revísalo" under it, tied by
`aria-describedby`: the colour never says it alone. Typing in it clears both.

## JS conventions

Vanilla JS, as in Biwenger's DESIGN.md. Jinja renders every card once; the
home's script only sets `hidden` and `aria-pressed`. Widths and positions travel
as `data-pct` / `data-left` and a script in `base.html` applies them, because a
`style` attribute would need `'unsafe-inline'`.

## Looking at it

`scripts/be_water_web_fixture.py` runs the site on invented waters (no
Firestore, no bucket); `/fixture/entrar/<nick>` signs in, `admin` is
the admin. `scripts/web_shots.py` screenshots it or, with `--check`, loads every
page at five widths in both schemes and fails on a sideways scroll or a console
error.

## Do's and don'ts

- **Do:** derive colour from the class with `data-tone`.
- **Do:** use a component before a string of utilities; add one when a pattern
  appears twice.
- **Don't:** add a colour without a token here first.
- **Don't:** use emoji, all-caps labels, gradient washes or shadows on cards.
- **Don't:** put `text-white` on a fill; use `--on-brand` or `--on-bar`.
- **Don't:** remove the focus outline; `:focus-visible` draws one ring for all.

## Loading

A tab of the navigation whose page takes a while to answer (a cold start of
the service, a Sheets read) swaps its icon for an indeterminate ring the moment
it is tapped. The ring
is a native `<progress>` with no value (Modern Web Guidance, `spinner`): a
conic trail in `--brand-ink` on `--line`, slower and without the dash under
reduced motion, drawn in system colours under forced colours. A hidden status
line says "Cargando <tab>…" for screen readers. Returning through the
back/forward cache clears it. It shows at once, with no delay: the page being
left runs no timers or delayed animations once its navigation starts.
On the wide bar, where tabs have no icon, a smaller ring in the bar's text
colours sits before the label.
