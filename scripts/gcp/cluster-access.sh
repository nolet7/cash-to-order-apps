#!/usr/bin/env bash
# Fetch kubectl credentials for the GKE cluster. Verification stays on: no insecure-skip-tls option is used.
# If the local network intercepts TLS to the API endpoint, the handshake fails here with a clear error, and the fix is local
# (exclude the endpoint from interception or run from an unintercepted network), not a change to this script.
set -euo pipefail
: "${LSK_GCP_PROJECT_ID:?set LSK_GCP_PROJECT_ID}"
: "${LSK_CLUSTER:=lsk-development}"
: "${LSK_GCP_ZONE:=us-central1-a}"
gcloud container clusters get-credentials "$LSK_CLUSTER" --zone "$LSK_GCP_ZONE" --project "$LSK_GCP_PROJECT_ID" >/dev/null
kubectl get nodes --no-headers --request-timeout=30s >/dev/null
echo "cluster access ok: $(kubectl config current-context)"
