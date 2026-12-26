# Web interfaces and Modern Web Guidance

Every web interface the owner runs is held to Google Chrome's
[Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance):
accessibility, CSS, forms, performance, security, privacy and visual design,
with Baseline browser-support rules for each recommendation.

- **Where it lives:** vendored as a skill in
  [`system/skills/modern-web-guidance/`](../../system/skills/modern-web-guidance/)
  (Apache 2.0, upstream commit in its `UPSTREAM` file). `scripts/install-system.sh`
  installs it into `~/.claude/skills/`, so every repo on the Mac has it.
- **How it is used:** the `web` rule (`system/rules/web.md`). Read the guides from disk; do
  not run the skill's `npx` commands.
- **Updating it:** `bash scripts/sync-web-guidance.sh`, review the diff, PR,
  then `scripts/install-system.sh`.

## Review of 2026-11

Six sites were checked against one checklist built from the guidance: document
basics, names/roles/keyboard, contrast, forms, overlays and tables,
performance, responsive type, dark mode, motion, security, third parties, SEO
and consistency. The method:

- Source read in full or by pattern search.
- Live pages loaded in headless Chromium at 320/390/1440 px, in dark mode and
  with reduced motion.
- Lighthouse run locally, never through an external analyser.
- household from tracked source only, and wishlist `/admin` from source only.

Lighthouse, mobile (performance / accessibility / best practices / SEO):

| Page | Scores | LCP |
|---|---|---|
| jorgelillo7.github.io `/` | 99 / 97 / 100 / 100 | 0.9 s |
| Biwenger `/26-27/` | 92 / 95 / 100 / 82 | 2.7 s |
| Biwenger `/reglamento` | 86 / 94 / 96 / 82 | 3.0 s |
| be_water `/` | 85 / 93 / 100 / 100 | 3.6 s |
| chucknorris_bot `/` | 99 / 84 / 100 / 90 | 1.6 s |
| wishlist `/` | 90 / 94 / 100 / 58 (noindex by design) | 3.5 s |
| La penúltima `/` | 100 / 100 / 100 / 54 (noindex by design) | 0.9 s |

### What to fix first, across sites

Done since the review: Biwenger's escaping, contrast (`text-gray-500`, white text on `#2f855a`) and keyboard (focus ring, `aria-expanded`, the Tabla de Justicia rows and cards as buttons) in #772; wishlist in #771; chucknorris_bot (headers, CSP, title on phones, landmarks, share metadata, red text contrast, focus ring) in #763; jorgelillo7.github.io in that repo's PR #19. The items below still name them for the record.

Ordered by impact per unit of work. S = small, M = medium, L = large.

1. **Biwenger: escape `innerHTML`** (S).
   - `templates/salseo.html` (now `prensa.html`) and `templates/mercado.html`
     interpolated league members' titles and team names unescaped.
   - The nonce CSP stops scripts, so this is markup injection. It was not
     tested with a payload.
   - Reuse `escapeHtml` from `index.html:108-114`, moved to `base.html`.
2. **Security headers** (S each).
   - **chucknorris_bot sends none:** `bot/app.py:21` never calls
     `add_security_headers`.
   - **household Worker:** lacks `frame-ancestors`, `X-Frame-Options` and
     `nosniff` (`deploy/worker.js:6-10`).
3. **chucknorris_bot title is clipped on every phone** (S):
   `clamp(4.5rem, 14vw, 10rem)` in `templates/index.html:75`; lower the floor.
4. **Text compression in the Flask apps through `core/web`** (S). **Done** in #777: gzip (`core/web/compress.py`); brotli left out, it would add a base-image dependency.
   - Biwenger `/26-27/salseo` serves 221 KiB of uncompressed HTML.
   - be_water's home serves 86 KiB.
5. **Stop lazy-loading the LCP image** (S each); add `fetchpriority="high"`.
   - be_water: `_water_card.html:17-20`.
   - wishlist: `list.js:150`.
6. **Contrast pass**, then record the new values in each `DESIGN.md` (S per site).

   | Site | Fails today |
   |---|---|
   | Biwenger | `text-gray-400` 2.4:1 (80 uses); white on the green accent 3.25:1 |
   | be_water | white on `sky-500` 2.77:1; `text-slate-400` 2.45:1 |
   | wishlist | `--muted` 3.5:1 in the light theme |
   | chucknorris_bot | red label text 4.0:1 |

7. **Biwenger keyboard** (M).
   - The hamburger's focus is invisible.
   - No `aria-expanded` or `aria-pressed` anywhere.
   - Clickable `<tr>`, `<div>` and `<img>` should be `<button>`s.
8. **Tailwind build step** for Biwenger and be_water (M, once). **Done**
   (#788, #790), and so is what it unlocked (#791–#794). It was the precondition for:
   - dropping `'unsafe-inline'` and the CDN host from the CSP;
   - dark mode.
9. **YouTube on `/reglamento`** (S): about 880 KiB and third-party cookies,
   loaded eagerly. Use `youtube-nocookie.com` with `loading="lazy"`, or a
   façade.
10. **Labels and accessible names** (S).
    - Biwenger's search and filter inputs use placeholders only.
    - be_water's nickname field has the same problem.
    - be_water's mobile nav has emoji-only names; use `sr-only` instead of
      `hidden`.
11. **Native `<dialog>`** (M) for four hand-built overlays: three in Biwenger,
    one in be_water.
12. **Sharing metadata** (S).
    - chucknorris_bot has no description and no Open Graph.
    - be_water's meta description shows a literal "?" when a water has no
      data (`routes/main.py:99-105`).
    - Biwenger is indexable: decide on `noindex`.
13. **Self-host fonts** (S each): wishlist, chucknorris_bot, then the two
    Tailwind apps. **Done** for Biwenger and be_water: latin woff2 subsets in
    `static/fonts/` with their OFL, preloaded, `font-src 'self'`.
14. **Shared headers in `core/web/headers.py`** (S), **done** in #777: `Permissions-Policy`,
    COOP, and a `__Host-` cookie name.
15. **`color-scheme` declarations everywhere** (S), then `px` → `rem` in
    wishlist and household (S). Dark themes for Biwenger and be_water come
    after item 8 (L).

### Per site, beyond the list

- **jorgelillo7.github.io:** fixed in that repo's README and content round,
  together with the content review.
- **Biwenger web:** fixed in #772 and #773: escaping, contrast,
  keyboard, a hidden `<h1>` per page from its title, `scope` on every column
  header, labels on every search and filter input, the three overlays as
  `<dialog closedby="any">`, the zoomable images as buttons, the YouTube
  façade on `youtube-nocookie.com`, `noindex`, and the Tabla de Justicia
  header wrapping at 320 px. Static files are served immutable under a
  content-versioned URL (`core/web/static.py`, be_water too). Tailwind is
  compiled at build time and the web follows the system's dark mode
  (`DESIGN.md` § Dark mode). Styles run by nonce, without `'unsafe-inline'`.
- **be_water:** fixed in #774: the first card photos eager with
  `fetchpriority`, `text-slate-500` and white text on `sky-700`, mobile nav
  names kept for screen readers, "Entrar" fitting at 320 px, no "?" in the
  meta description, the photo viewer as a `<dialog>` with the bottle as a
  button, `motion-safe:animate-bounce`, card titles as `<h2>` on the
  catalogue, and `aria-pressed` on the filters. Tailwind is compiled at build
  time and the site follows the system's dark mode (`DESIGN.md` § Dark mode).
  Styles run by nonce, without `'unsafe-inline'`.
- **chucknorris_bot:** redesigned in 2026-12 (`packages/chucknorris_bot/DESIGN.md`):
  `<main>` and real headings, `100dvh`, no global reset, an inline SVG sprite
  instead of emoji (`ui-atoms/icons.md`), both faces self-hosted with
  `font-src 'self'`, text pairs at 4.5:1 or more (`visual-design/color.md`),
  a `clamp()` wordmark and `rem` sizes (`visual-design/typography.md`). Still
  script-free.
- **wishlist:** closest to the guidance. Fixed: the first photos load eagerly and
  the first with `fetchpriority="high"`; `--muted` is 4.9:1 on the page; the grid is
  no longer a live region (a hidden status line reads the count); the admin photo
  buttons are `<button>`s; font sizes in `rem`; Fraunces self-hosted, with the CSP
  down to `'self'`; seed photos and the font cached immutable; `HEAD` on uploaded
  photos. `srcset` was dropped: Safari cannot encode WebP from a canvas, where
  the photos are made, and phones already need near the stored size.
  Redesigned in 2026-12 (`packages/wishlist/DESIGN.md`): Fredoka in place of
  Fraunces; the state as a sticker with a word and a glyph, never colour alone,
  and token pairs at 4.5:1 (`visual-design/color.md`); filter rows that scroll
  sideways on a phone with their scrollbar kept and an end fade
  (`ui-atoms/scrollability-affordance-hints.md`); `rem` sizes and a `clamp()`
  title within 2.5× (`visual-design/typography.md`); sentence-case table
  headers in `/admin`. The admin table folds into a card per row under 48rem
  (`ui-atoms/responsive-table.md`: a container query, the header row hidden, labels
  injected, the gift as the row header, the wrapper a named focusable region), after
  a phone review found its actions off screen.
- **household:**
  - `script-src 'unsafe-inline'` where a hash would do;
  - font sizes are in `px`;
  - the passphrase field has no visible label;
  - table headers have no `scope`.
- **interactive_fiction** (reader and 3D draft), reviewed separately after
  its November work. Fixed: restart's armed name, translucent backgrounds in
  the contrast check, focus after a setting redraws the page, focus on the
  heading after a route change, the copy-link status, `og:image:alt` and
  `og:image:type`, `color-scheme`, the root `<title>`, `/assets/*` immutable
  and checked live, a 1280 px width, the first index covers eager, reduced
  motion keeping colour and opacity, the code field's border, `<main>` in a
  scene page, the 3D draft's `<progress>`, indeterminate bar and headers,
  the settings and status sheets as native `<dialog>`s (`dialog.md`), and
  the title picture as a discoverable `<img>` preloaded by the build.
  `font-size-adjust: from-font` was tried and measured in Chrome, with the
  fonts loaded and with them blocked: it moved nothing, since it takes the
  ratio from the face in use, the fallback itself during a swap. It was
  removed. Open items:
  - control borders under 3:1: `tw-link` 2.32, `.button.secondary` 2.57,
    `.credit-links a` 2.15;
  - `:focus-visible` sets `border-radius`, which reshapes elements;
  - a speaker is told apart by colour alone (the author's call);
  - 3D draft: the idle camera sway ignores the effects setting, `px` font
    sizes and `text-align: left`, the sound icon has no background, a drag
    does not clear on `lostpointercapture`, no arrow keys to look around,
    and `script-src` waits for a test of the renderer on Cloudflare.
- **interactive_fiction, the 3D reader as the only reader.** The 2D pages are
  gone, and with them the open items that were theirs (`.button.secondary`,
  `:focus-visible` reshaping). Checked against the guides while the draft
  became the site:
  - `ui-components/dialog.md`: every panel and sheet is a native `<dialog>`
    opened with `showModal()`, named by its heading, closed by a
    `<form method="dialog">` button, with `closedby="any"`, `autofocus` on the
    way out, and the two scroll rules the guide marks mandatory
    (`dialog:modal`, `dialog::backdrop`). No `role`, focus trap or `inert`
    toggling by hand.
  - `ui-behaviors/motion.md`: the flicker, the hotspots' pulse and the
    heartbeat line run only under `prefers-reduced-motion: no-preference`
    (opted in, not cancelled), the sway and the eased turn honour both the
    system setting and "Efectos", which is the control that stops the
    persistent motion; fades keep running.
  - `ui-components/progress.md`: the loading line stays a labelled
    `<progress>`, indeterminate until the host says the file's size.
  - `security/restrict-outbound-connections.md`: the policy keeps
    `default-src 'none'` with every resource type listed, and `form-action`
    and `worker-src` spelt out. It departs from the guide in one place:
    `worker-src` allows `blob:`, because the renderer builds its workers from
    blobs and has no other way to start them; `script-src` gains only
    `'wasm-unsafe-eval'`. Both were removed in turn and the room failed to
    load each time.
  - `accessibility/respect-os-text-scale.md` and the accessibility guide:
    the viewport no longer turns zoom off; only the room ignores a pinch.
  - Fixed from the list above: the sway honours the effects setting, the
    arrow keys look around, a drag ends on `lostpointercapture`, and
    `script-src` was tested with the renderer under the real headers.
  - Still open: `px` font sizes (so the OS text scale is not followed; the
    reader's own text-size setting is), the gold borders under 3:1
    (`tw-link`, `.credit-links a`), the sound icon without a background, a
    speaker told apart by colour alone, and phones held upright, which get a
    screen asking to turn them (WCAG 1.3.4 allows it only where an
    orientation is essential).

## Biwenger web redesign, 2026-12

The Biwenger web was redesigned as a whole (`packages/biwenger_tools/web/DESIGN.md`).
What each guide decided:

| Guide | What it shaped |
|---|---|
| `ui-components/navbar.md` | One `<nav>` and one list at every size; the phone's "Más" and the season list are native popovers that work without script; `aria-current="page"` drives the current-page style; a row of all links where the Popover API is missing. |
| `ui-atoms/icons.md` | An inline SVG sprite referenced with `<use>` instead of emoji: one request-free set, coloured by `currentColor`, hidden from assistive technology, the control carrying the name. |
| `ui-atoms/responsive-table.md` | Real tables with header cells and row headers on a phone; a scrolling wrapper is focusable and named; a wide cup table still folds into a card per row. The rulebook's two tables (clause brackets, Anexo II) have a row header per row, and the Anexo's wrapper is a named, focusable region. |
| `ui-components/tabs.md` | Prensa and Competiciones switch sections with a named `tablist` of `tab` buttons and `tabpanel`s named by their tabs. The initial state is in the HTML (`aria-selected`, `hidden` panels) and the style reads `aria-selected`. `focusgroup` is not Baseline, so one script in `base.html` keeps a roving tabindex: Left, Right, Home and End, selection following focus. No `aria-controls`, as the guide says. A panel that is not shown is `hidden="until-found"`, so find-in-page reaches it, and `beforematch` selects its tab. With scripts off every panel shows under its heading (`@media (scripting: none)`). |
| `ui-components/accordion.md` | The rulebook's chapters are the guide's custom accordion, because each chapter needs its own heading: a button with `aria-expanded` inside the `<h2>`, the content after it, no arrow-key handling. The chevron of a chapter, and of every `.fold` row, sits right before its label. A closed chapter is `hidden="until-found"` with no border or padding of its own, and `beforematch` opens what find-in-page reveals. The rulebook page now uses the redesign's components and tokens throughout; the legacy token names it read are gone. |
| `ui-components/dialog.md` | The rulebook's lightbox is a native modal `<dialog>` with a name, closed by a `<form method="dialog">` button that takes the initial focus, `closedby="any"` with the fallback in `base.html`, and `overscroll-behavior: contain` on the dialog and its backdrop. |
| `visual-design/typography.md`, `improve-text-layout-and-legibility.md` | `rem` sizes, no fixed heights around text, a `clamp()` page title within 2.5×, lines capped near 70 characters, `text-wrap: balance` on headings and `pretty` on message text. |
| `visual-design/color.md` | Token pairs checked for 4.5:1 (3:1 for control edges); state never by colour alone; a `forced-colors` block for marks drawn with backgrounds. |
| `visual-design/browser-ui-theming.md` | `accent-color`, `color-scheme`, `::selection`, native `<select>` and `<input type="search">` styled as fields. |
| `ui-behaviors/cross-document-transitions.md` | A 160 ms cross-fade between pages, only without `prefers-reduced-motion`. |
| `visual-design/visually-stable-font-fallbacks.md` | Read and not applied: `font-size-adjust: from-font` was measured on this repo's sites before and moved nothing (see interactive_fiction above). |

Open after it:

- The popovers fade and rise on open and fade out on close, with `@starting-style`
  and `overlay` (`animate-element-entry-exit.md`); where `display` cannot
  transition (Firefox) they still close at once.
- The calendar's categories read their own soft fill and ink tokens, so dark
  mode gets deep tints with light text (8:1 or more) instead of the palette's
  saturated swaps.

## be_water redesign, 2026-12

be_water was redesigned in the same frame as Biwenger
(`packages/be_water/web/DESIGN.md`). The guides read for it, and what each one
decided:

| Guide | What it shaped |
|---|---|
| `ui-components/navbar.md` | One `<nav>` and one list at every size, `aria-current="page"` as the styling hook, the current page marked by more than colour (a pill and bold on the phone, an underline and bold in the bar), an outline under `forced-colors`. It recommends a popover menu for the narrow layout; the site keeps a bottom tab bar instead, as Biwenger does, because five destinations fit one row of a phone. |
| `ui-atoms/icons.md` | An inline sprite referenced with `<use>` on the same page, so no request and no cross-origin limit; icons `aria-hidden`, the control or the text beside it carrying the name. No emoji, achievements included. |
| `ui-components/breadcrumbs.md` | The ficha's trail as `<nav aria-label="Migas de pan">` with an `<ol>`, the separator generated in CSS with empty alt text, and the current page a link with `aria-current="page"` and a weight change. |
| `ui-components/card.md` | A water tile is a single-destination card: one link round it and no other control inside. |
| `forms/forms.md` | Every field with a `<label>` before it, `<fieldset>` with a `<legend>` as its first child for the groups of the add form, `<search>` round the catalogue's filters, sign-in hints as visible text. |
| `visual-design/color.md` | Token pairs checked for 4.5:1 in both schemes (3:1 for control edges); state never by colour alone (every class has its name beside its colour); `forced-colors` rules for the scale, whose segments are backgrounds. |
| `visual-design/typography.md` | `rem` sizes, unitless line-height, `clamp()` titles with a maximum under 2.5× the minimum, lines capped near 68 characters, no all-caps. |
| `ui-components/dark-mode-toggle.md` | It advises against a persistent toggle for most sites. The button predates the redesign (#795) and was kept as it was: two states, the `<meta name="color-scheme">` override read before first paint. |

Open after it:

- Google's sign-in button takes `filled_black` when the page is dark, pinned or
  the system's, and `outline` otherwise; the theme is set before Google's script
  renders it. Switching scheme on the page re-themes it on the next load.
- The sun/moon button stays in the bar against `dark-mode-toggle.md`'s
  advice, by the owner's choice: Biwenger keeps it there too, so both sites
  work the same way.

## Loading indicator on the navigation, 2026-12

Both Biwenger and be_water: a tapped tab shows an indeterminate ring in place
of its icon while its page loads (`ui-components/spinner.md`), so a cold start
or a Sheets read no longer looks like a tap that did nothing. The page itself
still arrives whole: out-of-order HTML streaming (`performance/out-of-order-html-streaming.md`)
would let the frame render first, but it is not Baseline.

## jorgelillo7.github.io home redesign, 2026-12

The home opens with a launcher of the projects instead of the profile (that
repo's #57, with every measurement and check in its description).

- Contrast measured on the rendered page, 5.7:1 at the lowest (`visual-design/color.md`);
  colours declared for `prefers-color-scheme` and for the pinned look
  (`visual-design/dark-mode.md`).
- Text at 200 % makes the grids drop columns, never widens the page
  (`accessibility/respect-os-text-scale.md`, `css/responsive-design.md`).
- Links say where they go, and targets are 24 px or more
  (`accessibility/accessibility.md`); the one hover lift is off with reduced
  motion (`ui-behaviors/motion.md`).
- 563 to 405 kB; lazy images only below the first screen
  (`performance/optimize-image-priority.md`).
- **Against the guide, on purpose**: cards stay `<li>`, not `<article>`
  (`ui-components/card.md`), because `scripts/site_share_images.py` reads that
  markup.
- Not measured again: the Lighthouse row in the table above is the old home's.

## La penúltima, 2026-12

Source reviewed against the guides, and played by `packages/penultima/scripts/evening.py`
in Chromium at 390 and 320 px. Its Lighthouse row, in the table above, is the start
page only: a table needs a seat.

Done with the review: a focus ring of its own on the chosen drink, which hid it
(`accessibility/accessibility.md`); the pasted link without autocorrection
(`forms/forms.md`); the whole site in the installed app's scope
(`pwa/install-web-app.md`); what is chosen, kept visible in forced colours
(`visual-design/color.md`); `Permissions-Policy` and `Cross-Origin-Opener-Policy`
(`security/security.md`); every module asked for at once with `modulepreload`
(`performance/performance.md`).

Done after it: a refused name, drink, amount or link is said under its field, with
`aria-invalid` and as the field's description, until it is typed again
(`accessibility/accessible-error-announcement.md`); what an amount comes to is read
out when the typing stops (`accessibility/accessibility.md`); "Copiado" goes back to
its first text (`ui-components/copy-button.md`); a `robots.txt`, where the page
itself used to answer.

Open, none of them in the way of using it:

- `security/trusted-types.md`: `web/icons.js` builds SVG with `innerHTML` from
  constants. The `__Host-` prefix would unseat every browser: never in an evening.
- `privacy/privacy.md`: `web/bell.js` reads the user agent, to tell an iPhone or an iPad.

**Against the guides, on purpose** (`packages/penultima/DESIGN.md`): dark only
(`visual-design/dark-mode.md`), and focus returned by code when a sheet closes
(`ui-components/dialog.md`), because the control that opened it has been drawn again.
