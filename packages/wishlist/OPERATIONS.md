# wishlist — operations

## Add gifts

From the phone, no Claude session or deploy involved: open `/admin` in Safari (a
normal tab, see the README on why not a web app), tap **Añadir regalo**, take or pick
a photo, fill the name and who it is for, and save. It is on the public list at once.
The same dialog edits a gift; **★ Destacado** stars it as a favourite, first in the public list;
**Ocultar** takes it off the public list without losing
reservations; **Borrar** removes the gift and its photo, and asks twice when someone
reserved it.

Rules the admin enforces: a photo of at most 600 KB after the page has resized it, a
name of at most 120 characters, detail 200, note 400. If a photo is refused, take
another; the page redraws it to 1280 px, so a refusal means the file was not a photo.

D1 is the source of truth for the list. `gifts.json`, `photos/` and
`migrations/0003_seed_gifts.sql` are the first Christmas list, imported once; changing
them does not change the site. After editing `gifts.json` for the repo's own sake, run
`npm run seed` (a test fails if the migration drifts from it).

## A new occasion

One list serves every occasion. In `/admin`, **Ocasión** changes the title, the
subtitle, the look (Navidad, Cumpleaños, Neutro) and the recipients: rename them, or
switch one off, which takes them and their gifts off the public list without deleting
anything. **Ocultar todos** hides every gift at once; then show, one by one, the ones
the new occasion needs. Claims belong to a gift, so a gift kept from the last occasion
keeps its reservation; release it from the table if it should start free.

## Fix a claim

Open `/admin`. **Liberar** deletes the claim, so the gift is free again.
**Marcar comprado** marks a reserved gift bought, for a guest who bought it from
another phone.

## Deploying

`npm run deploy` builds `dist/`, applies the pending D1 migrations to the remote
database (`0001` and `0002` create the tables, `0003` imports the first list and leaves the 18
claims and their ids untouched, `0004` to `0006` add category, favourite and occasion) and uploads the Worker. It is still manual, run from
`master` after a merge; nothing in CI deploys it. Migrations run once each, so a deploy
never reseeds over gifts added from the phone.

## After a deploy

Check the live site, without credentials. `-I` asks for the headers only; `--path-as-is`
stops curl from tidying the path.

```bash
W=https://wishlist.jorgelillo.workers.dev
curl -sI $W/ | grep -iE '^HTTP|content-security|x-frame|nosniff|referrer'   # 200 and the four headers
curl -sI $W/app.css | grep -iE '^HTTP|content-security'                     # 200, frame-ancestors 'none'
curl -sI $W/photos/alien-lamp.jpg | grep -iE '^HTTP|cache-control'          # 200, public, max-age=31536000, immutable
curl -sI $W/fonts/fredoka-latin.woff2 | grep -iE '^HTTP|cache-control'      # 200, the same cache
curl -s  $W/api/list | head -c 80                                           # JSON with the title
curl -sI $W/admin | grep -iE '^HTTP|www-authenticate|cache-control'         # 401, Basic, no-store
for p in /admin/ /admin/api/state; do curl -s -o /dev/null -w "%{http_code} $p\n" $W$p; done   # 401 each
for p in /admin.html /index.html /admin%2Ehtml /%61dmin /%61dmin.html //admin //admin.html /ADMIN '/admin;x' /admin%2F; do
  curl -s --path-as-is -o /dev/null -w "%{http_code} %{size_download} $p\n" $W$p
done   # each 404, 401 or a 3xx; never 200 (a 200 here would be the admin page)
```

Then open `/admin` in the browser with the password (the gifts and the names show) and
the list on a phone (the photos show). What tells a static file from a Worker answer: a
404 with the text "No encontrado." comes from the Worker; a static file has an `ETag`.
In the Cloudflare dashboard, the Worker's request count should grow by about two per
visit to the list, no longer by one per file.

If one of these fails, deploy the commit before again: check it out and `npm run deploy`.
That is safe as long as no migration was added in between, and it is the sure way back,
since it uploads the old `wrangler.toml` with the old files.

The quick way is a rollback to the version that was live, whose id is noted before
deploying:

```bash
deploy/node_modules/.bin/wrangler deployments list     # before `npm run deploy`: note the current version id
deploy/node_modules/.bin/wrangler rollback <version-id> -m "static files: <what failed>"
```

Cloudflare says a version holds the code, the static assets and the bindings, and that
a rollback leaves D1 alone. It does not say that the list of paths the Worker answers
first comes back with it, so run the checks above again after a rollback.

## First deploy on a Mac

```bash
npm --prefix deploy ci
deploy/node_modules/.bin/wrangler login
deploy/node_modules/.bin/wrangler d1 create wishlist   # once; put its id in wrangler.toml
npm run deploy
npm run set-admin
```

`npm run dev` reads the admin credentials from `.dev.vars` (gitignored):
`ADMIN_USER=...` and `ADMIN_PASSWORD=...` on two lines.
