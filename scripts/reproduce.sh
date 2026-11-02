#!/usr/bin/env bash
# Clean-environment reproduction (lesson 6), recorded as a transcript.
#
# Runs a job from the pushed image, deletes the image from this machine,
# pulls it back by tag, runs the job again, and compares outputs and digests.
# The job is the legacy CSV -> bronze conversion, on a pinned input (the
# company's legacy export) and a pinned ingest date, written to a local
# folder: its output does not depend on live traffic, so it must be identical.
#
#   bash scripts/reproduce.sh <tag>  > ../reproduce-transcript.txt 2>&1
set -uo pipefail
TAG="${1:?usage: reproduce.sh <tag>}"
IMAGE=europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:$TAG
cd "$(dirname "$0")/.."
ROOT="$(cd .. && { pwd -W 2>/dev/null || pwd; })"
export MSYS_NO_PATHCONV=1

run() { echo; echo "\$ $*"; "$@"; echo "[exit $?]"; }

job() {   # $1 = output folder name
  run docker run --rm \
    -v "$ROOT/legacy_csv:/data/legacy_csv:ro" \
    -v "$ROOT/repro:/data/out" \
    "$IMAGE" ingestion/legacy_to_bronze.py \
      --src /data/legacy_csv --out "/data/out/$1" --ingest-date 2026-11-01
}

fingerprint() {   # one hash over every Parquet file, in a fixed order
  (cd "../repro/$1" && find bronze -name '*.parquet' -type f | sort | xargs sha256sum | sha256sum)
}

echo "# Reproduction of $IMAGE"
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) on $(uname -s)"
mkdir -p ../repro

echo; echo "## 1. Digest recorded at push"
# gcloud breaks under MSYS_NO_PATHCONV on Windows: run it without.
run env -u MSYS_NO_PATHCONV gcloud artifacts docker images describe "$IMAGE" --format='value(image_summary.digest)'

echo; echo "## 2. First run"
job run1
echo "\$ fingerprint run1"; fingerprint run1

echo; echo "## 3. Delete the image from this machine"
run docker rmi "$IMAGE"
echo; echo "\$ docker images | grep ytno-ingestion   (nothing below means it is gone)"
docker images | grep ytno-ingestion || echo "(no ytno-ingestion image on this machine)"

echo; echo "## 4. Pull it back by tag"
run docker pull "$IMAGE"
run docker inspect --format '{{index .RepoDigests 0}}' "$IMAGE"

echo; echo "## 5. Second run, same input"
job run2
echo "\$ fingerprint run2"; fingerprint run2

echo; echo "## 6. Compare"
echo "\$ diff manifests"
diff ../repro/run1/manifest.json ../repro/run2/manifest.json && echo "manifests identical"
a=$(fingerprint run1); b=$(fingerprint run2)
echo "run1 parquet fingerprint: $a"
echo "run2 parquet fingerprint: $b"
[ "$a" = "$b" ] && echo "OUTPUT IDENTICAL" || echo "OUTPUT DIFFERS"
