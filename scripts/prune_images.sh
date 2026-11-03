#!/usr/bin/env bash
# Retention policy for our images in Artifact Registry (ADR-0006).
#
# For each image (ytno-ingestion, ytno-dbt):
#   - keep the 3 newest tags that follow the scheme <YYYY-MM-DD>-<git sha>;
#   - keep any tag listed in scripts/images-in-use.txt (what a DAG runs);
#   - delete every other tag, including tags outside the scheme.
# Deleting a TAG only removes that name; the image it pointed to stays as long
# as another tag points to it.
#
# It does NOT delete "untagged" versions. A first version did, and its dry run
# on 2026-11-02 listed 4 of them: they were the platform manifest and the
# build attestation INSIDE our tagged images (docker build stores an image as
# an index plus these children, which carry no tag). Deleting them would have
# broken both images. Untagged versions are left to the repository's own
# cleanup policy, which knows the difference.
#
#   bash scripts/prune_images.sh            # dry run: prints what it would do
#   bash scripts/prune_images.sh --apply    # does it
set -euo pipefail
REGISTRY=europe-west1-docker.pkg.dev/data-engineering-i2/dataeng
KEEP_NEWEST=3
APPLY=false; [[ "${1:-}" == "--apply" ]] && APPLY=true
cd "$(dirname "$0")/.."
IN_USE=$(cat scripts/images-in-use.txt 2>/dev/null | grep -v '^#' || true)

act() { echo "  $*"; if $APPLY; then "$@"; fi; }

for name in ytno-ingestion ytno-dbt; do
  image="$REGISTRY/$name"
  echo "== $image"
  tags=$(gcloud artifacts docker tags list "$image" --format='value(tag)' 2>/dev/null \
         | sed 's#.*/tags/##' | sort -r)
  keep=$(echo "$tags" | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9a-f]{7}$' | head -n "$KEEP_NEWEST" || true)
  for tag in $tags; do
    if echo "$keep" | grep -qx "$tag" || echo "$IN_USE" | grep -qx "$name:$tag"; then
      echo "  keep   $tag"
    else
      echo "  delete $tag"
      act gcloud artifacts docker tags delete "$image:$tag" --quiet
    fi
  done
done
$APPLY || echo "(dry run: nothing deleted; re-run with --apply)"
