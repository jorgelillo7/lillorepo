# 🤖 Biwenger Message Scraper

Cloud Run Job that extracts announcements from the Biwenger league board
and writes them to Firestore. Builds the data history that the web app
(and any future consumer) reads.

## 🚀 Key features

* **Board extraction**: pulls every message from the league board on each run.
* **Firestore-native storage**: writes to `comunicados/{season}/messages` and
  derives `participacion`, `clausulazos`, `tabla_justicia` collections.
* **Idempotent**: doc ids are deterministic content hashes; re-running the
  scraper rewrites the same documents (no duplicates).

## 🗺️ Entry point

`main.py` orchestrates the whole job: read existing message ids from
Firestore → fetch the Biwenger board → diff new messages → wipe + bulk
write `comunicados`, `participacion`, `tabla_justicia`; insert new
`clausulazos` only — the job never deletes or rewrites one (Biwenger's feed
forgets them). Every run also appends the board's new money entries to
`board_archive/{season}/entries` and the admin's undone clausulazos to
`clausulazos/{season}/anulaciones` (append-only, never deleted).
Pure-function processing lives in `logic/processing.py`.

Schemas, indexes, and read costs are documented in `docs/firestore.md`.

## ⚙️ Configuration and usage

* **Local run + GCP deploy**: see section **`2. Scraper Job`** in
  [`OPERATIONS.md`](../OPERATIONS.md).
* **Dependencies**: see the dependency workflow in
  [`docs/operations.md`](../../../docs/operations.md).
* **Auth**: Application Default Credentials. In Cloud Run the job runs as
  `run-biwenger-scraper` (Firestore read/write, `biwenger-credentials` and `biwenger-telegram` only); locally, run
  `gcloud auth application-default login` once.
