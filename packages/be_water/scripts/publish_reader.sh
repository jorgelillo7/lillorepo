#!/bin/bash
# Publish the label reader's engine and models to the public bucket, where the
# add page downloads them from. Writes to production; run by hand, only when
# the files change.
#
# Usage: bash packages/be_water/scripts/publish_reader.sh <folder>           # check only
#        bash packages/be_water/scripts/publish_reader.sh <folder> --write   # upload
#
# <folder> holds the four files `static/label/worker.js` lists under FILES:
#   find.onnx, read.onnx             PP-OCRv5 mobile (PaddleOCR, Apache-2.0), text detection and Latin recognition
#   bottle.onnx                      U²-Net p (Apache-2.0), from the rembg releases
#   ort-wasm-simd-threaded.wasm      onnxruntime-web (MIT), the version of `static/label/vendor/`
# Every file must match the hash written there. A published folder is never
# overwritten: browsers keep it for a year, so new files take a new number in
# `worker.js` (CACHE) and `config.READER_FILES_URL`.

set -euo pipefail

WEB="$(cd "$(dirname "${BASH_SOURCE[0]}")/../web" && pwd)"
FOLDER="${1:?folder with the files}"
NUMBER="$(sed -n 's/^const CACHE = "reader-\([0-9]*\)";$/\1/p' "$WEB/static/label/worker.js")"
TARGET="gs://be-water-photos/reader/$NUMBER"

grep -q "/reader/$NUMBER\"" "$WEB/config.py" || { echo "config.py and worker.js name different folders" >&2; exit 1; }

FILES=()
while read -r name hash; do
    actual="sha384-$(openssl dgst -sha384 -binary "$FOLDER/$name" | base64)"
    [ "$actual" = "$hash" ] || { echo "$name is not the file worker.js expects" >&2; exit 1; }
    FILES+=("$FOLDER/$name")
done < <(sed -n 's/^  "\(.*\)": \[[0-9]*, "\(sha384-.*\)"\],$/\1 \2/p' "$WEB/static/label/worker.js")
[ "${#FILES[@]}" -eq 4 ] || { echo "expected four files in worker.js" >&2; exit 1; }
echo "Four files match. Target: $TARGET"

[ "${2:-}" = "--write" ] || exit 0
# --no-clobber: see above. --gzip-local-all: the browser downloads 20 MB instead of 32.
gcloud storage cp --no-clobber --gzip-local-all \
    --cache-control="public, max-age=31536000, immutable" "${FILES[@]}" "$TARGET/"
