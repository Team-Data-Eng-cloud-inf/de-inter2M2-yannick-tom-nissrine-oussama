#!/usr/bin/env bash
# Build both job images, tag them <UTC date>-<git short sha>, push them to
# Artifact Registry and print their digests. Refuses to run on uncommitted
# changes: a tag must name exactly one commit. Never tags `latest`.
#   bash scripts/release_images.sh
set -euo pipefail
REGISTRY=europe-west1-docker.pkg.dev/data-engineering-i2/dataeng
cd "$(dirname "$0")/.."

if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "Uncommitted changes: commit first, so the tag names a commit." >&2
  exit 1
fi
TAG="$(date -u +%Y-%m-%d)-$(git rev-parse --short HEAD)"

gcloud auth configure-docker europe-west1-docker.pkg.dev --quiet

for pair in "ingestion:ytno-ingestion" "transform:ytno-dbt"; do
  dir="${pair%%:*}"; name="${pair##*:}"
  image="$REGISTRY/$name:$TAG"
  echo "== building $image"
  docker build -f "$dir/Dockerfile" -t "$image" .
  docker push "$image"
  echo "== pushed $image"
  docker inspect --format '{{index .RepoDigests 0}}' "$image"
done
echo "TAG=$TAG"
