#!/usr/bin/env bash
# Verify the tools, the active project, billing and the approved region before any plan or apply. Creates nothing.
set -euo pipefail

: "${LSK_GCP_PROJECT_ID:?Set LSK_GCP_PROJECT_ID to the approved project ID}"
: "${LSK_GCP_REGION:=us-central1}"

for tool in terraform helm kubectl gcloud docker jq; do
  command -v "$tool" >/dev/null 2>&1 || { echo "missing tool: $tool" >&2; exit 1; }
  echo "ok tool: $tool"
done

active="$(gcloud config get-value project 2>/dev/null)"
if [[ "$active" != "$LSK_GCP_PROJECT_ID" ]]; then
  echo "refusing to continue: active project '$active' is not the approved '$LSK_GCP_PROJECT_ID'" >&2
  exit 1
fi
echo "ok project: $active (approved)"

billing="$(gcloud billing projects describe "$LSK_GCP_PROJECT_ID" --format='value(billingEnabled)')"
[[ "$billing" == "True" ]] || { echo "billing is not enabled on $LSK_GCP_PROJECT_ID" >&2; exit 1; }
echo "ok billing: enabled"
echo "ok region: $LSK_GCP_REGION"

identity="$(gcloud auth list --filter=status:ACTIVE --format='value(account)')"
[[ -n "$identity" ]] || { echo "no active gcloud identity; authenticate with the approved account first" >&2; exit 1; }
echo "ok identity: $identity"
echo "preflight passed"
