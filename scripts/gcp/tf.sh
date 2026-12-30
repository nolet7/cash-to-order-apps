#!/usr/bin/env bash
# Run Terraform in the pinned container (default hashicorp/terraform:1.10).
# Why a container: on machines whose network is intercepted by local TLS inspection, the host Terraform cannot fetch providers.
# The container uses the same verified TLS path as the other tooling, and TLS verification is never disabled.
# Credentials: the user's application-default credentials are mounted read-only. The demo password is passed by name
# (-e TF_VAR_demo_password), so its value never appears in a command line.
# Usage: scripts/gcp/tf.sh <development|production> <terraform args...>
set -euo pipefail
export MSYS_NO_PATHCONV=1

env_name="${1:?usage: tf.sh <development|production> <terraform args...>}"
shift
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
IMAGE="${LSK_TF_IMAGE:-hashicorp/terraform:1.10}"
ADC_DIR="${LSK_ADC_DIR:-$HOME/AppData/Roaming/gcloud}"
[[ -f "$ADC_DIR/application_default_credentials.json" ]] || { echo "missing application-default credentials in $ADC_DIR (run gcloud auth application-default login)" >&2; exit 1; }

infra="$(cygpath -m "$ROOT/infrastructure/gcp")"
adc="$(cygpath -m "$ADC_DIR")"
env_args=(-e GOOGLE_APPLICATION_CREDENTIALS=/gcloud/application_default_credentials.json)
[[ -n "${TF_VAR_demo_password:-}" ]] && env_args+=(-e TF_VAR_demo_password)

exec docker run --rm -i "${env_args[@]}" \
  -v "$infra:/work" -v "$adc:/gcloud:ro" \
  -w "/work/environments/$env_name" "$IMAGE" "$@"
