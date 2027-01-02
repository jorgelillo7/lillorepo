# be_water scripts

Catalog maintenance against production (`be-water-app`, Application Default
Credentials). Each states in its docstring what it reads and writes, and the ones
that write default to a dry run. How to run them is in `../OPERATIONS.md`.

| Script | What it does | Runs |
|---|---|---|
| `audit_data.py` | Interactive curation of the catalog's data, water by water | hand |
| `audit_photos.py` | Interactive audit of the catalog's photos | hand |
| `refresh_aesan_snapshot.py` | Regenerates the recognised-waters snapshots from the official EU list | hand |
| `publish_reader.sh` | Uploads the label reader's engine and models to the public bucket, after checking their hashes | hand |
| `revert_water.py` | Undoes a contribution that overwrote a water's composition | hand |
| `purge_unbacked_minerals.py` | Keeps only the minerals a source stands behind | hand |
| `backfill_analyses.py` | One-shot: every dated water's current composition becomes the first entry of its analysis series | hand |
| `backfill_sources.py` | One-shot: fills `Water.sources` for documents that predate it | hand |
