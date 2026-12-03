# Captures

Raw API-discovery exports kept beside the investigation that produced them.

A capture is evidence, not documentation. The notes that read it live in the
doc that links here; this directory holds the original so a later session can
re-read it, diff a second capture against it, or check a claim the notes make.

A raw export is not committed from wherever the extension dropped it. It is
reviewed, distilled to the host that matters, and written here — which is the
deliberate act of keeping it.

**Check before adding one.** These are exports of a live browser session. Cookie
and header *names* are fine; a cookie *value*, bearer token or session id is
not, and this repository is public.

| File | Investigation | Taken |
|---|---|---|
| `oraculo-analiticafantasy.json` | [A second projection source](../second-projection-source.md) | Before 2026-09-14 |
| `oraculo-api-endpoint.json` | [A second projection source](../second-projection-source.md) | 2026-09-16 |

## `oraculo-analiticafantasy.json`

An OpenAPI DevTools export (a browser extension whose GitHub repository is gone):
`leafMap` of host → path → inferred request/response schema.

Distilled like the second export: the browser captured 25 hosts, and only
`server.analiticafantasy.com` is kept — Oráculo is a tool inside that site, so
this is the host the whole investigation is about. The other 24 were ad-tech
noise. What remains holds no credential: paths, type names, header names and
numeric enums only.

What it does and does not establish is in the linked doc. Short version: it
found the host, not the projections.


## `oraculo-api-endpoint.json`

A second export, taken with the Oráculo page open, which found what the first
one missed: `GET /api/v1/oraculo/140`, no authentication, with **`sistema` as a
required query parameter**.

That is the piece the page routes cannot give. On the pages the scoring system
is applied client-side, so a server-rendered read is locked to LaLiga Fantasy;
here it is chosen server-side, which means Biwenger numbers *and* the eight
`picks` lists in one call.

**Distilled.** Only the `server.analiticafantasy.com` entry is kept. The other
23 hosts were ad-tech, and one carried a TCF consent string from the browser
session — session data with no place in a public repo. The raw export stays on
the author's machine.

**Recording an endpoint is not permission to call it.** `robots.txt` disallows
`/api/`; the repo reads it under the owner's decision recorded in
[`docs/external/README.md`](../../../external/README.md) (Terms of use).
