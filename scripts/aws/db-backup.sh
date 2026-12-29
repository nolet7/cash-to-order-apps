#!/usr/bin/env bash
# Take a manual RDS snapshot (the shared instance holds all seven application databases) and record it.
# Automated backups and point-in-time recovery are enabled by Terraform; this adds a named, labelled snapshot.
# Usage: scripts/aws/db-backup.sh <development|production> <label>
set -euo pipefail

env_name="${1:?usage: db-backup.sh <development|production> <label>}"
label="${2:?a short label, for example before-release-1.2}"
: "${LSK_AWS_REGION:=us-east-2}"
instance="lsk-${env_name}-pg"
snapshot="lsk-${env_name}-${label}-$(date -u +%Y%m%d%H%M)"

aws rds create-db-snapshot --region "$LSK_AWS_REGION" --db-instance-identifier "$instance" --db-snapshot-identifier "$snapshot" --output text
aws rds wait db-snapshot-available --region "$LSK_AWS_REGION" --db-snapshot-identifier "$snapshot"
echo "snapshot available: ${snapshot}"
echo "restore procedure: docs/aws/RESTORE.md (restore to a new instance, then compare application records before cutover)"
