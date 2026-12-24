#!/usr/bin/env bash
# Merge a lillorepo PR once GitHub has checked the head you have, and prove it shipped.
#
#   bash scripts/merge_and_watch.sh <PR>
#
# The `merge-deploy` skill in one command (read it for the why of each step):
#   1. when GitHub says the branch is behind, brings it up to date with a merge
#      commit and stops (exit 2): that is a new head, so whatever review the
#      merge was approved on must be given again on it before running this again;
#   2. waits for the PR's checks and stops on a failure;
#   3. refuses when the checked head is not the local checkout's HEAD;
#   4. squash-merges with --match-head-commit;
#   5. watches the deploy.yml run on the merge (a docs-only merge may start none);
#   6. lists the Cloud Run services of both projects (biwenger-tools, be-water-app);
#   7. deletes the remote branch, pulls master and runs scripts/lint.sh.
# It merges: run it only with the owner's yes for that PR.
set -euo pipefail

pr="${1:?usage: merge_and_watch.sh <PR>}"
cd "$(git rev-parse --show-toplevel)"

state=$(gh pr view "$pr" --json mergeStateStatus -q .mergeStateStatus)
if [ "$state" = "BEHIND" ]; then
  gh pr update-branch "$pr" >/dev/null
  git pull -q
  echo "branch updated with master; new head $(gh pr view "$pr" --json headRefOid -q .headRefOid)" >&2
  echo "review that head, then run this again" >&2
  exit 2
fi

for _ in $(seq 1 90); do
  buckets=$(gh pr checks "$pr" --json bucket -q '[.[].bucket]|unique|join(",")' 2>/dev/null || true)
  case "$buckets" in
    *pending* | "") sleep 20 ;;
    *) break ;;
  esac
done
echo "checks: $buckets"
case "$buckets" in *fail*) exit 1 ;; "" | *pending* | *cancel*) echo "checks not finished" >&2; exit 1 ;; esac

head=$(gh pr view "$pr" --json headRefOid -q .headRefOid)
branch=$(gh pr view "$pr" --json headRefName -q .headRefName)
if [ "$(git branch --show-current)" = "$branch" ] && [ "$(git rev-parse HEAD)" != "$head" ]; then
  echo "local HEAD is not the head GitHub checked: push or pull first" >&2
  exit 1
fi
gh pr merge "$pr" --squash --match-head-commit "$head" >/dev/null
echo "merged: $(gh pr view "$pr" --json state -q .state)"

merge_sha=$(gh pr view "$pr" --json mergeCommit -q .mergeCommit.oid)
[ -n "$merge_sha" ] || { echo "no merge commit for #$pr" >&2; exit 1; }
run=""
for _ in 1 2 3 4 5 6 7 8 9; do
  run=$(gh run list --workflow deploy.yml --commit "$merge_sha" --limit 1 \
    --json databaseId -q '.[].databaseId')
  [ -n "$run" ] && break
  sleep 10
done
if [ -n "$run" ]; then
  if gh run watch "$run" --exit-status >/dev/null; then
    echo "deploy $run: ok"
  else
    echo "deploy $run: failed" >&2
    exit 1
  fi
else
  echo "deploy: no run for $merge_sha; right only if deploy.yml's paths leave out all of:"
  gh pr view "$pr" --json files -q '.files[].path'
fi

gcloud run services list --project biwenger-tools --region europe-southwest1 \
  --format="value(metadata.name,status.conditions[0].status,status.latestReadyRevisionName)"
gcloud run services list --project be-water-app --region europe-southwest1 \
  --format="value(metadata.name,status.conditions[0].status)"
gh api -X DELETE "repos/{owner}/{repo}/git/refs/heads/$branch" >/dev/null || true
# From a worktree master is checked out elsewhere, and stays as it is.
if git checkout -q master 2>/dev/null; then git pull -q; else git fetch -q origin master; fi
bash scripts/lint.sh 2>&1 | tail -1
