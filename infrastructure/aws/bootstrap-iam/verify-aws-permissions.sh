#!/usr/bin/env bash
# Verify the deployment role: identity, policy simulation (allow and deny expectations), and read-only live calls.
# Uses the cash-to-order-aws profile. Read-only: creates nothing. Exits non-zero on any unexpected result.
#
# Usage: LSK_AWS_ACCOUNT_ID=<account> infrastructure/aws/bootstrap-iam/verify-aws-permissions.sh
# Note: policy simulation cannot supply permissions-boundary context, so iam:CreateRole is checked in the live review,
# not here. A simulation mismatch is reported for investigation; it is not by itself proof of a policy error.
set -uo pipefail

: "${LSK_AWS_ACCOUNT_ID:?set LSK_AWS_ACCOUNT_ID from local configuration (not committed)}"
REGION="${LSK_AWS_REGION:-us-east-2}"
PROFILE="${LSK_AWS_PROFILE:-cash-to-order-aws}"
ROLE_ARN="arn:aws:iam::${LSK_AWS_ACCOUNT_ID}:role/lsk-cash-to-order-deployment"
failures=0

pass() { echo "PASS  $*"; }
fail() { echo "FAIL  $*"; failures=$((failures + 1)); }

echo "== identity"
who="$(aws --profile "$PROFILE" --region "$REGION" sts get-caller-identity --query Arn --output text 2>&1)"
if [[ "$who" == *"assumed-role/lsk-cash-to-order-deployment/"* ]]; then
  pass "running as the deployment role: $who"
else
  fail "not running as the deployment role (got: $who)"
fi

simulate() { # expected action
  local action="$1" expected="$2" decision
  decision="$(aws --profile "$PROFILE" iam simulate-principal-policy \
    --policy-source-arn "$ROLE_ARN" --action-names "$action" \
    --context-entries "ContextKeyName=aws:RequestedRegion,ContextKeyValues=${REGION},ContextKeyType=string" \
                      "ContextKeyName=aws:RequestTag/project,ContextKeyValues=lsk,ContextKeyType=string" \
    --query 'EvaluationResults[0].EvalDecision' --output text 2>&1)"
  if [[ "$decision" == "$expected" ]]; then
    pass "simulate $action -> $decision"
  else
    fail "simulate $action -> $decision (expected $expected)"
  fi
}

echo "== policy simulation (allowed for project work)"
simulate ec2:CreateVpc allowed
simulate eks:CreateCluster allowed
simulate rds:CreateDBInstance allowed
simulate ecr:CreateRepository allowed
simulate s3:CreateBucket allowed
simulate kms:CreateKey allowed
simulate secretsmanager:CreateSecret allowed
simulate acm:RequestCertificate allowed
simulate budgets:CreateBudget allowed

echo "== policy simulation (must be denied)"
simulate iam:CreateUser explicitDeny
simulate iam:CreateAccessKey explicitDeny
simulate organizations:CreateAccount explicitDeny
simulate account:CloseAccount explicitDeny

echo "== live read-only calls"
live() { # label command...
  local label="$1"; shift
  if "$@" >/dev/null 2>&1; then pass "$label"; else fail "$label"; fi
}
live "ec2 describe-availability-zones" aws --profile "$PROFILE" --region "$REGION" ec2 describe-availability-zones
live "eks list-clusters" aws --profile "$PROFILE" --region "$REGION" eks list-clusters
live "rds describe-db-instances" aws --profile "$PROFILE" --region "$REGION" rds describe-db-instances
live "secretsmanager list-secrets" aws --profile "$PROFILE" --region "$REGION" secretsmanager list-secrets
live "ecr describe-repositories" aws --profile "$PROFILE" --region "$REGION" ecr describe-repositories
live "service-quotas get-service-quota (vCPU)" aws --profile "$PROFILE" --region "$REGION" service-quotas get-service-quota --service-code ec2 --quota-code L-1216C47A
live "budgets describe-budgets" aws --profile "$PROFILE" budgets describe-budgets --account-id "$LSK_AWS_ACCOUNT_ID"
live "ce list-cost-allocation-tags" aws --profile "$PROFILE" --region us-east-1 ce list-cost-allocation-tags

echo
if [[ $failures -eq 0 ]]; then
  echo "verification passed"
else
  echo "verification failed: $failures unexpected result(s). Do not proceed to apply."
  exit 1
fi
