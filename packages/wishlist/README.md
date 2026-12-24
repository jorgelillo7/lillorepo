# wishlist

A shared gift list for Christmas (Father Christmas and the Three Kings together), and
later for birthdays: a photo of each gift taken in the shop, and anyone with the link
can say "I'll give this one", then mark it bought. Nobody else can buy the same gift
by mistake, and nobody needs an account.

Served at `https://wishlist.jorgelillo.workers.dev`: on Cloudflare's free plan, the list
page and its files as static assets, a Worker for the API and `/admin`, and the gifts,
their photos and the claims in D1, Cloudflare's SQLite. Node, outside Bazel, like `interactive_fiction`. The page text is in Spanish.

## How it works

- **The list (`/`)** is public. Each gift is free, reserved or bought, with the time.
  Reserving asks for an optional name, up to 40 characters. A search by name (any
  case, any accents, every word typed) and filters by recipient, by
  kind of toy and by state sit above the gifts and live in the address
  (`?para=older&tipo=coches&estado=libres&buscar=lego`), so a link can open one child's list. The
  recipient is the first level, a solid segmented control; the kind (six fixed
  categories in `src/gifts.ts`, only those the recipient has gifts of) and the state are
  lighter chips, the state's coloured by state. Each gift's state is a sticker on its
  photo (Reservado, Comprado) and a favourite wears a gold ribbon; the design is in
  [`DESIGN.md`](DESIGN.md).
- **The list lives in D1**, not in the repo: events, their recipients and gifts
  (`/api/list`). `gifts.json` and `photos/` are only the first Christmas list, imported
  once by `migrations/0003_seed_gifts.sql`; editing them changes nothing on the site.
  Each gift belongs to an event, and the one marked current is shown.
- **One list for every occasion.** `/admin` → **Ocasión** sets the title, subtitle and
  look (Navidad, Cumpleaños or Neutro: the header becomes a banner in its colours —
  red with snow, pink-to-purple with confetti, teal with stripes —, the page takes a
  tint, and the accent and icon follow) and
  renames or switches off recipients; a switched-off one leaves the public list with
  their gifts. **Ocultar todos** hides every gift at once, to start an occasion and
  show only what it needs.
- **Recipients are labels, not names** ("Hermano mayor", "Hermano pequeño"), stored per
  event and referenced by each gift.
- **Only the browser that reserved a gift can change it.** It gets a random token in
  an HttpOnly cookie that lasts 400 days. D1 keeps only the token's SHA-256. From
  another phone, the gift shows as reserved by someone else.
- **Names are private.** The public state never carries them. `/admin`, behind Basic
  auth, shows who reserved what and can release or mark any gift, for the guest who
  changed phone or forgot.
- **`/admin` on the home screen.** It has its own manifest (`/admin.webmanifest`),
  so "Add to Home Screen" from `/admin` opens `/admin`. Turn off "Open as Web App":
  in Safari the saved password fills in, and a web app never offers it. The admin
  user is `regalos`, not `jorge`. Safari treats every `*.jorgelillo.workers.dev`
  site as one for autofill, so the user name is what tells the logins apart.
- **Favourites carry a star.** `/admin` stars a gift (**★ Destacado**); starred gifts
  come first under any filter and show "★ Favorito" on the public list, whose header
  says the starred ones are what the children want most.
- **Gifts are added from `/admin`**, on the phone: a name, who it is for, optional
  detail and note (shop, price, model), and a photo from the camera or the library. The
  page redraws the photo through a canvas (1280 px, JPEG) before uploading, which drops
  its EXIF and GPS and keeps the upload small; the Worker then rebuilds it as a plain
  baseline JPEG, cutting any metadata and anything appended after the image, and refuses
  anything else. Each gift can be edited, hidden or deleted; a gift someone reserved
  asks twice before it is deleted.
- **Photos are public**, so none carries where it was taken. Uploaded ones are stored in
  D1 as base64 text (600 KB of JPEG at most, far under D1's 2 MB row limit) and served at
  `/photos/u/<id>.jpg` with an immutable cache; a new photo is a new id. The 18 first
  ones are static files in `photos/`, made by `npm run photo`, which does the same
  strip on a Mac.
- **A visit runs the Worker only for the list itself.** The page, its scripts, styles,
  font, icons and the 18 seed photos are static files, which Cloudflare serves without
  the Worker and does not count. `run_worker_first` in `wrangler.toml` names what the
  Worker answers before any file: `/api/*`, `/admin`, `/admin/*`, `/photos/u/*` and
  every `.html` path; a path with no file reaches it too. So opening the list spends two
  of the account's 100,000 daily Worker requests (`/api/list`, `/api/state`), plus one per
  uploaded photo the device has not kept yet, where it used to spend one per file. When
  the requests run out the page itself still opens, but without the gifts, which come
  from the API, and says so: Cloudflare answers 429 with a plain-text body to every
  `/api/` call until 00:00 UTC, and `web/failure.js` turns that into «Hoy ha entrado
  tanta gente a la lista…» with the hour it is back in the phone's own time. A lost
  connection and a 5xx have their own messages and a button to try again. If only
  `/api/state` fails the gifts show, but no card looks free and none can be reserved.
- **The admin page is not a static file.** A file in `dist/` is public under every
  spelling Cloudflare accepts for its path (`/admin%2Ehtml` is read as `/admin.html`),
  and `run_worker_first` compares the path as sent. So `scripts/build.ts` keeps
  `web/admin.html` out of `dist/` and the Worker carries it as text, served only at
  `/admin` after the credentials. Its script, manifest and icons are static and public,
  as they were: they hold no names and no secret.
- **Headers in two places.** The Worker puts `SECURITY` (`src/http.ts`) on its answers;
  `web/_headers` puts the same on the static files, and the immutable cache on the seed
  photos and the font. A test keeps the two equal. Cloudflare does not apply `_headers`
  to what the Worker answers.
- **Volume.** D1's free plan holds 500 MB per database; a photo is ~150-350 KB as text,
  so the limit is around 1,500 photos, and a photo is read from D1 once per device
  because the browser keeps it. A list of dozens per occasion is nowhere near; thousands
  of photos would be the point to move them to R2, which needs the account to enable it.

Behaviour and its tests: [`openspec/specs/wishlist/list/spec.md`](../../openspec/specs/wishlist/list/spec.md).

## Layout

```text
wishlist/
├── gifts.json            # The first list, the seed behind migrations/0003 (not the live list)
├── photos/               # Its 1280 px JPEGs without metadata, shipped as static assets
├── web/                  # The list page, the admin page, styles and scripts
├── web/_headers          # Headers of the static files: no framing, immutable photos and font
├── web/fonts/            # Fredoka (latin subset) and its OFL licence, served by the site
├── web/icon-*.png        # Home-screen icon and favicon (180, 192, 512 px), generated: see "Icon"
├── web/admin-icon-*.png  # The same gift on green with a golden key, for the /admin shortcut
├── src/app.ts            # Routes, claims, Basic auth, the admin page; src/worker.ts only exports it
├── src/gifts.ts          # The list in D1, and adding, editing, hiding, deleting, photos
├── src/jpeg.ts           # EXIF orientation, metadata stripping, the baseline rebuild; the
│                         #   Worker and scripts/photo.ts share it
├── src/http.ts           # Responses, the same-site check, security headers
├── migrations/           # D1 schema (0001 claims, 0002 gifts, then 0004 category,
│                         #   0005 featured, 0006 occasion) and the one-time import
│                         #   of gifts.json (0003)
├── scripts/build.ts      # Checks the seed and writes dist/, the static files (never admin.html)
├── scripts/seed.ts       # Generates migrations/0003 from gifts.json
├── scripts/photo.ts      # Takes a photo into photos/: resize, upright, no metadata
├── scripts/set-admin.sh  # Sets the /admin credentials as Worker secrets
├── tests/                # Vitest; the Worker runs against Node's SQLite
├── wrangler.toml         # Worker, static files, which paths the Worker answers first, D1 binding
└── deploy/               # Pinned wrangler, kept apart from the test install
```

## Commands

```bash
npm ci                                   # once
npm test && npm run typecheck            # what CI runs
npm run photo -- ~/Downloads/IMG_1234.jpg lego-fire-station   # a static photo (seed list only)
npm run build                            # check the seed, write dist/
npm run seed                             # regenerate migrations/0003 after editing gifts.json
npm run dev                              # local site with a local D1 at http://localhost:8787
npm run deploy                           # migrations + upload
npm run set-admin                        # once: /admin credentials (user "regalos"), password left on the clipboard
```

Day-to-day steps (adding gifts from the phone, a new occasion, fixing a claim) are in
[OPERATIONS.md](OPERATIONS.md).

## Icon

The icons are a glossy gift (red background) and, for `/admin`, the same gift
with a golden key (green background). Both come from the Gemini masters in
`scripts/web_icons/` at the repo root, whose prompts are in `prompts.py` there:
`python3 scripts/generate_web_icons.py wishlist-web` writes
`web/apple-touch-icon.png` (180, iOS), `web/icon-192.png` and `web/icon-512.png`
(the manifest for Android; the 192 is also the favicon), and
`web/admin-touch-icon.png`, `web/admin-icon-192.png`, `web/admin-icon-512.png`.
A phone keeps the icon it saved, so the shortcut has to be added again.

What changed, release by release: [`release-notes.md`](release-notes.md).
