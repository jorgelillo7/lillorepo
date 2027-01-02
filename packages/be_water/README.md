# 💧 be_water

> **Status**: **in production** since 2026-07-18 (`be-water`, GCP project
> `be-water-app`). For operational detail, see:
>
> - **What shipped**: `release-notes.md` (next to this file).
> - **Commands and runbooks** (run, tests, deploy, catalog sync, curation /
>   audit tooling): `OPERATIONS.md` (in this package).
> - **Firestore data model**: `docs/firestore.md` (root) → `be-water-app` section;
>   how it measures up to Google's best practices → "Good practices", same file.
> - **Web design system**: `web/DESIGN.md`.

## La web

| Catálogo | Ficha de un agua |
|---|---|
| [![Catálogo](web/docs/01-home.png)](web/docs/01-home.png) | [![Ficha](web/docs/02-ficha.png)](web/docs/02-ficha.png) |
| **Recomendador** | **Comunidad** |
| [![Recomendador](web/docs/03-recomendador.png)](web/docs/03-recomendador.png) | [![Comunidad](web/docs/04-comunidad.png)](web/docs/04-comunidad.png) |

<sub>Screenshots of the site on invented data: run `scripts/be_water_web_fixture.py`,
then `scripts/web_shots.py` (both docstrings say how).</sub>

A collaborative catalog of Spanish bottled mineral waters, served with Flask on
Cloud Run. Anyone with the link photographs a bottle label and the entry fills
itself in, read by the browser that took the photo; the catalog crosses **mineral profile × origin** to
recommend waters similar to your favorites wherever you are.

## Architecture

```mermaid
graph TD
    USR(("Anyone with<br/>the link"))

    subgraph REPO["lillorepo — reference data lives in git, not in Firestore"]
        SNAP["aesan_snapshot.py<br/>recognised-waters registry"]
    end

    subgraph CI["GitHub Actions"]
        DEP["deploy.yml<br/>on push to master"]
    end

    EU["EU Commission<br/>recognised-waters PDF"]

    subgraph GCP["GCP · be-water-app"]
        RUN["be-water · Cloud Run service<br/>europe-southwest1 · min 0 / max 3"]
        FS[("Firestore · europe-southwest1<br/>waters · water_analyses<br/>users · water_revisions")]
        GCS[("be-water-photos · us-central1<br/>id.jpg · originals/<br/>uploads/ 30-day TTL · reader/")]
        SEC["Secret Manager<br/>be-water-secrets"]
    end

    TG["Telegram<br/>@be_water_app_bot"]

    USR -->|"browse · favourite · photos + what the browser read"| RUN
    GCS -->|"label reader's files, once per browser"| USR
    RUN -->|"reads + writes"| FS
    RUN -->|"photos + label proof"| GCS
    SNAP -->|"compiled into the image"| RUN
    SEC --> RUN
    RUN -->|"one notice per saved water"| TG
    DEP -->|"image"| RUN
    EU -->|"refreshed by hand · refresh_aesan_snapshot.py"| SNAP
```

Two things the picture is meant to make obvious:

- **Reference data is in git, runtime data is in Firestore.** The registry
  (`aesan_snapshot.py`) ships inside the image; the catalog — every water and
  what contributors photographed — lives in Firestore. That is why a registry refresh
  arrives as a pull request you review, and why its `git diff` *is* the news.
- **Nothing overwrites a verified ficha.** The add flow refuses to, and it
  snapshots the previous document to
  `water_revisions` before it changes a composition
  (`scripts/revert_water.py` puts it back).

## Main pieces (under `web/`)

- **App** (`app.py` factory + `routes/`) — catalog, water page, favorites, /comunidad (ranking +
  achievements), recommender, photo add flow, /acerca, /admin (for admins signed in with Google).
- **Data** — `domain.py` (`Water`, with **per-field provenance** in `sources`
  and `verified_fields`), `repository.py` (Firestore), `aesan_snapshot.py` +
  `eu_snapshot.py` (the EU list of recognised waters: Spain, and the rest),
  `aesan.py` (lookups), `notifications.py` (a Telegram notice per save).
- **Photos and labels** — `photos.py` (GCS, watermark), `static/label/` (reads
  the label and cuts the bottle out, in the browser), `label_reading.py` (what
  the browser read → form fields).
- **Reusable engines** (`data_audit` is also reused by `/admin`): `provenance.py` (derives each
  value's source), `photo_audit.py` (photo diagnosis/repair), `data_audit.py`
  (verification sign-off, duplicates, suspicious values), `similarity.py`.
- **Installable app** — `base.html` links `/manifest.webmanifest` and registers
  `/sw.js` (`static/sw.js`), whose only job is `static/offline.html` when there
  is no network; it caches nothing else. Android: Chrome → "Instalar app";
  iPhone: Safari → Compartir → "Añadir a pantalla de inicio". The icons in
  `static/` (a glossy water bottle on blue, also the tab's favicon) come from
  `python3 scripts/generate_web_icons.py be-water-web`, which cuts them from the
  Gemini master in `scripts/web_icons/`.

## Data trust model

Every number on a ficha says where it came from, and a number nobody can
stand behind is not shown at all: a water nobody has photographed yet has no
composition, and says so. The point is that a reader can tell a photographed
label from a figure somebody typed.

```mermaid
graph LR
    LBL["📸 Label photo<br/><i>a contributor's bottle</i>"] -->|read in the browser + human review| V["verified_fields<br/><b>✓ etiqueta</b>"]
    TYPED["✍️ Submitted in the form"] -->|no label behind it| H["sources<br/><b>a mano</b>"]
    REG["aesan_snapshot.py<br/><i>state register</i>"] -->|name + spring + province only| A["sources<br/><b>AESAN</b>"]

    V --> DOC["waters/{id}"]
    H --> DOC
    A --> DOC

    style V fill:#ccfbf1,stroke:#0d9488
    style H fill:#fef3c7,stroke:#d97706
    style A fill:#e0f2fe,stroke:#0284c7
```

| Source | Means | Who can produce it | Trust |
|---|---|---|---|
| **`label`** → ✓ etiqueta | Read off a photographed label, kept as proof | Any contributor with a bottle | Highest — the legal source |
| **`manual`** → a mano | The contributor submitted it and no label backs it | Any contributor | Low: nothing can cross-check it |
| **`aesan`** | Identity cross-checked against the state register | Automatic on save | Authoritative — **for identity only** |

Two rules that fall out of the table and are easy to get wrong:

- **AESAN never supplies a composition.** The register carries name, spring and
  province and nothing else. Every mineral comes from a label or a contributor.
- **No source is ever guessed.** `manual` is a claim about a person, so a value
  merged through from the ficha that the contributor never submitted keeps the
  source it had, or none. Lunares once shipped two such values credited to
  whoever photographed its label, and a retired seed dataset left values no
  photographed label printed — marked "fabricante" or not marked at all. All
  of them were removed; the fichas they emptied wait for a label photo.

A ficha is **verified and locked** against overwrite two ways: auto-promotion
(every declared value label-backed) or admin sign-off (a photographed label +
at least one confirmed value).

## Design decisions (the *why*)

- **Monorepo package + its own GCP project.** The code lives in lillorepo as a
  self-contained package (shares Bazel, `core/`, the `python-base` image, CI and
  PR discipline). The *runtime* runs in a separate GCP project (`be-water-app`):
  a Firestore free tier independent of the league's, attributable cost (its own
  €1 budget), and full isolation — nothing be_water does can touch the biwenger
  digest SLO. Same `deploy.yml`, different target via paths-filter + `--project`.
- **Similarity: normalized Euclidean distance in log-scale, in-memory k-NN.**
  The mineral vector is fixed (~10 dimensions), so the whole catalog fits in RAM
  and compares without vector infrastructure. Log-scale corrects the orders of
  magnitude (sodium ranges 0 to >1000 mg/L, TDS 20 to >4000): a 100 mg
  difference in TDS doesn't weigh the same as 100 mg in sodium. The
  location-based recommender reuses the engine: centroid of your favorites ×
  candidates from the area.
- **Labels are read in the visitor's browser, by small open models.** The add
  page downloads a WebAssembly engine (onnxruntime-web) and two PP-OCRv5 models
  once, about 20 MB, and a Web Worker runs them on the phone: no key, no quota,
  no cost per label. They return lines of text, so the minerals come out of rules
  (`static/label/label.js`), checked by reading the table more than once and by
  the balance of its charges. What is not sure shows in yellow for the
  contributor to review. Measured on 27 real labels: about nine values in ten
  right, the rest marked or left empty but for a few. A third model, U²-Net p,
  cuts the bottle out on white for the ficha.
- **Lightweight "auth".** Nickname login (no password), enough for use among
  friends. Google Sign-In protects a nickname that links it, and opens /admin to the
  admins' accounts (runbook in `OPERATIONS.md`).

## Data sources

- [EU list of recognised natural mineral waters](https://food.ec.europa.eu/food-safety/labelling-and-nutrition/natural-mineral-waters-and-spring-water_en)
  ([PDF](https://food.ec.europa.eu/document/download/ec4fbcc0-7185-4dce-820a-27f7e2653dad_en?filename=labelling-nutrition_mineral-waters_list_eu-recognised.pdf))
  — official identity (name + spring + location) from its "recognised by
  Spain" section; basis of the in-repo snapshot. AESAN's own PDF was the
  source until the agency retired it, and
  [its page on bottled water](https://www.aesan.gob.es/seguridad-alimentaria/alimentos-especificos/aguas-envasadas)
  now points here too.
- [IGME — recognised mineral waters](https://aguasmineralesytermales.igme.es/introduccion/aguas-minerales-reconocidas)
  — geological inventory with a map viewer.
- **Real labels** (photos) — the composition, always from the bottle.
- [mineralwaters.org](https://mineralwaters.org/) — cross-check for dubious compositions.
