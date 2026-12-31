#!/usr/bin/env bash
# Create a labelled on-demand Cloud SQL backup of the shared instance (all seven databases) and wait for it to finish.
# Automated backups and point-in-time recovery are enabled by Terraform; this adds a named backup before a change.
# Usage: LSK_GCP_PROJECT_ID=<id> scripts/gcp/db-backup.sh <development|production> <label>
set -euo pipefail

env_name="${1:?usage: db-backup.sh <development|production> <label>}"
label="${2:?a short label, for example before-release-1.2}"
: "${LSK_GCP_PROJECT_ID:?project ID required}"
instance="lsk-${env_name}-pg"

gcloud sql backups create --instance="$instance" --project="$LSK_GCP_PROJECT_ID" --description="$label"
gcloud sql backups list --instance="$instance" --project="$LSK_GCP_PROJECT_ID" --limit=1
echo "restore procedure: docs/gcp/RESTORE.md (restore to a new instance, verify records, then cut over)"
