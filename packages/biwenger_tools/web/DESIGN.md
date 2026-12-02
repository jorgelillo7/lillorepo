---
name: Lloros League
description: Fantasy football league companion — a matchday app for one private league
colors:
  bg: "#f3f6f3"
  surface: "#ffffff"
  surface-2: "#eef2ee"
  line: "#dfe5e0"
  line-strong: "#7f8c84"
  ink: "#151c18"
  ink-2: "#3f4b44"
  ink-3: "#5d6a62"
  bar: "#14532f"
  brand-fill: "#17603a"
  brand-ink: "#17603a"
  brand-soft: "#e2f1e6"
  gold: "#f6c033"
  gold-ink: "#7a5200"
  gold-soft: "#fcf1cf"
  danger-ink: "#b42318"
  warn-ink: "#8a4b00"
  calendar-liga: green
  calendar-copa: amber
  calendar-h2h: blue
  calendar-mercado: red
  calendar-draft: purple
  calendar-otros: gray
typography:
  display:
    fontFamily: Oswald
    fontWeight: "600–700"
    use: wordmark, page and section titles, scores and big figures
  text:
    fontFamily: Figtree
    fontWeight: "400 / 600 / 700"
    use: everything else
rounded:
  s: 0.375rem
  m: 0.625rem
  l: 0.875rem
---

## Overview

A matchday companion for one private league, read mostly on a phone and often
from the home screen. It should feel like the league's own app, in the family
of its icon: the pitch green of the icon's tile, the gold of its trophy, a
condensed scoreboard face for titles and figures. Data comes first: a page
opens on its title and its numbers, never on a control.

It is still an intranet: dense, direct, nothing to sell. Polish means
consistency (one scale, one set of components, one icon set), not decoration.

## Tokens

Every colour is a CSS custom property with a light and a dark value, defined in
`tailwind.config.js` (`tokens`). Components (`tailwind.input.css`) and Tailwind
utilities of the same name (`text-ink-3`, `bg-surface-2`, `border-line`,
`text-brand`, `bg-brand-fill`, `text-gold-ink`…) read them. A hex colour in a
template or a `<style>` block stays light in dark mode: use a token.

| Token | Light | Dark | Role |
|---|---|---|---|
| `--bg` | `#f3f6f3` | `#0b120e` | Page |
| `--surface` | `#ffffff` | `#131c17` | Cards, sheets, the phone's tab bar |
| `--surface-2` | `#eef2ee` | `#1a2620` | Sunk areas: score boxes, tracks, hovers |
| `--line` | `#dfe5e0` | `#26332b` | Hairlines between rows and around cards |
| `--line-strong` | `#7f8c84` | `#6b7d72` | The edge of a control (3:1 on its surface) |
| `--ink` | `#151c18` | `#edf2ee` | Titles, names, figures |
| `--ink-2` | `#3f4b44` | `#c3cfc7` | Running text, table cells |
| `--ink-3` | `#5d6a62` | `#93a399` | Labels, dates, metadata: the lightest text may be |
| `--bar` / `--on-bar` | `#14532f` / `#fff` | `#0f2a1b` / `#fff` | App bar, `theme-color`, the installed app's splash |
| `--brand-fill` / `--on-brand` | `#17603a` / `#fff` | `#4fcb86` / `#06200f` | Primary button, active marks, meters |
| `--brand-ink` | `#17603a` | `#6fdc9c` | Green text and icons on a surface |
| `--brand-soft` | `#e2f1e6` | `#143222` | Selected rows, the current tab's pill |
| `--gold` / `--on-gold` | `#f6c033` / `#2b1d00` | same | First place only: rank 1, the champion, the current page in the wide bar |
| `--gold-ink` / `--gold-soft` | `#7a5200` / `#fcf1cf` | `#f8d067` / `#3a2e0b` | Gold as text and as a tint |
| `--danger-ink` / `--danger-soft` | `#b42318` / `#fdecea` | `#ff9d92` / `#3a1613` | Errors, cancelled moves, last place |
| `--warn-ink` / `--warn-soft` | `#8a4b00` / `#fdf0d5` | `#f5c069` / `#3a2a0a` | Stale data, rounds in play |

Rules:

- **Green is the brand, gold is first place.** Gold never decorates: it marks a
  winner or a leader, and the current page in the wide bar.
- **Text pairs are checked.** `--ink-3` on `--bg` is 5.1:1; white on `--bar`
  and on `--brand-fill` is over 7:1; `--gold-ink` on `--gold-soft` is 6:1.
  The dark values keep every pair above 4.5:1.
- **State is never colour alone**: a winner is also bold, a cancelled move is
  struck through and labelled, the current page has a pill or an underline.

### Dark mode

The web follows the system setting (`prefers-color-scheme`) until the reader
pins the other scheme with the sun/moon button in the app bar. The button has
two states, as Modern Web Guidance's `dark-mode-toggle` recommends: the
system's scheme and its opposite. Pinning writes `light` or `dark` to
`localStorage` and to `<meta name="color-scheme">` (read back before first
paint by a script right after that meta); choosing the system's own scheme
unpins. Without JS the site follows the system.

The tokens above carry every colour; the config hands them to
`tools/bazel/tailwind_dark_palette.js`, which writes one set per scheme. No
Tailwind palette family is themed here: a `gray-*`, `red-*` or `blue-*`
utility keeps its light value in dark mode, so write a token and no `dark:`
variant. `white` is the one remapped colour (it becomes the card surface), so
`text-white` on a coloured fill goes dark in dark mode: use `--on-brand`,
`--on-bar` or `--on-gold` for text on a fill. A bare `border` takes `--line`.

A `@media (prefers-color-scheme: dark)` block ignores the button; use a token,
or `darkRules` in the config. Photos are dimmed slightly (`brightness(.92)`).

## Typography

Two families, served from `static/fonts/` (latin subsets, variable weight, OFL
beside them), declared in `base.html`:

- **Oswald** (`font-display`, `.font-header`): the wordmark, page and section
  titles, scores and big figures. Weight 600 or 700, never lighter.
- **Figtree** (`font-sans`, the body default): everything else. It is the
  display face of the Android apps, so the web and the apps share a voice.

| Step | Class | Size | Face |
|---|---|---|---|
| Page title | `.page-title` | `clamp(1.75rem, 1.45rem + 1.4vw, 2.5rem)` | Oswald 700 |
| Section title | `.section-title` | 1.375rem | Oswald 600 |
| Big figure | `.stat__value`, `.score__result` | 1.75rem / 1.0625rem | Oswald 600, tabular |
| Item title | `.message__title`, `.row__title` | 1.1875rem / 1rem | Figtree 700 / 600 |
| Body | — | 1rem, line-height 1.5 | Figtree 400 |
| Table, controls | `.table`, `.btn` | 0.9375rem | Figtree |
| Label, metadata | `.stat__label`, `.row__meta` | 0.8125rem | Figtree 600 / 400 |
| Tab bar label | `.nav-item` | 0.6875rem | Figtree 600 |

- Sizes are in `rem`; nothing that holds text has a fixed height.
- **Numbers are tabular** wherever they stack: `.table`, `.num`, scores, stats.
- Labels are sentence case. No all-caps labels, no letter-spaced eyebrows.
- Running text is capped near 70 characters (`.message__body`).
- Dates read `1 dic 2026` (`fecha_corta`; `fmtFecha` in the browser), inside a
  `<time datetime>`; never the stored `01-12-2026 18:30:00`.

## Layout

- A list of messages sits in `.feed` (46rem), so a line of text stays
  readable on a wide screen.
- One column, `.shell`: 66rem wide, 1rem gutters on a phone, 1.5rem from
  48rem. The app bar and the page share it, so their edges line up.
- A page starts with `.page-head`: an optional kicker (the season), the
  `<h1 class="page-title">`, and page actions on the right. `base.html` draws
  it from `{% block title %}`; a page overrides `heading` for a different
  wording (the rulebook's is "Reglamento") or `page_heading` to draw its
  own. A `.page-lede` paragraph may follow as the first thing in the content.
- Sections are `.section` with a `.section-head` (title, then controls).
- Spacing steps: 0.25, 0.5, 0.75, 1, 1.5, 2rem. Sections are 2rem apart, a
  title 0.75rem above its content.

## Icons

One set, in `templates/_icons.html`: an inline sprite (`sprite()`, once per
page in `base.html`) and `{{ icon("name") }}`, which writes
`<svg class="icon"><use href="#i-name"/></svg>`; `icon(name)` does the same in
browser-built markup. 24 px grid, 2 px stroke, `currentColor`, sized in `em`.
They are decorative (`aria-hidden`): the text beside them, or the control's
`sr-only` label, carries the name. **No emoji as icons**: they change per
device and cannot take the theme. A new icon is a new `<symbol>` there.

## Components

All in `tailwind.input.css`, `@layer components`.

### App bar and navigation

One `<nav aria-label="Principal">` with one list, at every size (Modern Web
Guidance, `navbar`):

- **Phone and tablet (under 76rem):** the app bar holds the mark and wordmark,
  the season button and the theme button. The nav is a tab bar fixed to the
  bottom (`env(safe-area-inset-bottom)` kept clear): Tablón, Prensa, Mercado,
  Competiciones and "Más", which opens the remaining links in a native
  `popover`, grouped "Temporada NN-NN" and "La liga". No script: with JS off
  every page is still one or two taps away. A browser without the Popover API
  gets all eight links in one scrolling row.
- **Wide (76rem and up):** the same list sits inline in the app bar; the
  popover list is laid out as part of the row (`display: contents`) and the
  "La liga" label becomes a hairline.
- The current page carries `aria-current="page"`: a soft pill behind the icon
  and bold text in the tab bar, a gold underline and bold text in the wide bar.
- The season button opens a `popover` list of seasons; the season on screen is
  always visible in the bar.

### Card

`.card` is a surface with a hairline and `--radius-l`; `.card--pad` adds the
standard padding. Cards have **no shadow and no hover effect**: only overlays
(sheets, menus, dialogs) cast `--overlay-shadow`. A card groups one thing: a
message, a table, a list. Do not put a card inside a card; use `.rows` or a
hairline.

### Lists and tables

- `.rows` + `.row`: a list of records inside a card (`.row__main` with
  `.row__title` / `.row__meta`, and `.row__value` right-aligned). Clausulazos,
  rankings on a phone, rounds.
- `.table` in a `.table-wrap` (`tabindex="0" role="region"` with a name when
  it can scroll): sentence-case headers, tabular figures, `.is-num` for
  right-aligned numeric columns, `.is-key` for the column the table is sorted
  by, `tr.is-leader` for a gold edge on first place. `.table--tight` for
  seven columns on a phone; `.table--pin-last` keeps the last column (the
  points) in view while a wider table scrolls under it.
- `.rank` is the position badge: `.rank--1` gold, `.rank--out` for a manager
  who left.
- `.score`: home, result box, away; the winner is `.is-winner` (bold). An
  unplayed duel shows `.score__result--pending`.
- `.stats` + `.stat`: figures side by side inside one card, split by
  hairlines (`.stat__label`, `.stat__value`, `.stat__note`). Not one card per
  figure.
- `.meter`: a thin bar for a share of a maximum (width from `data-pct`).

### Controls

- `.btn` (secondary by default), `.btn--primary` (one per view), `.btn--quiet`.
- `.field` for inputs and selects (edge at 3:1); `.search` wraps a field with
  its icon and clear button.
- `.tabs` + `.tab-btn`: underlined tabs that change which section of the page
  shows (Modern Web Guidance, `tabs`). The strip is a named `role="tablist"`
  of `role="tab"` buttons, each with `data-panel`, the id of its
  `role="tabpanel"` (class `.tab-panel`, `aria-labelledby` its tab). The
  server writes `aria-selected` and `hidden="until-found"` on the panels not
  shown, so find-in-page reaches their text and `beforematch` selects their
  tab; the style reads `aria-selected`. A panel carries no border, padding or
  margin of its own, which would show as a strip while it is hidden.
  `setupTabs(list, onSelect)` in `base.html` does the rest: a roving tabindex,
  Left, Right, Home and End, selection following focus. No `aria-controls`,
  and no `tabindex` in the template. With scripts off
  (`@media (scripting: none)`) the strip is left out and every panel shows
  under a `.without-script` heading; `.needs-script` hides a control that
  does nothing there.
- `.segmented`: two or three buttons with `aria-pressed` that change how one
  table is read.
- `.chip` (`--brand`, `--gold`, `--warn`, `--danger`): a state or a count.
- `.fold`: a `<details>` whose summary carries a `.chevron` icon right before
  its label (after a rank or a numeral, when the row starts with one), as
  Modern Web Guidance's `accordion` prefers: a marker at the far edge of a
  wide row is hard to tie to its label.

### States

- `.empty`: icon, `.empty__title`, `.empty__text` saying what is missing and
  when it will appear. Never a lone grey sentence.
- `.alert` (`--error`, `--warn`, `--ok`): icon plus text; errors say what
  failed and that the rest of the page still works.

### Calendar category colours (`/calendario` only)

The calendar page categorises events by keyword match on their title
(`liga`, `copa`, `h2h`, `mercado`, `draft`, else `otros`) and colours them
with a `.cat--*` class: a soft fill and its ink from a token pair, so events
are scannable at a glance. These classes are **only** used for event chips
and the category filter pills on this one page.

### Rulebook (`/reglamento` only)

The rulebook uses the page furniture of every other page (`.page-head`,
`.page-lede`, `.stats`, the `search` macro, `.card`, `.table`, `.link`) and a
few components of its own, under "Rulebook" in `tailwind.input.css`:

- `.chapter` is a card with an `<h2>` that holds a `.chapter__toggle` button
  (`aria-expanded`; `.chapter__mark` for the roman numeral, `.chapter__title`,
  `.chapter__note`, a `.chevron`) and, right after it, the `.chapter__body`.
  This is Modern Web Guidance's custom accordion, used because each chapter
  needs its own heading. A closed body is `hidden="until-found"`, so the
  browser's find-in-page reaches it and opens the chapter; it carries no
  border or padding of its own. Chapter I is open from the server; with
  scripts off all five are.
- `.art` is an article: `.art__head` with the `.art__badge` ("Art. 1.1") and
  the `.art__title`, then `.rule-text` paragraphs capped at 70 characters.
- `.tile` is a hairline box for a figure or a short fact (`--center`,
  `--sunk`, `--step` with a `.step` number, `--key` for the one that matters,
  `--flush` round a table); `.figure` is its big number. Tiles sit inside a
  chapter's card as figures do inside `.stats`: they are not cards.
- `.rule--yes` and `.rule--no` list what is and is not allowed: a check or a
  cross icon in green or red, with "Sí" or "No" for a screen reader.
- `.callout` is a note with an edge: `--danger` for sanctions and
  prohibitions, `--chapter` for a note in the chapter's accent.
- `.index-tile` is a link of the chapter index; `.code` a literal prefix;
  `.video` the play façade; `.lightbox` the dialog that enlarges an annex.

**Chapter accents.** A `.chapter--*` class sets `--ch-ink` and `--ch-soft`
from a token pair, the same pairs as the calendar's categories: I El Draft
purple (`--purple-*`), II Lloros League green (`--brand-*`), III Liga H2H blue
(`--blue-*`), IV Copa Santa Claus gold (`--gold-ink`, `--gold-soft`), V Copa
Castolo red (`--danger-*`). The accent tints the numeral, the article badges,
the step numbers, a `--chapter` callout, a `--key` tile and the edge of the
chapter heading. Running text stays in the neutral inks: the accent says
which chapter this is, it does not highlight content.

## Motion

- Page changes cross-fade (`@view-transition { navigation: auto }`, 160 ms),
  only when the reader has not asked for reduced motion.
- A chevron turns when its row opens. Nothing else moves: no hover lifts, no
  entrance animations.

## Installed app

`theme-color` is `--bar` in each scheme, so the browser bar continues the app
bar; the manifest's `theme_color` and `background_color` are the light `--bar`,
so the splash is the icon on its own green. `static/offline.html` carries the
same bar and tokens by hand (it is a static file with hashed styles): change
it when the bar changes.

## JS Template Conventions

Vanilla JS only — no frameworks. Standardised patterns for consistency across templates:

### `originalHtml` — restore server-rendered content

When an interaction (search, tab switch) replaces Jinja2-rendered content, store the original HTML on `DOMContentLoaded` and restore it on clear:

```js
const originalHtml = {};
document.addEventListener('DOMContentLoaded', () => {
    originalHtml.tab = document.getElementById('container').innerHTML;
});
function clearSearch() {
    container.innerHTML = originalHtml.tab || '';
}
```

Never reconstruct in JS what Jinja2 already rendered correctly.

### Expandable table rows

Add `data-row-idx` to each `<tr>` and use `insertAdjacentElement('afterend', detailTr)` to insert the detail row. Close any previously open detail before opening a new one (avoids multiple open rows at once).

```js
function toggleRowDetail(idx) {
    document.querySelectorAll('[data-detail-row]').forEach(r => r.remove());
    const anchor = document.querySelector(`[data-row-idx="${idx}"]`);
    if (anchor) anchor.insertAdjacentElement('afterend', buildDetailTr());
}
```

On mobile use a `<div id="card-detail-{i}">` toggled with `classList.toggle('hidden')` instead of inserting rows.

### `AbortController` for fetch with timeout

```js
const controller = new AbortController();
const tid = setTimeout(() => controller.abort(), 5000);
const res = await fetch(url, { signal: controller.signal });
clearTimeout(tid);
```

### Passing server data to JS

Use `{{ data | tojson }}` in a `<script>` block at the top of the JS section. Never hardcode data in JS or make an extra fetch if Jinja2 already has the data available.

```html
<script>
const DATA = {{ rows | tojson }};
</script>
```

### Accordion

A set of sections that open and close is `<details class="fold">` when a row
needs no heading of its own (the rounds on Competiciones), and the rulebook's
`.chapter` when it does: a button with `aria-expanded` inside the heading, the
content after it with `hidden="until-found"`, and a `beforematch` listener that
opens what find-in-page reveals. The `.chevron` turns from `[open]` or
`aria-expanded`, not from a class set in script.

## Do's and Don'ts

- **Do:** Open a page with its title and its figures.
- **Do:** Keep information density high — this app needs it.
- **Do:** Use a component class before a string of utilities; add a component
  when a pattern appears twice.
- **Don't:** Add a colour without a token here first.
- **Don't:** Use emoji as icons, or all-caps labels.
- **Don't:** Use a Tailwind palette colour (`text-gray-500`, `bg-red-50`…): it
  does not follow dark mode. `--ink-3` is the lightest text may be.
- **Don't:** Put `text-white` on a coloured fill (see Dark mode).
- **Don't:** Remove the focus outline; `:focus-visible` draws one ring for
  every control.
- **Don't:** Put a league value (a title, an author, a team name) into an
  `innerHTML` template without `escapeHtml()` from `base.html`.
- **Don't:** Add shadows or hover effects to cards.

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
