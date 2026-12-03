# Biwenger Tools — Web

Flask service that visualises everything the scraper has written to Firestore,
plus a small admin panel to trigger the scraper on demand.

Production URL: <https://biwenger-summary-pjpqofuevq-no.a.run.app/>

## The site

| Comunicados | Mercado |
|---|---|
| [![Comunicados](docs/01-home.png)](docs/01-home.png) | [![Mercado](docs/04-mercado.png)](docs/04-mercado.png) |
| **Competiciones** | **Palmarés** |
| [![Competiciones](docs/03-competiciones.png)](docs/03-competiciones.png) | [![Palmarés](docs/02-palmares.png)](docs/02-palmares.png) |

<sub>The site running locally on invented data: no manager, team or figure
here belongs to the league. Retake them after a visible change with
`scripts/biwenger_web_fixture.py` (the site on fixtures) and
`scripts/biwenger_web_shots.py --readme`; `--check` on the same script looks
for sideways scroll and console errors at nine widths.</sub>

## Entry point

`app.py` builds the Flask app, registers session cookie hardening + CSRF helpers,
and mounts three blueprints:

- [`routes/main.py`](routes/main.py) — `/version`, `/favicon.ico`, `/manifest.webmanifest`, `/sw.js`, `/`, `/palmares`, `/reglamento`, `/calendario`, `/calendario/<year>/<month>`
- [`routes/season.py`](routes/season.py) — `/<season>/`, `/<season>/prensa` (`/<season>/salseo` redirects to it), `/<season>/mercado`, `/<season>/participacion`, `/<season>/competiciones` (`/<season>/h2h` opens it on the H2H; `/<season>/lloros-awards` redirects to it), `/<season>/comunicados/search-data` (the search's JSON)
- [`routes/admin.py`](routes/admin.py) — `/admin` (login + dashboard), `/admin/run-scraper`, `/admin/refresh-competiciones`, `/logout`

Data access lives in `repository.py` — typed Firestore queries (server-side
where possible, including a composite index on `messages` by
`categoria + fecha`). Sheets clients (for the competitions page: Liga H2H, copas,
trofeos) are initialised once at boot in `services.py`, as the service's own
identity — no key file: each workbook (or the "Biwenger" Drive folder holding
them) is shared, as Viewer, with the web's service account
`run-biwenger-web@biwenger-tools.iam.gserviceaccount.com`. HTML sanitisation (announcements
from Biwenger) lives in `sanitize.py` using `bleach` with a fixed allowlist;
never use `|safe` directly on `contenido`.

## 🎨 UI

Tailwind CSS + vanilla JavaScript, no framework. The CSS is compiled at build
time by the official Tailwind standalone CLI (v3, pinned in `MODULE.bazel`,
no npm): `tailwind.config.js` scans `templates/`, `static/**/*.js` and the
package's Python (some classes live there), and Bazel writes
`static/tailwind.css` (`//packages/biwenger_tools/web:tailwind`). A class built
from pieces at runtime is never seen by the scanner, so write class names out
in full. The design
tokens (colours, typography, components) are documented in
[`DESIGN.md`](DESIGN.md) — read it before touching templates. The tokens live
in `tailwind.config.js`, the components in `tailwind.input.css`, the icons in
`templates/_icons.html` and the pieces several pages share in
`templates/_macros.html`.

**Installable app (PWA).** Phones can add the site to the home screen and open
it full screen: `base.html` links `/manifest.webmanifest` and registers
`/sw.js` (`static/sw.js`), whose only job is `static/offline.html` when there is
no network — it caches nothing else, so a deploy shows on the next load. On
Android, Chrome offers "Instalar"; on iPhone, Safari → Share → "Añadir a
pantalla de inicio". The icons (`static/icon-*.png`, `apple-touch-icon.png`) are
a glossy golden trophy holding a football, on the green the app bar takes, in the same
style as the other apps listed on
[jorgelillo7.github.io](https://jorgelillo7.github.io/); the maskable one keeps
it inside the safe zone. They are generated, not drawn by hand:
`python3 scripts/generate_web_icons.py biwenger-web` rewrites all four from the
Gemini master in `scripts/web_icons/` (its prompt is in `prompts.py` there),
the same script that cuts every web and bot icon of the repo.

## ⚙️ Local dev

```bash
bazel run //packages/biwenger_tools/web:web_local
```

Needs a local `.env` with `SECRET_KEY`, `ADMIN_PASSWORD`,
`GCP_PROJECT_ID`, `CLOUD_RUN_JOB_NAME`, `CLOUD_RUN_REGION`, plus the
competitions workbooks you want to read (`COMPETICIONES_SHEET_IDS_26_27`,
`;`-separated when a season spans several — a comma breaks the deploy, see
`config.py`). For HTTP-only local dev set
`SESSION_COOKIE_SECURE=false` so the session survives without TLS. The
competitions tab reads Sheets through your ADC, which needs the Sheets scope
once — the command is in [`docs/gcp.md`](../../../docs/gcp.md).

## 🚀 Deploy

CI deploys on every push to `master` that touches `core/`, `tools/`, `docker/`,
`MODULE.bazel`, `packages/biwenger_tools/web/`, `packages/biwenger_tools/domain/` or
`packages/biwenger_tools/*.py`. Manual deploy:

```bash
bazel run //packages/biwenger_tools/web:push_image_to_gcp --platforms=//platforms:linux_amd64
cd packages/biwenger_tools/web/ && ./deploy.sh
```

See [`OPERATIONS.md`](../OPERATIONS.md) §1 for build/test/deploy detail.
