#!/usr/bin/env bash
# Set one shared demo password for the demo administrator in all seven applications, in their databases and in Secret
# Manager (so a rebuild seeds new databases with the same password). Idempotent: running it again sets the same password.
#
# The password is read from a protected local file (default ~/.lsk-config/gcp-demo-password.txt, first line). It is never
# printed, never a command-line argument, and never written into the repository. Users are not created or deleted.
# Usage: LSK_GCP_PROJECT_ID=<id> scripts/gcp/set-demo-password.sh [password-file]
set -euo pipefail

cd "$(dirname "$0")/../.."
: "${LSK_GCP_PROJECT_ID:?set LSK_GCP_PROJECT_ID}"
PW_FILE="${1:-$HOME/.lsk-config/gcp-demo-password.txt}"
[[ -f "$PW_FILE" ]] || { echo "missing password file $PW_FILE" >&2; exit 1; }
PW="$(head -n 1 "$PW_FILE" | tr -d '\r')"
[[ -n "$PW" ]] || { echo "password file is empty" >&2; exit 1; }
export LSK_NEW_DEMO_PASSWORD="$PW"

for app in erp wms tms crm knowledge analytics edi; do
  ns="lsk-$app"
  echo "== $app: database"
  MSYS_NO_PATHCONV=1 kubectl exec -i -n "$ns" "deploy/$app" -- sh -c 'cat > /tmp/set-demo-password.py' < scripts/gcp/set-demo-password.py
  printf '%s\n' "$PW" | MSYS_NO_PATHCONV=1 kubectl exec -i -n "$ns" "deploy/$app" -- python3 /tmp/set-demo-password.py
  MSYS_NO_PATHCONV=1 kubectl exec -n "$ns" "deploy/$app" -- rm -f /tmp/set-demo-password.py

  echo "== $app: Secret Manager runtime secret (new version)"
  secret="lsk-development-$app-runtime"
  current="$(gcloud secrets versions access latest --secret="$secret" --project="$LSK_GCP_PROJECT_ID")"
  updated="$(printf '%s' "$current" | python3 scripts/gcp/set-demo-password-secret.py)"
  tmp="$(mktemp)"
  printf '%s' "$updated" > "$tmp"
  gcloud secrets versions add "$secret" --data-file="$(cygpath -m "$tmp")" --project="$LSK_GCP_PROJECT_ID" >/dev/null
  rm -f "$tmp"
  unset current updated
done
echo "demo password set in all seven databases and Secret Manager (no other rows changed)"
