# Capability: list

A public gift list where each gift is claimed by one person at most, changed only from
the browser that claimed it, and whose claimers' names only the owner sees.

- **Source:** `packages/wishlist/src/app.ts`, `packages/wishlist/src/http.ts`,
  `packages/wishlist/web/` (`failure.js` decides what a failure is called and said), `packages/wishlist/wrangler.toml`, `packages/wishlist/scripts/build.ts`,
  `packages/wishlist/scripts/photo.ts`, `packages/wishlist/src/jpeg.ts`
- **Verified by:** `packages/wishlist/tests/*.test.ts` (Vitest; the Worker runs
  against Node's SQLite with the real migration)

---

### Requirement: The list says it is only a guide

The list page SHALL say, under its title and in sight before any gift, that the gifts
are a guide for whoever has no idea, that another brand or model works as well, and that
only a gift of a character should be that character.

#### Scenario: a guest who finds a similar toy
- **WHEN** a guest opens the list
- **THEN** the header says the list is only a guide, that brand and model need not match, and that a character's gift should keep the character
- *Verifies:* `page.test.ts: the list page says the gifts are only a guide`

### Requirement: A gift is claimed once

Reserving SHALL insert the claim only if the gift has none, in one statement, so two
people pressing at the same time cannot both get it. Only visible gifts on the list
SHALL be accepted, so the address cannot be used to fill the database.

#### Scenario: second claim
- **WHEN** a gift is already reserved and someone else reserves it
- **THEN** the second request gets 409 and the claim is unchanged
- *Verifies:* `worker.test.ts: a gift can be reserved once; a second visitor gets a conflict`

#### Scenario: unknown gift or foreign request
- **WHEN** the gift id is not on the list, the request comes from another origin, or it is not JSON
- **THEN** it is refused and nothing is stored
- *Verifies:* `worker.test.ts: a gift that is not on the list, or a request from another site, is refused`

#### Scenario: the gift goes while the page is open
- **WHEN** a guest reserves a gift the owner has hidden or deleted since the page was opened, or deletes between the Worker's check and its insert
- **THEN** no claim is stored, the page says the gift is no longer on the list, and it reads the list again
- *Verifies:* `worker.test.ts: a gift deleted between the check and the reservation leaves no claim`,
  `failure.test.ts: a gift that left the list says so and asks for the list again; the rest only for who has what`

### Requirement: Enter saves, and an old link still shows gifts

In every sheet with a text field, Enter SHALL save, as the phone keyboard's key does:
«Cancelar» SHALL NOT be a submit button, because Enter presses a form's first one. Each
sheet SHALL have a name for a screen reader. A filter in the address that the list no
longer has SHALL be ignored.

#### Scenario: typing a name and pressing Enter
- **WHEN** a guest types their name and presses Enter
- **THEN** the gift is reserved, as with «Reservar»
- *Verifies:* `page.test.ts: Enter in a sheet's text field saves: its first submit button is never the one that cancels`,
  `page.test.ts: every sheet has a name for a screen reader`

#### Scenario: a link to someone switched off
- **WHEN** the page opens with `?para=` of a recipient no longer on the list
- **THEN** it shows the whole list
- *Verifies:* `match.test.ts: is kept only while the list has that option`

### Requirement: A page that cannot read the list says why

When the list, who has reserved what, or a change cannot be read or saved, the list page
and `/admin` SHALL say so in plain Spanish in their alert, instead of staying empty or
failing silently. The alert SHALL be in the page from the start and only change its text.
A refusal with status 429 is Cloudflare's, the day's free requests being spent (the
Worker never answers 429 itself): the message SHALL say the list has had too many visits
today and when it is back, which is 00:00 UTC in the phone's own time. A missing
connection and a failing server SHALL each have their own message, and a list or
reservations that failed this way SHALL offer a button to try again. A change that was
not saved SHALL say so and SHALL NOT be shown as done. While the list is not loaded the
page SHALL NOT show its filters or «Ningún regalo encaja».

If only the reservations cannot be read, the gifts SHALL still show, but no gift SHALL
look free: the page SHALL say the reservations could not be read, show no state filter,
and give each card a line saying its state is unknown and a disabled reserve button.

#### Scenario: the day's requests are spent
- **WHEN** the list or the reservations answer 429
- **THEN** the page says the list has had too many visits today and that it is back at the hour 00:00 UTC is on the visitor's clock, with no retry button
- *Verifies:* `failure.test.ts: is 00:00 UTC in the phone's own time, said the way Spanish says an hour`,
  `failure.test.ts: a 429 is the day's spent requests: the Worker never answers 429 itself`,
  `failure.test.ts: a spent day says when the list is back, and does not blame the connection`,
  `failure.test.ts: only a list or reservations that can load again offer a retry button`

#### Scenario: no connection or a failing server
- **WHEN** a request gets no answer, or a 5xx
- **THEN** the page tells the two apart and offers to try again
- *Verifies:* `failure.test.ts: no answer at all is no connection`,
  `failure.test.ts: any other refusal is the server not answering well`,
  `failure.test.ts: a lost connection and a failing server are told apart`

#### Scenario: the reservations cannot be read
- **WHEN** the gifts load and the reservations do not
- **THEN** the page says no gift can be reserved for now
- *Verifies:* `failure.test.ts: a gift list that cannot read the reservations says nothing can be reserved`

#### Scenario: a change that was not saved
- **WHEN** a reservation, a purchase or an admin change fails to reach the database
- **THEN** the page says it was not saved
- *Verifies:* `failure.test.ts: a failed save says it was not saved, never that it was`

#### Scenario: the alert and the filters in the page
- **WHEN** the page is first drawn
- **THEN** the alert is already there, rendered and not hidden even when empty, and the filters are hidden until the list loads
- *Verifies:* `page.test.ts: the alert is in the page from the start and not hidden, so a screen reader hears its text change`,
  `page.test.ts: an empty alert takes no room but is still drawn, since a region that appears is not announced like one that changes`,
  `page.test.ts: the filters stay hidden until the list has loaded, so nothing offers to filter nothing`

### Requirement: The list can be searched by a gift's name

The list page SHALL offer a search over the gifts' names next to its filters. It SHALL
ignore case and accents, and match a gift whose name contains every word typed, in any
order. It SHALL narrow the cards and every filter's count together, and live in the
address (`?buscar=`) like the other filters, so a search can be shared as a link.

#### Scenario: what a search finds
- **WHEN** someone types `camion`, or `policia lego`
- **THEN** «Camión de bomberos», and «Lego coche de policía», are found; `lego tren`
  finds neither, and an empty search shows every gift
- *Verifies:* `match.test.ts: ignores case and accents, in both directions`,
  `match.test.ts: every word must appear, in any order`,
  `match.test.ts: an empty search matches everything`

### Requirement: Only the claimer changes a claim

The Worker SHALL give the claiming browser a random token in an HttpOnly, Secure,
SameSite=Strict cookie that outlives Safari's 7-day limit on script storage, and keep
only its hash. Marking bought, undoing a purchase and releasing SHALL need that token,
and a bought gift SHALL NOT be released by its claimer. Undoing a purchase SHALL leave
the gift reserved by the same browser. The list page SHALL ask for confirmation, in a
sheet that shows the gift, before marking bought, undoing a purchase or releasing.

#### Scenario: marking bought
- **WHEN** a browser other than the claimer's marks the gift bought
- **THEN** it gets 403; the claimer's browser succeeds and the time of purchase is stored
- *Verifies:* `worker.test.ts: only the browser that reserved a gift can mark it bought, with the time`

#### Scenario: releasing
- **WHEN** someone releases a gift
- **THEN** only the claimer's browser can, the gift is free again, and a bought gift stays bought
- *Verifies:* `worker.test.ts: only the browser that reserved a gift can release it, and not once bought`

#### Scenario: undoing a purchase
- **WHEN** a gift marked bought by mistake is set back
- **THEN** only the claimer's browser can, and the gift is reserved again with no time of purchase
- *Verifies:* `worker.test.ts: only the browser that marked a gift bought can undo it, and it is reserved again`

#### Scenario: a guest who comes back next year
- **WHEN** a browser that already has the cookie reserves another gift
- **THEN** it gets the same token again with its full life, counted from this reservation
- *Verifies:* `worker.test.ts: every reservation renews the cookie with the same token`

#### Scenario: the cookie
- **WHEN** a gift is reserved for the first time from a browser
- **THEN** the cookie is HttpOnly, Secure, SameSite=Strict, scoped to `/api` and lasts more than 300 days
- *Verifies:* `worker.test.ts: the token cookie is HttpOnly, scoped to the API and outlives Safari's 7 days`

### Requirement: One list serves every occasion

The owner SHALL be able, from `/admin`, to change the current event's title, subtitle
and look (`navidad`, `cumpleanos`, `neutro`), and to rename each recipient or switch it
off. The public list SHALL carry the look and only the active recipients, and SHALL
leave out, and refuse to reserve, the gifts of a switched-off one; `/admin` SHALL keep
showing them. An unknown look, a recipient that is not the event's, an empty name or an
empty title SHALL be refused with nothing changed. The owner SHALL be able to hide, or
show, every gift at once.

Birthdays and the next Christmas reuse the same list rather than a list per event: the
gifts that carry over stay, the ones that do not are hidden, and a recipient whose
occasion it is not is switched off rather than deleted.

#### Scenario: a new occasion
- **WHEN** the owner sets «Cumpleaños de Leo», the birthday look and renames a recipient
- **THEN** the public list carries the new title, subtitle, look and name
- *Verifies:* `gifts.test.ts: renaming it, picking its look and renaming a recipient reach the public list`

#### Scenario: a recipient switched off
- **WHEN** a recipient is switched off
- **THEN** they and their gifts leave the public list, their gifts cannot be reserved,
  and `/admin` still shows them; switched on again, they come back
- *Verifies:* `gifts.test.ts: a switched-off recipient leaves the public list with their gifts, which cannot be reserved`

#### Scenario: bad input
- **WHEN** the look, a recipient, a name or the title is not valid
- **THEN** the request is refused and the public list is unchanged
- *Verifies:* `gifts.test.ts: an unknown look, an unknown recipient or an empty title is refused and changes nothing`

#### Scenario: hide everything, then pick
- **WHEN** the owner hides every gift and then shows one
- **THEN** the public list holds only that one, and showing every gift brings all back
- *Verifies:* `gifts.test.ts: every gift can be hidden at once, then shown one by one`

### Requirement: Names are optional and private

The name SHALL be optional, with spaces collapsed and at most 40 characters. The
public state SHALL carry no names, only whether each claim is the viewer's own.

#### Scenario: public state
- **WHEN** anyone reads the state
- **THEN** each claim has its times and `mine`, and no name
- *Verifies:* `worker.test.ts: the state marks the visitor's own claims and never carries a name`

#### Scenario: the name
- **WHEN** a name is given
- **THEN** it is trimmed, collapsed and cut at 40 characters, and an empty one is stored as none
- *Verifies:* `worker.test.ts: the name is optional, trimmed and cut at the limit`

### Requirement: The owner sees names and fixes claims behind Basic auth

`/admin` and its API SHALL ask for the credentials stored as Worker secrets, compared in
constant time, and stay closed while those are unset. There the owner SHALL see names
and SHALL be able to release any claim, mark any reserved gift bought, or take a bought
gift back to reserved. The admin page SHALL also show the claims grouped by the name each
guest typed (case and spaces ignored, no name as «Sin nombre»), each person with what they
bought and what they only reserved, those who bought more first. Pages SHALL
be served only by their clean paths, and the admin page SHALL be served by the Worker
alone, never as a static file, so no spelling of its path can fetch it around the check.
Because the browser sends Basic credentials without being asked, every write under
`/admin` SHALL be refused unless it names this site as its `Origin` and does not
declare itself cross-site in `Sec-Fetch-Site`. Every response SHALL forbid framing,
and the admin page SHALL NOT be cached.

#### Scenario: no credentials
- **WHEN** `/admin` or its API is requested without the right credentials, or with the secrets unset
- **THEN** the answer is 401 with a Basic challenge and nothing is served
- *Verifies:* `worker.test.ts: asks for credentials, and stays closed while they are unset`

#### Scenario: with credentials
- **WHEN** the owner opens the admin API
- **THEN** the admin page comes from the Worker itself, names are shown, and any claim can be marked bought or released
- *Verifies:* `worker.test.ts: shows the names and can release or mark any claim`

#### Scenario: a purchase marked by mistake
- **WHEN** the owner takes a bought gift off the bought ones
- **THEN** it is reserved again by the same claimer; a gift that was not bought gets 409
- *Verifies:* `worker.test.ts: can take a gift off the bought ones, keeping the reservation`

#### Scenario: who bought what
- **WHEN** the owner opens «Por persona» on the admin page
- **THEN** each guest name is a group with its bought gifts, then its reserved ones, newest first, and a claim with no name falls under «Sin nombre»
- *Verifies:* `people.test.ts: groups by name, ignoring case and spaces, and splits bought from reserved`, `people.test.ts: puts claims with no name under «Sin nombre», newest first, and skips gifts that are gone`, `people.test.ts: whoever bought more comes first`

#### Scenario: forged writes
- **WHEN** an admin write arrives with the right credentials but no `Origin`, a foreign one, or a cross-site `Sec-Fetch-Site`
- **THEN** it gets 403 and nothing changes
- *Verifies:* `worker.test.ts: an admin write must come from this site's own page, whatever credentials the browser sends`

#### Scenario: framing and caching
- **WHEN** any page or API answers
- **THEN** it carries `frame-ancestors 'none'`, `X-Frame-Options: DENY` and `nosniff`, and the admin page is `no-store`
- *Verifies:* `worker.test.ts: every response forbids framing, and the admin page is never cached`

#### Scenario: pages
- **WHEN** a page is requested by its `.html` path or an unknown API path is requested
- **THEN** the answer is 404, while `/admin.webmanifest` is served without credentials so a home-screen shortcut to `/admin` keeps its name, icon and start page
- *Verifies:* `worker.test.ts: serves the list and its files, the admin manifest without credentials, and no page by its .html path`

### Requirement: A visit does not run the Worker for the page's files

The list page, its scripts, styles, font, icons and the seed photos SHALL be static
files, served without running the Worker, so that visits do not spend the free plan's
daily Worker requests. The Worker SHALL
answer, before any file is looked up, `/admin` and everything under it, `/api/*`,
`/photos/u/*` and every `.html` path, and SHALL answer any path that has no file with a
404 that is not cached. A static file SHALL carry the same headers the Worker puts on
its own answers.

#### Scenario: the admin page
- **WHEN** the static files are built
- **THEN** `admin.html` is not among them, and the list is the only page that is
- *Verifies:* `static.test.ts: the admin page is never a static file, and the list is the only page that is`

#### Scenario: what the Worker answers first
- **WHEN** `/admin`, `/admin/…`, `/api/…`, `/photos/u/…` or any `.html` path is requested
- **THEN** the Worker answers it before any file is looked up
- *Verifies:* `static.test.ts: the Worker answers the admin, the API, uploaded photos and every .html path before any file`

#### Scenario: the page's files
- **WHEN** the list page, one of its files or a seed photo is requested
- **THEN** it is served without the Worker
- *Verifies:* `static.test.ts: the list page, its files and the seed photos are served without the Worker`

#### Scenario: headers of a static file
- **WHEN** a static file is served
- **THEN** it carries `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff` and `Referrer-Policy: same-origin`, as the Worker's answers do
- *Verifies:* `static.test.ts: a static file carries the headers the Worker puts on its own answers`

#### Scenario: no file
- **WHEN** a path with no file is requested, a missing photo or another spelling of the admin page among them
- **THEN** the Worker answers 404 with `no-store`
- *Verifies:* `worker.test.ts: a path with no file is a 404 that is never cached`

### Requirement: The list and its photos are safe to publish

The build SHALL refuse a list with a missing title, no gifts, a malformed or repeated
id, a gift without a title, a gift for someone not among the list's recipients, or a
photo that does not exist, and report every problem at once. That list is only the
seed of the first event: its import into D1 is the committed migration
`0003_seed_gifts.sql`, which SHALL equal what `npm run seed` generates from it. Recipients are labels
such as "Hermano mayor", never names, because the site is public. A photo SHALL enter the repo upright, at most 1280 px, and without EXIF, XMP,
IPTC or comments, because phone photos carry where they were taken.

#### Scenario: the list in the repo
- **WHEN** the tests run
- **THEN** `gifts.json` has no problems
- *Verifies:* `build.test.ts: the list in the repo is valid`

#### Scenario: a broken list
- **WHEN** ids repeat or are malformed, a title is missing, a photo is missing, or the list is empty
- **THEN** each problem is reported
- *Verifies:* `build.test.ts: repeated ids, bad ids, missing titles and missing photos are all reported`,
  `build.test.ts: an empty list is refused`

#### Scenario: recipients
- **WHEN** a gift is for an id that is not among the recipients
- **THEN** the build reports it
- *Verifies:* `build.test.ts: a gift for someone not among the recipients is reported`

#### Scenario: the seed
- **WHEN** `gifts.json` changes without `npm run seed`
- **THEN** the tests fail, and quotes in titles are escaped in the generated SQL
- *Verifies:* `seed.test.ts: the committed seed migration is exactly what gifts.json generates`,
  `seed.test.ts: quotes in a title are escaped in the seed`

#### Scenario: photo metadata
- **WHEN** a photo is taken in
- **THEN** its orientation is read to turn it upright, and its metadata segments are dropped while the image is kept
- *Verifies:* `jpeg.test.ts: reads the EXIF orientation, and 1 when there is none`,
  `jpeg.test.ts: drops EXIF, GPS and comments and keeps the image segments`,
  `jpeg.test.ts: refuses what is not a JPEG`
