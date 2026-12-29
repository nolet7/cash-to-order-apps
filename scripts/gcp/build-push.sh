#!/usr/bin/env bash
# Build and push the seven application images to Artifact Registry, tagged with the given immutable tag (git SHA).
# Re-running is safe: an existing tag is reported and not rebuilt. Image tags are immutable in the registry.
# Usage: LSK_GCP_PROJECT_ID=<id> scripts/gcp/build-push.sh <tag>
set -euo pipefail
TAG="${1:?usage: build-push.sh <tag>}"
: "${LSK_GCP_PROJECT_ID:?set LSK_GCP_PROJECT_ID}"
: "${LSK_GCP_REGION:=us-central1}"
REPO="$LSK_GCP_REGION-docker.pkg.dev/$LSK_GCP_PROJECT_ID/lsk"
gcloud auth configure-docker "$LSK_GCP_REGION-docker.pkg.dev" --quiet >/dev/null
for app in erp wms tms crm knowledge analytics edi; do
  if gcloud artifacts docker images describe "$REPO/$app:$TAG" >/dev/null 2>&1; then
    echo "exists, not rebuilt: $app:$TAG"
    continue
  fi
  docker build -q -f "services/$app/Dockerfile" -t "$REPO/$app:$TAG" .
  docker push "$REPO/$app:$TAG" >/dev/null
  echo "pushed $app:$TAG"
done
