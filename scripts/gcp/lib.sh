# Shared helpers for the GCP scripts. Sourced, not executed.
# Configuration is read from protected local files outside the repository: $LSK_CONFIG_DIR/gcp-environment.env (KEY=VALUE).
# Nothing secret is defined in this file or in the repository.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LSK_CONFIG_DIR="${LSK_CONFIG_DIR:-$HOME/.lsk-config}"
LSK_PLANS_DIR="${LSK_PLANS_DIR:-$HOME/.lsk-plans}"
mkdir -p "$LSK_PLANS_DIR"

# Values set explicitly in the environment win over the protected file, so one-off overrides work.
LSK_OVERRIDABLE="LSK_GCP_PROJECT_ID LSK_GCP_REGION LSK_GCP_ZONE LSK_CLUSTER LSK_ENV LSK_DOMAIN LSK_IMAGE_TAG LSK_DEMO_PASSWORD_FILE"
declare -A lsk_explicit=()
for lsk_key in $LSK_OVERRIDABLE; do
  if [[ -n "${!lsk_key-}" ]]; then lsk_explicit[$lsk_key]="${!lsk_key}"; fi
done
if [[ -f "$LSK_CONFIG_DIR/gcp-environment.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  . "$LSK_CONFIG_DIR/gcp-environment.env"
  set +a
fi
for lsk_key in "${!lsk_explicit[@]}"; do
  printf -v "$lsk_key" '%s' "${lsk_explicit[$lsk_key]}"
  export "$lsk_key"
done

: "${LSK_GCP_PROJECT_ID:?set LSK_GCP_PROJECT_ID or create $LSK_CONFIG_DIR/gcp-environment.env (see scripts/gcp/config.example.env)}"
: "${LSK_GCP_REGION:=us-central1}"
: "${LSK_GCP_ZONE:=us-central1-a}"
: "${LSK_CLUSTER:=lsk-development}"
: "${LSK_ENV:=development}"
: "${LSK_IMAGE_TAG:=$(git -C "$ROOT" rev-parse --short HEAD)}"
: "${LSK_DEMO_PASSWORD_FILE:=$LSK_CONFIG_DIR/gcp-demo-password.txt}"
: "${LSK_DOMAIN:=tech-reliant.com}"
export LSK_GCP_PROJECT_ID LSK_GCP_REGION LSK_GCP_ZONE LSK_CLUSTER LSK_ENV LSK_IMAGE_TAG LSK_DOMAIN LSK_LOCATION="$LSK_GCP_ZONE"

APPS="erp wms tms crm knowledge analytics edi"
ENV_DIR="$ROOT/infrastructure/gcp/environments/$LSK_ENV"

say() { printf '\n== %s\n' "$*"; }
die() { echo "error: $*" >&2; exit 1; }

# Runs Terraform in the pinned container for this environment (see scripts/gcp/tf.sh).
tf() { bash "$ROOT/scripts/gcp/tf.sh" "$LSK_ENV" "$@"; }

# Sets TF_VAR_demo_password from the protected file, if present. The value is never printed.
load_demo_password() {
  if [[ -f "$LSK_DEMO_PASSWORD_FILE" ]]; then
    TF_VAR_demo_password="$(head -n 1 "$LSK_DEMO_PASSWORD_FILE" | tr -d '\r')"
    export TF_VAR_demo_password
  fi
}

# wait_until <timeout-seconds> <interval-seconds> <command...>: bounded polling, never a fixed sleep.
wait_until() {
  local timeout="$1" interval="$2"; shift 2
  local waited=0
  until "$@" >/dev/null 2>&1; do
    if (( waited >= timeout )); then return 1; fi
    sleep "$interval"
    waited=$((waited + interval))
  done
}

# Public A record for a host, read from a public resolver through Windows (Resolve-DnsName).
public_a_record() {
  powershell -NoProfile -Command "(Resolve-DnsName '$1' -Server 8.8.8.8 -Type A -ErrorAction SilentlyContinue | Where-Object { \$_.Type -eq 'A' } | Select-Object -First 1).IPAddress" 2>/dev/null | tr -d '\r'
}

# Reserved global static address for an application (created by Terraform).
reserved_ip() {
  gcloud compute addresses describe "lsk-${LSK_ENV}-$1-ingress" --global --project "$LSK_GCP_PROJECT_ID" --format='value(address)' 2>/dev/null
}
