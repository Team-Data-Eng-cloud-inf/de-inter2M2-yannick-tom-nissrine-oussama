#!/usr/bin/env bash
# Run dbt in the course's pinned image, from the repository root:
#   bash transform/dbt.sh deps | build | docs generate | source freshness
# Mounts this folder as the project and your gcloud credentials read-only.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
if [[ -n "${APPDATA:-}" ]]; then            # Windows, Git Bash
  project="$(cd "$here" && pwd -W)"
  creds="$APPDATA/gcloud"
else                                         # macOS / Linux
  project="$here"
  creds="$HOME/.config/gcloud"
fi
MSYS_NO_PATHCONV=1 docker run --rm \
  -v "$project:/usr/app" \
  -v "$creds:/root/.config/gcloud:ro" \
  charlestng/dbt-bigquery:1.12.1 "$@" --profiles-dir /usr/app
