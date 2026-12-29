#!/usr/bin/env bash
# Verify the tools, the AWS identity and the approved account before any plan or apply.
# Stops on the first failure. Does not create anything.
set -euo pipefail

: "${LSK_AWS_ACCOUNT_ID:?Set LSK_AWS_ACCOUNT_ID to the approved AWS account ID}"
: "${LSK_AWS_REGION:=us-east-2}"

require() {
  command -v "$1" >/dev/null 2>&1 || { echo "missing tool: $1" >&2; exit 1; }
}

for tool in terraform helm kubectl aws docker jq; do
  require "$tool"
  echo "ok tool: $tool"
done

identity="$(aws sts get-caller-identity --output json)"
account="$(printf '%s' "$identity" | sed -n 's/.*"Account": "\([0-9]*\)".*/\1/p')"
if [[ "$account" != "$LSK_AWS_ACCOUNT_ID" ]]; then
  echo "refusing to continue: active account $account does not match the approved $LSK_AWS_ACCOUNT_ID" >&2
  exit 1
fi
echo "ok account: $account (approved)"
echo "ok region: $LSK_AWS_REGION"

if [[ "${LSK_AWS_REGION}" != "us-east-2" ]]; then
  echo "note: default region is us-east-2; confirm $LSK_AWS_REGION is intended (the ACM certificate must be in the same region as the load balancer)"
fi

terraform version | head -1
helm version --short
echo "preflight passed"
