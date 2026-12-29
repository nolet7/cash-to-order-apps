#!/usr/bin/env bash
# Bootstrap the dedicated deployment role for the cash-to-order development environment (Git Bash / UCRT64 compatible).
#
# DRY RUN BY DEFAULT: prints every IAM call it would make and writes the rendered policies to a protected folder outside
# the repository. Pass --apply only after the owner has approved the rendered policies.
#
# Creates: three customer managed deployment policies, the permissions boundary, one role (lsk-cash-to-order-deployment),
# and one inline policy on the deploying user that allows assuming that role only.
# Creates no access keys. Changes no existing policy, role, user, SCP or MediNotes/Digital Twin resource.
#
# Usage:  LSK_AWS_ACCOUNT_ID=<account> infrastructure/aws/bootstrap-iam/bootstrap-aws-iam.sh            (dry run)
#         LSK_AWS_ACCOUNT_ID=<account> infrastructure/aws/bootstrap-iam/bootstrap-aws-iam.sh --apply    (after approval)
set -euo pipefail

: "${LSK_AWS_ACCOUNT_ID:?set LSK_AWS_ACCOUNT_ID from local configuration (not committed)}"
REGION="${LSK_AWS_REGION:-us-east-2}"
MODE="${1:-dry-run}"
ROLE="lsk-cash-to-order-deployment"
DEPLOYER="aiengineer"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${LSK_IAM_OUT:-$HOME/.lsk-config/iam}"

caller="$(aws sts get-caller-identity --query '[Account,Arn]' --output text)"
case "$caller" in
  "$LSK_AWS_ACCOUNT_ID"*) ;;
  *) echo "refusing: caller ($caller) is not account $LSK_AWS_ACCOUNT_ID" >&2; exit 1 ;;
esac
echo "caller: $caller"

mkdir -p "$OUT"
chmod 700 "$OUT" 2>/dev/null || true
for f in trust-policy.json assume-role-policy.json deployment-policy.json deployment-policy-data.json \
         deployment-policy-iam.json role-boundary-policy.json; do
  sed -e "s/__ACCOUNT_ID__/${LSK_AWS_ACCOUNT_ID}/g" -e "s/__REGION__/${REGION}/g" "$HERE/$f" > "$OUT/$f"
done
echo "rendered policies (review these): $OUT"

run() {
  if [[ "$MODE" == "--apply" ]]; then
    "$@"
  else
    echo "DRY-RUN: $*"
  fi
}

create_policy() {
  local name="$1" file="$2"
  if aws iam get-policy --policy-arn "arn:aws:iam::${LSK_AWS_ACCOUNT_ID}:policy/${name}" >/dev/null 2>&1; then
    echo "exists, not changed: ${name}"
  else
    run aws iam create-policy --policy-name "$name" --policy-document "file://$(cygpath -m "$OUT")/$file" \
      --tags Key=project,Value=lsk --output text --query 'Policy.Arn'
  fi
}

create_policy LSKCashToOrderDeploymentPolicy deployment-policy.json
create_policy LSKCashToOrderDeploymentPolicy-Data deployment-policy-data.json
create_policy LSKCashToOrderDeploymentPolicy-IAM deployment-policy-iam.json
create_policy lsk-development-role-boundary role-boundary-policy.json

if aws iam get-role --role-name "$ROLE" >/dev/null 2>&1; then
  echo "exists, not changed: role ${ROLE}"
else
  run aws iam create-role --role-name "$ROLE" \
    --assume-role-policy-document "file://$(cygpath -m "$OUT")/trust-policy.json" \
    --max-session-duration 14400 --tags Key=project,Value=lsk
fi

for name in LSKCashToOrderDeploymentPolicy LSKCashToOrderDeploymentPolicy-Data LSKCashToOrderDeploymentPolicy-IAM; do
  run aws iam attach-role-policy --role-name "$ROLE" --policy-arn "arn:aws:iam::${LSK_AWS_ACCOUNT_ID}:policy/${name}"
done

# Customer managed and attached, not inline: the user's inline policy quota (2,048 bytes in total) is already exceeded.
create_policy LSKCashToOrderAssumeDeploymentRole assume-role-policy.json
run aws iam attach-user-policy --user-name "$DEPLOYER" \
  --policy-arn "arn:aws:iam::${LSK_AWS_ACCOUNT_ID}:policy/LSKCashToOrderAssumeDeploymentRole"

if [[ "$MODE" != "--apply" ]]; then
  echo "dry run complete. Nothing was changed. Re-run with --apply after approval."
else
  echo "bootstrap applied. Next: scripts/aws/verify-aws-permissions.sh, then configure the CLI profile (see README-iam.md)."
fi
