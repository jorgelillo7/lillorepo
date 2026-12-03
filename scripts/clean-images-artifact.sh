#!/bin/bash
# Garbage-collect Artifact Registry to stay inside the free tier.
#
# Two strategies:
#   - SIMPLE_IMAGES (biwenger web/scraper_job/bot/api, chucknorris_bot and
#     the be-water web): single-arch images pushed via rules_oci's oci_push.
#     Keep only the most recent digest, drop the rest. Spans two projects —
#     the deploy SA holds repoAdmin on be-water-docker for the deletes.
#   - MULTI_ARCH_IMAGES (python-base): multi-arch images pushed via docker
#     buildx. The tagged "latest" is a manifest list referencing per-arch
#     children that are themselves untagged — never delete recent untagged
#     digests, only the orphans older than $UNTAGGED_MIN_AGE_HOURS.
#
# Set DRY_RUN=1 to preview without deleting.

set -euo pipefail

BIWENGER_REPO="europe-southwest1-docker.pkg.dev/biwenger-tools/biwenger-docker"
BE_WATER_REPO="europe-southwest1-docker.pkg.dev/be-water-app/be-water-docker"
SIMPLE_IMAGES=(
    "$BIWENGER_REPO/web"
    "$BIWENGER_REPO/scraper_job"
    "$BIWENGER_REPO/bot"
    "$BIWENGER_REPO/api"
    "$BIWENGER_REPO/chucknorris_bot"
    "$BE_WATER_REPO/web"
)
MULTI_ARCH_IMAGES=("$BIWENGER_REPO/python-base")
UNTAGGED_MIN_AGE_HOURS="${UNTAGGED_MIN_AGE_HOURS:-24}"
DRY_RUN="${DRY_RUN:-0}"

run() {
    if [ "$DRY_RUN" = "1" ]; then
        echo "[DRY_RUN] $*"
    else
        "$@"
    fi
}

# --- SIMPLE: keep only the newest digest per image ---
echo "--- Simple images (keep newest only) ---"
for IMAGE in "${SIMPLE_IMAGES[@]}"; do
    echo "[INFO] Cleaning $IMAGE"

    # Note: the resource field is `version` (sha256:...), not `digest`. The
    # `DIGEST` column in `gcloud artifacts docker images list` output is
    # cosmetic — using --format="get(digest)" returns empty.
    DIGESTS_TO_DELETE=$(gcloud artifacts docker images list "$IMAGE" \
        --sort-by=~CREATE_TIME \
        --format="value(version)" \
        --quiet 2>/dev/null | tail -n +2 || true)

    if [ -z "$DIGESTS_TO_DELETE" ]; then
        echo "[OK] Nothing to delete for $IMAGE."
        continue
    fi

    while IFS= read -r DIGEST; do
        [ -z "$DIGEST" ] && continue
        echo "[ACTION] Deleting old digest: $IMAGE@$DIGEST"
        if [ "$DRY_RUN" = "1" ]; then
            echo "[DRY_RUN] gcloud artifacts docker images delete $IMAGE@$DIGEST --delete-tags --quiet"
            continue
        fi
        # Tolerate the digest already being gone — happens when two concurrent
        # cleanup runs target the same orphan (the GH Actions `concurrency`
        # group should prevent this, but a CI race or a manual run in flight
        # can still trigger it). Other gcloud errors stay fatal.
        if ! out=$(gcloud artifacts docker images delete \
                "$IMAGE@$DIGEST" --delete-tags --quiet 2>&1); then
            if echo "$out" | grep -qE 'NOT_FOUND|Requested entity was not found'; then
                echo "[OK] $IMAGE@$DIGEST already gone — skipping."
            else
                echo "[ERROR] $out" >&2
                exit 1
            fi
        fi
    done <<< "$DIGESTS_TO_DELETE"
    echo "[OK] $IMAGE cleaned."
done

echo ""

# --- MULTI-ARCH: drop only orphan untagged digests older than $UNTAGGED_MIN_AGE_HOURS ---
echo "--- Multi-arch images (drop untagged orphans older than ${UNTAGGED_MIN_AGE_HOURS}h) ---"

# Compute the cutoff timestamp in RFC3339 (works on both BSD and GNU date).
if date -v-1H +%s >/dev/null 2>&1; then
    CUTOFF=$(date -u -v-"${UNTAGGED_MIN_AGE_HOURS}"H +%Y-%m-%dT%H:%M:%SZ)
else
    CUTOFF=$(date -u -d "-${UNTAGGED_MIN_AGE_HOURS} hours" +%Y-%m-%dT%H:%M:%SZ)
fi
echo "[INFO] Cutoff: $CUTOFF"

for IMAGE in "${MULTI_ARCH_IMAGES[@]}"; do
    echo "[INFO] Cleaning $IMAGE"

    # Two passes: a manifest list cannot be deleted before its children, but
    # children also cannot be deleted while a parent references them. Hit it
    # twice and tolerate "referenced by parent" errors on the first pass —
    # the second pass mops up whatever was blocked.
    # The children of every tagged index (its per-arch images and attestations)
    # are untagged but in use: read them from the registry and never touch
    # them. Relying on the registry's "referenced by parent" refusal hid that
    # this script listed the live amd64 base image as an orphan.
    HOST="${IMAGE%%/*}"
    REPO_PATH="${IMAGE#*/}"
    TOKEN=$(gcloud auth print-access-token 2>/dev/null || true)
    IN_USE=""
    for TAG in $(gcloud artifacts docker images list "$IMAGE" --include-tags \
            --filter="tags:*" --format="value(tags)" --quiet 2>/dev/null | tr ',' ' '); do
        IN_USE="$IN_USE $(curl -s -H "Authorization: Bearer $TOKEN" \
            -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" \
            "https://$HOST/v2/$REPO_PATH/manifests/$TAG" \
            | python3 -c 'import json,sys
try: print(" ".join(m["digest"] for m in json.load(sys.stdin).get("manifests", [])))
except ValueError: pass')"
    done
    if [ -z "$TOKEN" ] || [ -z "${IN_USE// /}" ]; then
        echo "[SKIP] Could not read the children of $IMAGE's tagged index; deleting nothing."
        continue
    fi

    for PASS in 1 2; do
        # Without --include-tags the tags field is empty, the filter matches
        # every digest, and the tagged manifest is listed as an orphan too.
        UNTAGGED_DIGESTS=$(gcloud artifacts docker images list "$IMAGE" \
            --include-tags \
            --filter="-tags:* AND createTime<\"$CUTOFF\"" \
            --format="value(version)" \
            --quiet 2>/dev/null | grep -vxF -f <(tr ' ' '\n' <<< "$IN_USE" | grep .) || true)

        if [ -z "$UNTAGGED_DIGESTS" ]; then
            [ "$PASS" = "1" ] && echo "[OK] No old untagged digests for $IMAGE."
            break
        fi

        while IFS= read -r DIGEST; do
            [ -z "$DIGEST" ] && continue
            echo "[ACTION] Deleting orphan (pass $PASS): $IMAGE@$DIGEST"
            if [ "$DRY_RUN" = "1" ]; then
                echo "[DRY_RUN] gcloud artifacts docker images delete $IMAGE@$DIGEST --quiet"
            else
                gcloud artifacts docker images delete \
                    "$IMAGE@$DIGEST" --quiet 2>&1 \
                    | grep -vE 'manifest has referenced parents|failed precondition' \
                    || true
            fi
        done <<< "$UNTAGGED_DIGESTS"
    done
    echo "[OK] $IMAGE cleaned."
done

echo ""
echo "--- Done ---"
