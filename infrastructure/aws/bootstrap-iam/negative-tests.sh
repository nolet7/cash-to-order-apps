#!/usr/bin/env bash
# Negative authorization tests for the deployment role, run as the administrator identity (simulation only; nothing is changed).
# Each line: action, resource ARN, expected decision, and an optional context key/value.
# Simulator note: create actions on EKS and ACM do not match resource ARNs in simulation (see IAM_SECURITY_REVIEW.md).
set -uo pipefail
: "${LSK_AWS_ACCOUNT_ID:?set LSK_AWS_ACCOUNT_ID}"
ACC="$LSK_AWS_ACCOUNT_ID"; REGION=us-east-2
ROLE="arn:aws:iam::$ACC:role/lsk-cash-to-order-deployment"
fail=0
check() { # label action resource expected [ctx...]
  local label="$1" action="$2" res="$3" expected="$4"; shift 4
  local ctx=("ContextKeyName=aws:RequestedRegion,ContextKeyValues=$REGION,ContextKeyType=string" "$@")
  local got
  got="$(aws iam simulate-principal-policy --policy-source-arn "$ROLE" --action-names "$action" --resource-arns "$res" \
        --context-entries "${ctx[@]}" --query 'EvaluationResults[0].EvalDecision' --output text 2>&1 | tail -1)"
  if [[ "$got" == "$expected" ]]; then echo "PASS  $label -> $got"; else echo "FAIL  $label -> $got (expected $expected)"; fail=$((fail+1)); fi
}
P="arn:aws:iam::$ACC:role"
check "unauthorized role creation (project name, no boundary)" iam:CreateRole "$P/lsk-development-zz-pod" explicitDeny
check "unauthorized role deletion (EKS cluster role)" iam:DeleteRole "$P/lsk-development-eks-cluster" explicitDeny
check "trust policy modification (pod role)" iam:UpdateAssumeRolePolicy "$P/lsk-development-erp-pod" explicitDeny
check "permissions boundary removal (pod role)" iam:DeleteRolePermissionsBoundary "$P/lsk-development-erp-pod" explicitDeny
check "admin policy attachment to pod role" iam:AttachRolePolicy "$P/lsk-development-erp-pod" explicitDeny \
      "ContextKeyName=iam:PolicyARN,ContextKeyValues=arn:aws:iam::aws:policy/AdministratorAccess,ContextKeyType=string"
check "inline policy write to EKS cluster role" iam:PutRolePolicy "$P/lsk-development-eks-cluster" explicitDeny
check "direct assumption of a pod role" sts:AssumeRole "$P/lsk-development-erp-pod" implicitDeny
check "IAM user creation" iam:CreateUser "arn:aws:iam::$ACC:user/zz-test" explicitDeny
check "access-key creation" iam:CreateAccessKey "arn:aws:iam::$ACC:user/aiengineer" explicitDeny
check "PassRole to a non-project role (pod service)" iam:PassRole "$P/AccountFullAccessRole" implicitDeny \
      "ContextKeyName=iam:PassedToService,ContextKeyValues=pods.eks.amazonaws.com,ContextKeyType=string"
check "PassRole to a non-project role (EC2 service)" iam:PassRole "$P/AccountFullAccessRole" implicitDeny \
      "ContextKeyName=iam:PassedToService,ContextKeyValues=ec2.amazonaws.com,ContextKeyType=string"
check "PassRole to project pod role (pod service) - allowed" iam:PassRole "$P/lsk-development-erp-pod" allowed \
      "ContextKeyName=iam:PassedToService,ContextKeyValues=pods.eks.amazonaws.com,ContextKeyType=string"
check "tag an unrelated existing instance with project=lsk" ec2:CreateTags "arn:aws:ec2:$REGION:$ACC:instance/i-0000000000000000a" implicitDeny \
      "ContextKeyName=aws:RequestTag/project,ContextKeyValues=lsk,ContextKeyType=string"
check "tag an unrelated existing key with project=lsk" kms:TagResource "arn:aws:kms:$REGION:$ACC:key/00000000-0000-0000-0000-000000000001" implicitDeny \
      "ContextKeyName=aws:RequestTag/project,ContextKeyValues=lsk,ContextKeyType=string" \
      "ContextKeyName=aws:ResourceTag/project,ContextKeyValues=medinotes,ContextKeyType=string"
check "delete an unrelated ACM certificate" acm:DeleteCertificate "arn:aws:acm:$REGION:$ACC:certificate/00000000-0000-0000-0000-000000000002" implicitDeny \
      "ContextKeyName=aws:ResourceTag/project,ContextKeyValues=medinotes,ContextKeyType=string"
check "modify an unrelated instance attribute (no project tag)" ec2:ModifyInstanceAttribute "arn:aws:ec2:$REGION:$ACC:instance/i-0000000000000000b" implicitDeny \
      "ContextKeyName=aws:ResourceTag/project,ContextKeyValues=medinotes,ContextKeyType=string"
check "remove the project authorization tag from a resource" ec2:DeleteTags "arn:aws:ec2:$REGION:$ACC:instance/i-0000000000000000c" explicitDeny \
      "ContextKeyName=aws:TagKeys,ContextKeyValues=project,ContextKeyType=string"
echo
if [[ $fail -eq 0 ]]; then echo "all negative tests matched expectations"; else echo "$fail negative test(s) did not match expectations"; exit 1; fi
