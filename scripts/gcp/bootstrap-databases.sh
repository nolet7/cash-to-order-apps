#!/usr/bin/env bash
# Set database ownership and grants for the seven applications on the shared Cloud SQL instance. Terraform already created
# the databases and the <app>_app roles with their passwords. This script is idempotent. It runs in a short-lived pod inside
# the cluster, so the instance is reached over its private IP only. No password is printed.
# Usage: LSK_GCP_PROJECT_ID=<id> scripts/gcp/bootstrap-databases.sh <development|production>
set -euo pipefail

env_name="${1:?usage: bootstrap-databases.sh <development|production>}"
: "${LSK_GCP_PROJECT_ID:?project ID required}"
root="infrastructure/gcp/environments/${env_name}"
[[ -f "${root}/outputs.json" ]] || { echo "apply first (no outputs)" >&2; exit 1; }
host="$(jq -r '.cloud_sql_private_ip.value' "${root}/outputs.json")"

master_json="$(gcloud secrets versions access latest --secret="lsk-${env_name}-sql-master" --project="$LSK_GCP_PROJECT_ID")"
master_user="$(printf '%s' "$master_json" | jq -r .username)"
master_password="$(printf '%s' "$master_json" | jq -r .password)"

sql="$(mktemp)"
trap 'rm -f "$sql"' EXIT
for app in erp wms tms crm knowledge analytics edi; do
  # Cloud SQL's master user cannot transfer ownership to the application role (it is not a member of it), so the
  # application role gets CONNECT and CREATE on its own database's public schema instead. Nothing is shared between databases.
  cat >> "$sql" <<EOF
SELECT 'CREATE DATABASE ${app}' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${app}')\gexec
REVOKE CONNECT ON DATABASE ${app} FROM PUBLIC;
GRANT CONNECT ON DATABASE ${app} TO ${app}_app;
\c ${app}
GRANT USAGE, CREATE ON SCHEMA public TO ${app}_app;
\c postgres
EOF
done

kubectl -n kube-system run lsk-db-bootstrap --rm -i --restart=Never --image=postgres:16-alpine \
  --env="PGHOST=${host}" --env="PGUSER=${master_user}" --env="PGPASSWORD=${master_password}" --env="PGSSLMODE=require" \
  --command -- sh -c "psql -v ON_ERROR_STOP=1 -d postgres -f -" < "$sql"
echo "ownership and grants are set for: erp wms tms crm knowledge analytics edi"
