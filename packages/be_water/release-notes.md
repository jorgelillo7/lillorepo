# Be Water — Release Notes

Every drop of progress, documented. 💧

### **v1.16 - The Heart Lets Go of Nothing (24 December 2026)**

* **🔐 A favourite no longer erases your Google link**: tapping a heart could drop it. If yours is gone, link it again from your profile.
* **📷 «Leer esta cara» reads the photo**: the photo of the origin now reaches the reader when you add a water.
* **👆 A double tap keeps the photos**: sending the same water twice no longer replaces the good ones.
* **📅 A date from the future is ignored**, so a misread year no longer keeps newer labels out.

### **v1.15 - No Blind Waits (2 December 2026)**

* **⏳ A loading ring** on a tab that takes a while, so a tap never looks ignored.
* **🌙 The Google sign-in button turns dark** when the site is in dark mode.

### **v1.14 - Read Like the Label (2 December 2026)**

* **🎨 A new look, all of it**: the site now reads like the analysis panel on a bottle: a deep-blue bar, tall narrow figures, and the same frame as the league web.
* **📏 The mineralization scale**: every water shows where its dry residue falls among the four classes, from muy débil to muy fuerte, in the class's own colour.
* **📱 A tab bar on the phone**: Catálogo, De viaje, Comunidad, Mi perfil and Añadir sit at the bottom of the screen, one tap away.
* **🔑 Entrar lives on your profile**: the bar keeps one "Entrar" button, and the nickname form and Google's button are on the profile, where they fit any phone.
* **🧭 Clearer pages**: the composition reads as one list with the source of each value, the community as one ranking, and a mistyped address gets a page of its own that leads back to the catalogue.

### **v1.13 - Sign in With Google, and Waters From Abroad (26 November 2026)**

* **🔑 Google Sign-In is live**: the G button signs you in, and with it the admin, the studio photo and the ficha editor are back.
* **🔒 Your nickname, yours**: link it to your Google account from your profile, and from then on nobody can sign in as you by typing it.
* **🌍 Waters from abroad**: the EU's list of 28 countries is read too. A label it knows fills in country, spring and region, the ficha says "reconocida por Francia · lista UE", and the home gains a "🌍 De fuera" filter.
* **📋 Registry refreshed** (list of 12/11/2026): one Spanish water, Nature Montes de León, is no longer listed.
* **🌙 Dark mode and the sun/moon button**, faster pages, fonts served by the site, and a header that fits every phone.

### **v1.12 - Easier on the Eyes (17 November 2026)**

* **⚡ The first bottles come first**: the photos on screen when the catalogue opens load at once, the top one ahead of everything.
* **👓 Easier to read**: the light grey text is darker, and the blue buttons with white text a shade deeper.
* **📱 Fits a small phone**: at 320 px the header no longer cuts "Entrar" off, and the emoji-only menu still tells a screen reader where each link goes.
* **🔍 A photo viewer that behaves**: the bottle and the label open in a real dialog — Esc, the back gesture or a tap outside closes it, and the bottle opens from the keyboard too.
* **🧘 Calmer**: the bouncing crystal ball while a label is read stays still for anyone who asked their device for less motion.
* **📦 Lighter pages**: the catalogue travels gzipped, and icons stay in the browser until they change.
* **🔐 Tighter session**: the login cookie is bound to this exact site, so everyone signs in once more after this deploy.
* **🔗 Cleaner previews**: a water without a residuo seco no longer shares "residuo seco ? mg/L".

### **v1.11 - Nothing Taken on Trust (11 November 2026)**

Nothing new to look at. A review from outside went through what the app accepts from a browser and what it spends, and tightened both.

* **📸 A photo is promoted only from the app's own upload**: the add form hands back the names of the photos it just uploaded, and the app used to take them as given. It now accepts only the shape the upload step mints, and the copy refuses any other source or destination by itself. Anything else answers 400 before a photo is copied, removed or saved.
* **🎨 The studio photo waits for Google Sign-In**: the paid studio treatment was offered by nickname. It now follows the Google-verified admin, so it is off for everyone until Sign-In is switched on.
* **💶 A daily count on paid calls**: paid Gemini calls are counted per day in Firestore — 20 studio images, 100 label reads — and past the count, or if the count cannot be kept, the paid key is not used. The provider's own quota stays as the outer limit.
* **🔑 The Gemini key travels in a header**, never in the address, and a failed call logs what kind of failure it was, not its text.
* **🖼️ JPEG, PNG and WebP only**: an upload is checked for format and size before a single pixel is decoded. HEIC is refused; iPhones convert on upload.
* **⚡ The catalogue is read once a minute, not once a page**: every public page used to read the whole collection. A write shows at once on the instance that made it, and within a minute elsewhere.
* **🧹 A name made only of punctuation** no longer reaches the database as an empty id.

### **v1.10 - Hard to Delete (30 September 2026)**

Nothing visible. The catalog's database was reviewed against Google's Firestore best practices, alongside `biwenger_tools` (v9.3 has the shared detail).

* **🛡️ Delete protection on**: the Firestore database behind the catalog, the contributors and every analysis can no longer be deleted by mistake — it has to be switched off first. Single documents are still deletable, and there are no backups yet, on purpose.
* **🗂️ One index fewer**: the undo trail's snapshot of the previous water (`water_revisions.previous`) is no longer indexed — it is read whole, never queried. Ids were already safe: slugs and validated nicknames.

### **v1.9 - Locked From the Browser Up (29 September 2026)**

Nothing new on the catalog. Underneath, the same audit that went through the whole repo — `biwenger_tools` v9.2 has the shared detail.

* **💸 Uploads had no real limit**: the upload limiters keyed on a header the client writes, so a fake IP per request skipped them — and every upload calls Gemini, with a fallback to the paid key. They key on the real address now, and the paid project has a daily ceiling (200 text, 50 image requests; the busiest day so far was 23), so abuse is bounded in money whatever the code does.
* **🧱 A Content-Security-Policy**: scripts run only with the page's nonce, Google Sign-In's sources are already allowed for the day it is switched on, and security headers ride along. Checked in headless Chrome: nothing blocked.
* **🪪 Its own account**: be-water runs as `run-be-water` — Firestore, its bucket, its secret, nothing else. The default account lost its Editor role.
* **🖼️ Photos you can view, not list**: the bucket answers a photo's URL but no longer lists its contents (uploads included). EXIF was already stripped; checked.
* **🐍 Underneath**: Python 3.14, faster cold starts, and log lines with a real severity.

### **v1.8 - The Face Nobody Photographed (15 September 2026)**

Two bottles added by hand broke the catalog in ways nothing in it could see. One was Portuguese and its ficha claimed Portugal was a Spanish province *and* a Spanish autonomous community. The other reached `verified = True` with **no origin at all** — no spring, no province, no community — while its seven minerals were read perfectly. Pulling that thread found that the add form takes two photos and reads one, that the two most identifying things on any label had no field, and that the diagnosis written down for the second bottle was wrong.

* **🌍 `country` decides whether Spanish geography applies**: the field existed, defaulted to `"ES"`, and nothing wrote it, read it or offered it. Outside Spain there is no autonomous community to derive and no province list to check a field-shift against, so the region is kept as typed and `community` stays empty. For `ES` nothing changes — the `tramuntana` shift repair has its own test precisely because it had to survive this. The vocabulary is closed (32 countries): free text is what produced the broken ficha. Sitemap, 🗺️ Cartógrafo and a new 🌍 Trotamundos all follow from it.
* **📸 The pretty front photo was uploaded and never read**: both faces now go to the reader, and the composition shot wins every field it declares — it is the one kept as proof. A mineral only the front declared prefills the form but never earns a ✓, because `label_photo_url` is the *other* photo and the tick would point at an image that does not show the value.
* **🗺️ A third photo, offered only when the origin is still missing**: two fichas in 51 need it, so the other 49 never see it. It is read and thrown away — it never reaches storage and never touches `verified_fields`.
* **🪪 The registry number and the bottler, kept at last**: `RGSEAA 27.02231/BA` is an unambiguous key where identity is otherwise matched by fuzzy overlap on a commercial name — the machinery that misses every white label, since those register under the producer. The bottler is the only thing that reveals two supermarket own-brands are the same water. The suffix appears to encode the province; **one bottle is not evidence**, so it is stored and displayed and never used to derive geography.
* **🛠️ `/admin` repairs a ficha**: identity and origin, with province, community and country as **selects** over the lists this repo already carries — free text is what let `province='portugal'` through. A value outside the list is still shown, or the very ficha the page exists to fix would lose it on first render. Every save snapshots first, so `revert_water.py` can undo it. Unreachable until Google Sign-In is configured.
* **🗺️ The curation engine can finally see a broken origin**: it flagged suspicious minerals and never looked at geography, so both broken fichas passed every check it had. Run against the live catalog: 2 of 51 flagged, exactly the two, **no false positives on the other 49**. Both have since been repaired in production, snapshot first.
* **🔬 The OCR was never the bug**: this release nearly shipped a prompt rewrite. Running the real extractor against two photographs of the same bottle settled it — the back panel returns `Badajoz`/`Extremadura`, the stored composition shot returns nothing, same prompt. The origin was simply **not in the frame**. The fix was a third photo, not better wording.
* **⚠️ The refresh alert stopped guessing**: a throttled run announced "probablemente la fuente se ha movido" about a source that answered `200` with a 2 MB PDF minutes later. The script already worked out which failure it was and said so on stderr; the workflow discarded that and substituted the wrong guess. It now forwards the real verdict.

### **v1.7 - Which Label Wins (22 August 2026)**

A 33 cl Peñaclara looked like it came from a different spring. It didn't — same manantial, different bottle — but settling the question meant downloading a photo from the bucket and reading a date off it by eye, because the catalog had nowhere to record **which analysis a composition came from**. Pulling that thread found seven waters carrying numbers no bottle supports, an official registry eight years stale on a URL that had started returning 404, and a ✓ badge with no evidence behind it.

* **📅 The label's analysis date, recorded**: `analysis_date` holds it, normalised to `2025-02` — or `2023` when the label prints only a year, as Font Vella's does. It isn't a mineral: it dates the whole block, so it stays out of the similarity vector. Labels aren't obliged to print it (RD 1798/2010 art. 9.2.b mandates the values, not their date), so **null is a normal state and never outranks a dated analysis**. Twelve of 46 fichas are dated now; four more were read and genuinely print no date at all.
* **⏳ An older label can't quietly win**: saving an older — or undated — analysis over a dated one now names both dates and waits for you to confirm. It doesn't refuse: you may be holding the better bottle. Before this, the add flow had **no verified check at all**; the form simply won.
* **↩️ And a bad edit is reversible**: any save that moves an existing composition snapshots the whole previous document to `water_revisions` first, and `scripts/revert_water.py` puts it back in one write. Deliberately wider than the older-label case — a mistyped value produces the same regret, and `analysis_date` says nothing about it.
* **🧪 Seven waters were carrying invented numbers**: the dataset seeded `agua-de-cuevas` at 68 mg/L dry residue against a real 226, `cabreiroá` at 253 against 174, `peñaclara` at 490 against 649. A label photo had corrected each of them in Firestore and nobody backported the confirmed values. Never reached production — the sync preserves label-backed minerals — but every local run started from fiction. `audit_data --drift` now finds this class on demand; `suspicious_reasons` never could, because the wrong values were internally coherent.
* **🇪🇺 The official registry had moved, and nobody knew**: AESAN retired its whole `/AECOSAN/` tree — the list PDF, the page linking it, even sibling guides all answer 404 — so the snapshot sat on the **September 2018** document while the refresh script died on what looked like a corrupt stream. It was an HTML error page. The source of record is now the list the Commission publishes under Directive 2009/54/EC, dated **16 July 2026**, and coverage of the catalog's own waters went **up**, 27 names to 29, with none lost.
* **🤖 It won't go stale unnoticed again**: `aesan-refresh.yml` runs monthly. Nothing changed → silence. The list changed → a pull request with the diff, and a Telegram message. The generator refused to write → a red run and a Telegram message. That last one is the point: a registry that quietly stops changing looks exactly like one nobody is refreshing.
* **🔍 `lanjaron` was showing a badge it hadn't earned**: four values carried ✓ etiqueta, and the stored "proof" was a byte-identical copy of the display studio shot — not a label at all. The photo reference is gone, so the ficha now correctly refuses sign-off until someone photographs the real thing.
* **🧯 Two traps in the local setup**: `.env` was never read under `bazel run` — `load_dotenv()` searches from the runfiles tree, where a gitignored file cannot be — so every script silently used whatever the shell exported. That is how a key from an unbilled project kept beating the project's own configuration. And the analysis-date backfill fired sixteen OCR calls back to back and read one; it paces itself now, with backoff on overload and `--only` for a single ficha.
* **🗺️ Drawn, finally**: the package README carries an architecture diagram built from the running system rather than from memory — which is how it noticed the photo bucket is in `us-central1` (Storage's free tier only exists in US regions) and the Scheduler in `europe-west1`.

### **v1.6 - Everyone Gets an Answer (16 August 2026)**

`/recomendar` asked where you are, let you pick a region, kept the selection in the URL — and then answered with a login prompt. The search visibly happened and produced nothing. Three different visitors hit three different dead ends, and only one of them ever saw a water. One rule replaces all three: **the region decides the set, identity only decides the order.**

* **🗺️ The region listing is public**: pick Valencia and you get the waters of Valencia, session or no session, favourites or none. The catalogue was already open on the home page and on every `/agua/<id>`; the one page that asks where you are was the one page that refused to say. The login card survives as a call to action *below* the results, where it reads as an offer rather than a toll.
* **🎚️ Según mi perfil / Todas**: with favourites, the listing is ordered by how close each water sits to your mineral profile; `?perfil=0` — the **Todas** toggle — falls back to weakest-first. Two links, no JavaScript. Both orders return **the same waters**, and nothing is truncated: that invariant is the whole point, and it also retires a quiet lie, since nine of the twelve covered communities hold five waters or fewer and the old "top 5" was often the entire region wearing a recommendation's label.
* **🧭 Nearby, for communities too, and always**: bordering provinces used to be a fallback that fired only when a region had *no* waters at all — invisible unless you searched Madrid. It is now offered alongside the region, and it works for communities, which previously got no neighbours at all because the adjacency map only knew provinces. That was half the entries in the selector. The section is *absent*, not empty, for Baleares and Canarias.
* **💧 No water disappears from its own region**: a water with fewer than three comparable minerals used to be dropped from the results entirely. It now sorts last instead. A region's water vanishing from a list that claims to show the region is the bug, not the tidy output.
* **🔍 Findable**: every province and community is in the selector now (Comunidad de Madrid, Región de Murcia and Canarias were missing), and each covered place is in the sitemap with its own title and description — pages Googlebot can finally read, since it crawls anonymously and used to receive the login prompt too.
* **🤖 And what Google sees**: the sitemap advertised 82 `http://` URLs and every one of them answered a 302, because Flask never read the header Cloud Run uses to say how the request really arrived. Fixed at the root — the same fault would have handed Google Sign-In, once activated, an `http` redirect URI it refuses. On top of it: `robots.txt` announces the sitemap, every page declares its canonical URL (so `?perfil=0` no longer competes with the clean one for the same content), fichas publish their composition as structured data with breadcrumbs routed through the province page, and a shared link previews a real bottle. No invented prices or ratings — the catalogue holds none.
* **🏷️ Community filled on save**: a ficha added with a province and no community answered a *Valencia* search and vanished from a *Comunidad Valenciana* one. It is now derived from the province, with a backfill script that reports what it *cannot* resolve as loudly as what it fixed.

### **v1.5 - The Grown-Up Sprint (26 July 2026)**

Be Water shipped four features in seven weeks and left its coverage — and its biggest file — behind. This release pays that debt: no new drops in the catalog, but the code around them is honest now. The composition-photo pipeline, always faked in tests, finally runs for real; the 677-line `app.py` monolith is gone; and every capability has a written contract.

* **🖼️ The photo pipeline is finally tested (the headline)**: `process_image`, `studio_photo` and the watermark stamp were mocked in every test — the actual byte-work (resize, EXIF strip, 1080² canvas, watermark) had no coverage, on code that ships to Telegram daily and had a history of silent studio failures. Now exercised for real with synthetic images: `photos.py` went **34% → 82%**. `recommend_nearby` (the Madrid "no water of its own → borrow from bordering provinces" fallback) got its first tests too — `similarity.py` is now 100%. **be_water/web line coverage is 88.9%** — no longer the catalog's coverage laggard.
* **🧱 The monolith, dismantled**: `web/app.py` held 18 routes and their helpers in 677 lines, and `add_water` alone was 164 — both well past the repo's own `<200/<50` guideline. Split into a `routes/` package (`main`, `add`, `session`, `admin`) mirroring the biwenger web app, with request helpers in `helpers.py`; `add_water` decomposed into a pure, unit-tested `submission.py` (slug, duplicate guards, mineral parsing, the merge rules, verification). `app.py` is now **36 lines**. Zero behaviour change — the 133 route tests passed untouched.
* **📐 Every capability has a spec**: joined the repo-wide `openspec/` adoption — `water-similarity`, `provenance`, `aesan-registry`, `community`, `catalog-sync`, `data-curation` and `photos` each state their contract in `WHEN/THEN` scenarios linked to their tests. Two honest `GAP` markers the specs surfaced (the untested photo pipeline and `recommend_nearby`) are the gaps this release then closed.

---

### **v1.4 - The Provenance Update (24 July 2026)**

The catalog stopped hand-waving about where its numbers come from. Every value on a ficha now says its source, the "verified" flag finally fits waters whose label prints only part of the composition, and a set of admin tools keeps the photos and the data honest.

* **🔎 Every value says where it came from (the headline)**: per-field provenance now shows on each mineral — `✓ etiqueta` (confirmed from a label photo), `fabricante` (published manufacturer data) or `a mano` (community-entered) — plus "registro AESAN" on the location. The blanket "datos sin verificar" warning is gone: a reader now knows the origin of the residuo seco and *why* the water is filed under Cuenca. A one-shot backfill (`backfill_sources`) derived the provenance for all 44 fichas — seed values that still match their source read as *fabricante*, anything a contributor changed reads as *a mano*.
* **✍️ Verification that fits real labels**: Spanish labels rarely print all ~10 values, so the strict "every value label-backed" rule left correctly-photographed waters unverifiable forever. An admin can now **sign a ficha off** after reviewing its label — it freezes (locked against overwrite) while the non-label values keep their honest provenance. Auto-promotion stays for the full-label case.
* **🖼️ Photo audit + repair tool** (`audit_photos`): finds fichas whose main photo never went through the studio treatment (auto-detected — the studio output is an exact 1080² white canvas) or whose composition-label shot is wrong, and repairs them (regenerate studio / re-upload / delete) behind confirmations. The engine is the one the future admin page reuses.
* **🧹 Catalog curation tools** (`audit_data`): duplicate detection (fuzzy name + spring, leaving genuine multi-spring brands like Font Vella alone) and suspicious-value flags (pH out of range, an ion over 3000 mg/L, a dry residue incoherent with the ion sum), with merge / correct repairs.
* **🏅 Achievements, harder and richer**: raised thresholds, three new badges (including Explorador for cataloguing a water outside the official AESAN registry), rebalanced score. The /comunidad mission now lists exactly which AESAN waters remain to catalogue, with a 100%-coverage celebration.
* **🩹 Honest failures**: when Gemini's studio call comes back empty, the log now says *why* (`finishReason`) and the admin sees a note instead of a silent fallback — the bug that quietly swallowed the first studio upload of a new admin. OCR-overloaded copy is honest too, and core retries Gemini on transient 429/503.
* **🔢 Coverage math fixed**: "quedan 119 por fichar" and "ver las 120 pendientes" disagreed by one — the pending list counted registry rows while coverage counted unique names, so a multi-spring brand (Font Vella, Cabreiroá…) drifted the tally. Now counted on the same unit.

### **v1.3 - The Registry Update (19 July 2026)**

Same day as v1.2, because the owner kept testing bottles and every bottle taught the app something. The official Spanish registry went from footnote to backbone, a Lidl bottle exposed that "one brand" can mean two different waters, and the groundwork for Google Sign-In shipped complete — dormant, waiting for one OAuth click.

* **📋 The official registry, working for you (the headline)**: the AESAN list of 160 recognised natural mineral waters now lives in the repo (parsed from the official PDF, refresh script included — a git diff there means Spain recognised new waters). It powers three things: the **mission bar** on /comunidad ("41 de 160 fichadas — quedan 119"), live coverage numbers on /acerca, and **provenance autofill**: photograph a label and spring/province/community complete themselves from official data. The registry carries identity only, never compositions — those still come from labels.
* **🫙 The Naturis lesson**: the owner photographed a Lidl Naturis and the app filed it next to the seeded one — investigation revealed they are *genuinely different waters* (Huerta del Arquillo, Badajoz, 24 mg/L vs Fuente Arquillo, Albacete, 307 mg/L). White labels bottle from several springs; AESAN's own model is one recognition per spring. Now the house convention too: one ficha per (brand, spring), both Naturis disambiguated, and Font Vella renamed «Font Vella — Sacalm» before its Sigüenza twin shows up.
* **🤔 Duplicate guards that ask, not guess**: similar names («Naturis» vs «Naturis (Lidl)») and exact names with a different declared spring (the Font Vella trap) both stop the save and ask — *"¿Es la misma — actualizarla, o es otra — crear nueva?"*. Photo and OCR survive the round-trip; "create anyway" derives a spring-disambiguated id.
* **🛒 White-label badges**: supermarket own brands (Lidl, Dia, Carrefour) wear a discreet cart badge. Investigated and resisted: Mercadona has no white-label water — it sells supplier brands, so Agua de Cortes awaits its own bottle photo.
* **🧾 The form grew sections**: 🪪 Identidad (with the con-gas toggle finally visible), 🧪 Composición de la etiqueta, ➕ Otros valores (opcional) — so a label that declares 8 of 11 values reads as complete, not half-done. Verification semantics untouched.
* **🛡️ Going-public armor**: CSRF tokens on every form (generalised into `core/web/`), per-IP rate limits (the photo one doubles as a Gemini spend cap), 80-char field caps and sane mineral bounds.
* **🔑 Google Sign-In + admin, dormant**: the full flow shipped — GIS button, server-side JWT verification (zero new deps), /admin with users table, contributions and block/ban, admin emails via env. Hidden until `google_client_id` lands in the secret; activation is a 10-minute runbook in `docs/operations.md`. That flip will be **v2.0**.
* **🔎 SEO round**: /comunidad and /acerca joined the sitemap, and shared water links now preview the studio photo (`og:image` + large card). The bottles finally show up on timelines.

### **v1.2 - The Community Update (19 July 2026)**

The catalog grew from 25 to 40 waters, got itself a public leaderboard, and learned to run without supervision. Also: the owner tried to add Font Vella from his phone at 1:49 AM, hit three walls, and all three are gone.

* **🏆 /comunidad (the headline)**: public contributor ranking — score = waters added + label values verified — with all-time and monthly views, plus the full achievements showcase: from 🍼 *Primera gota* to 🗺️ *Manantial andante*, unearned ones included, because seeing what you're missing is half the incentive.
* **🥇 The OCU top-11, complete**: every water from the OCU's quality podium is now in the catalog — white labels included (Hacendado and friends) — each wearing a mention-and-link badge. Strictly *mention and link*: the scores stay on OCU's site, where they belong.
* **💧 40 waters, 20 provinces**: two catalog batches added fifteen waters and the home now says so — live counters for aguas · provincias · verificadas, plus 🫧 badges and a dedicated filter for the sparkling minority (2/40 and proud).
* **📸 Two-photo adds**: the composition label (usually the ugly side of the bottle) feeds the OCR and stays as verification proof; an optional front shot becomes the ficha photo. With a proper full-screen "🔮 Leyendo la etiqueta…" overlay, and the mobile file picker finally offers the gallery (`capture` attribute, you are not missed).
* **🤝 Contributions that land somewhere**: saving an existing unverified water now *updates* it instead of dead-ending — your reviewed values win, existing photos and mentions survive, and seeded waters get adopted by whoever backs them with a label. Font Vella is now `jorgelillo`'s, fair and square.
* **✅ Auto-verified**: when every declared mineral is label-backed, the ficha promotes itself to fully verified and the dataset can never overwrite it. Mixed fichas (labels declare 4 of 10 values — looking at you, Lanjarón) keep their honest per-field checks, now protected field-by-field against the monthly sync.
* **🤖 Monthly autopilot**: `catalog_sync` runs as a Cloud Run Job on a monthly Scheduler tick (day 1, 09:00 Madrid) — reusing the web image, no new infrastructure — and reports to Telegram, including waters the dataset doesn't know about: genuine discoveries or typo'd names, either way a human should look.
* **🧭 Madrid, solved**: pick a province with no local waters and the recommender falls back to its bordering provinces — powered by a full 50-province adjacency map with test-enforced symmetry. Madrid finally gets answers (from Segovia, mostly, as nature intended).
* **🔍 Accent-proof search**: "lanjaron" finds «Lanjarón» — the client-side sibling of v1.1's slug bug, now both extinct.

### **v1.1 - The Camera Update (18 July 2026)**

v1.0 teased it; v1.1 delivers it. The phone camera is now the front door of the catalog: photograph a label anywhere and the app reads it, files it, and — if you're one of the chosen four — turns your supermarket snapshot into a studio product shot. Validated the honest way: the owner added Lanjarón from a checkout queue, and the bugs he found are all fixed in this same release.

* **📸 Photo-first adds (the headline)**: "Leer etiqueta con IA" on `/anadir` — take a label photo from the phone, Gemini extracts the full mineral vector into the form (structured output, comma decimals handled), you review and save. The Aquadeus label came back **13/13 fields correct**. OCR rides the free text tier; failures degrade to the empty form with your photo kept.
* **🍌 Studio photos (admin-gated, the first real money)**: nano banana isolates the bottle upright on pure white and Pillow stamps the brand template — vector droplet + "Be Water · Jorge Lillo" (vector because PIL's fonts silently ate the 💧 emoji, true story). Gated to `BEWATER_ADMINS` since image generation bills prepaid credits (~4 cts/photo, €10 pack ≈ 250 photos, hard-capped by design — 0 credits → 429, overspending is physically impossible). All three photographed bottles went through the studio; every raw label shot is preserved under `originals/` as verification proof.
* **✓ Per-value provenance**: minerals confirmed from a bottle label wear a subtle teal check in the composition table; the legend explains the rest comes from manufacturer data pending verification. Lanjarón shows its mixed truth honestly — 4 label values ✓, five approximations without. "📄 ver etiqueta original" links the proof on every photographed water.
* **👤 Mi perfil de agua**: mark 2-3 favorites and the app words your taste — "tu agua ideal es de mineralización débil · rica en calcio · muy baja en sodio" — computed against the catalog median with a ±30% significance floor, plus the six waters that best match you. The geo-recommender stays as the on-the-road variant.
* **🧭 /acerca**: the project story, the data-source hierarchy (label photos > manufacturer data > AESAN provenance list) and the health disclaimer, linked from the footer and every composition table.
* **🔧 Similarity, de-randomized**: missing label fields counted as zeros and made sparse waters cluster together; distance now runs only over shared fields (min. 3 to compare at all). The "si no la encuentras, prueba…" suggestions stopped feeling like a lottery.
* **🐛 First user-found bug, fixed**: «Lanjarón» slugged to `lanjar-n` (accents!) and dodged the duplicate guard, twinning an existing water. `unidecode` now normalizes slugs; the twin was merged (its photo and label values won) and deleted.
* **💰 Cost telemetry**: `check-gcp-costs.sh` gained a 🍌 section — Gemini billing link + dedicated €1 budget verified, prepaid balance linked (UI-only by Google's design). Session damage: **12 cents**.

Born from a real problem: away from home, if Lanjarón or Solán de Cabras aren't on the shelf, you pick blind — and sometimes Bezoya happens. From a June README to a public URL in 48 hours: an open catalog of Spanish mineral waters that knows which local water matches your taste, wherever you are.

* **💧 The catalog (the headline)**: 25 Spanish waters across 17 provinces in Firestore, each with its full mineral vector (residuo seco, bicarbonates, chlorides, sulfates, Ca/Mg/Na/K, silica, pH) and its provenance (spring + province + community, cross-checked with the AESAN official list). Cards are color-coded by EU mineralization class — sky for *muy débil* (Bezoya territory), teal for *débil*, amber for *fuerte*, rose for Vichy Catalán energy 🫧.
* **📍 "Estoy de viaje" — the geo-recommender**: mark your favorites, pick where you are, and the app ranks the local waters by distance to your mineral profile. Favorites = Lanjarón + Solán in Girona → it suggests Aigua de Ribes, never Vichy — same province, opposite water.
* **🧮 Similarity engine**: weighted log-scale euclidean distance over the mineral vector (TDS ×2, sodium ×1.5 — log because 100 mg means nothing in TDS and everything in sodium). k-NN in memory, no vector DB, no nonsense. Every water page shows "si no la encuentras, prueba…" with its 3 closest siblings.
* **🍼 First label-verified waters**: two real bottle photos (from a supermarket queue!) became data — Aquadeus corrected against its actual label (the seeded approximation was off by 15%) and Valtorre (Toledo, minero-medicinal since 1972) added from scratch. Claude played interim OCR; Gemini takes the job in v1.1.
* **🔁 Idempotent catalog sync**: `catalog_sync` merges the in-repo dataset into Firestore — creates the missing, updates the unverified (preserving user photos and authorship), never touches a bottle-verified water. Summary lands on Telegram via @be_water_app_bot. Ready to become a monthly scheduled job.
* **☁️ Own GCP project, shared machinery**: `be-water-app` project (isolated Firestore free tier, €1 budget alert) deployed from the lillorepo monorepo — same `python_service` Bazel macro, same `core/` SDKs, same CI, keyless cross-project deploy via the shared WIF service account. Zero new dependencies; secrets consolidated into a single JSON version to stay exactly at the Secret Manager free tier (6/6 across the billing account).
* **🎨 Design system from day one**: `DESIGN.md` documents the mineralization tone system, Inter-only typography and the one rule that matters: *if a screenshot would look bad on a timeline, it's not done*.
* **🔎 Ready to be found**: per-page meta + OG tags, robots.txt, dynamic sitemap.xml, semantic markup, mobile-first. Nickname-only login for the friends phase — Google Sign-In queued for the public jump.
