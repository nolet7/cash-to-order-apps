#!/usr/bin/env bash
# Create the seven application databases, roles and least-privilege grants on the shared RDS instance.
# Idempotent. The application passwords come from Secrets Manager (written by Terraform), and the master password is
# read from Secrets Manager and never printed. Runs inside a short-lived pod in the cluster, so the RDS endpoint is
# reached over private networking only.
# Usage: scripts/aws/bootstrap-databases.sh <development|production>
set -euo pipefail

env_name="${1:?usage: bootstrap-databases.sh <development|production>}"
root="infrastructure/aws/environments/${env_name}"
[[ -f "${root}/outputs.json" ]] || { echo "apply first (no outputs)" >&2; exit 1; }
: "${LSK_AWS_REGION:=us-east-2}"

host="$(jq -r '.rds_address.value' "${root}/outputs.json")"
# Secret names are stable; ARNs carry a random suffix, so the name is used here.
master_json="$(aws secretsmanager get-secret-value --region "$LSK_AWS_REGION" --secret-id "lsk-${env_name}/rds/master" --query SecretString --output text)"
master_user="$(printf '%s' "$master_json" | jq -r .username)"
master_password="$(printf '%s' "$master_json" | jq -r .password)"

sql="$(mktemp)"
trap 'rm -f "$sql"' EXIT
for app in erp wms tms crm knowledge analytics edi; do
  app_secret="$(aws secretsmanager get-secret-value --region "$LSK_AWS_REGION" --secret-id "lsk-${env_name}/${app}/runtime" --query SecretString --output text)"
  app_password="$(printf '%s' "$app_secret" | jq -r .DB_PASSWORD)"
  cat >> "$sql" <<EOF
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${app}_app') THEN
    CREATE ROLE ${app}_app LOGIN PASSWORD '${app_password}';
  ELSE
    ALTER ROLE ${app}_app WITH LOGIN PASSWORD '${app_password}';
  END IF;
END \$\$;
SELECT 'CREATE DATABASE ${app}' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${app}')\gexec
ALTER DATABASE ${app} OWNER TO ${app}_app;
REVOKE CONNECT ON DATABASE ${app} FROM PUBLIC;
GRANT CONNECT ON DATABASE ${app} TO ${app}_app;
EOF
done

# The application owns its own database and nothing else: no access to another application's database.
kubectl -n kube-system run lsk-db-bootstrap --rm -i --restart=Never --image=postgres:16-alpine \
  --env="PGHOST=${host}" --env="PGUSER=${master_user}" --env="PGPASSWORD=${master_password}" --env="PGSSLMODE=require" \
  --command -- sh -c "psql -v ON_ERROR_STOP=1 -d postgres -f -" < "$sql"
echo "databases and roles are in place for: erp wms tms crm knowledge analytics edi"
