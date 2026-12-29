# AWS deployment identity: bootstrap, profile and cleanup

Status: generated for review. **Not executed.** IAM changes happen only after the owner approves the rendered policies.

## What is created (with `--apply`)

| Object | Type | Purpose |
|---|---|---|
| `LSKCashToOrderDeploymentPolicy` | customer managed policy | Infrastructure permissions: discovery, network, container registry, EKS |
| `LSKCashToOrderDeploymentPolicy-Data` | customer managed policy | RDS, KMS, Secrets Manager, S3 project buckets, Terraform state bucket, ACM, Budgets, logs |
| `LSKCashToOrderDeploymentPolicy-IAM` | customer managed policy | Role management limited to project roles, boundary requirement, guardrails |
| `lsk-development-role-boundary` | customer managed policy | Permissions boundary capping every pod and platform role |
| `lsk-cash-to-order-deployment` | IAM role | The deployment identity (trusts only `aiengineer`, 4-hour maximum session, no access keys) |
| `LSKCashToOrderAssumeDeploymentRole` | customer managed policy attached to `aiengineer` | Allows assuming the deployment role and nothing else. Customer managed, not inline: the user's inline policy quota (2,048 bytes in total) is already exceeded. |

Nothing existing is modified. The preflight policy `LSKCashToOrderPreflight` is not touched (see "Cleanup").

## Review before approval

Rendered copies are written to `~/.lsk-config/iam/` (outside the repository). Templates use `__ACCOUNT_ID__` and `__REGION__`; nothing account-specific is committed.

Key controls:
- **Region:** project-created resources are limited to `us-east-2` by `aws:RequestedRegion`.
- **Project tag:** creation requires `project = lsk` on resources that accept tags; modification and deletion require the same resource tag.
- **Names:** roles, buckets, secrets, databases, clusters and budgets must start with `lsk-development`.
- **Privilege escalation:** pod and platform roles can be created only with the boundary attached. The boundary caps their permissions, including inline policies. EKS cluster and node roles are not given a boundary in this design. AWS allows one (eksctl exposes `serviceRolePermissionsBoundary`), but a boundary intersects with the attached managed policies, so it would have to allow every action those policies need. That is a design cost, not a service prohibition, and it is recorded as an option in docs/aws/IAM_SECURITY_REVIEW.md. Until it is written, the deployment role may attach only five AWS-managed EKS policies to those roles and may not write inline policies on them.
- **Hard stops:** no organisation, billing or account changes; no IAM users, access keys, login profiles, groups or identity providers.
- **Size:** each policy is below the 6,144 non-whitespace character limit (checked by `check_policies.py`).

Known limits:
- The Route 53 permissions are read-only. Mode B (writing DNS) is not enabled, so it is not granted.
- Teardown needs `Delete*` on project resources; deleting a non-empty bucket fails unless its objects are removed first.

## Verification order

1. Dry run: `LSK_AWS_ACCOUNT_ID=<account> infrastructure/aws/bootstrap-iam/bootstrap-aws-iam.sh`
2. After approval: `... bootstrap-aws-iam.sh --apply`
3. CLI profile (below), then `verify-aws-permissions.sh`.

## CLI profile (`cash-to-order-aws`)

The profile assumes the deployment role using the existing `default` credentials. No access key is created.

```bash
aws configure set role_arn arn:aws:iam::<account>:role/lsk-cash-to-order-deployment --profile cash-to-order-aws
aws configure set source_profile default --profile cash-to-order-aws
aws configure set region us-east-2 --profile cash-to-order-aws
aws configure set duration_seconds 14400 --profile cash-to-order-aws
```

Check: `aws --profile cash-to-order-aws sts get-caller-identity` must show `assumed-role/lsk-cash-to-order-deployment`.

On this machine the AWS CLI needs the trust bundle (see `docs/aws/PLANNING.md`): set `AWS_CA_BUNDLE` to the PEM bundle; never disable verification.

## Cleanup

Run only with approval. Order matters: detach before delete.

```bash
aws iam detach-user-policy --user-name aiengineer --policy-arn arn:aws:iam::<account>:policy/LSKCashToOrderAssumeDeploymentRole
aws iam delete-policy --policy-arn arn:aws:iam::<account>:policy/LSKCashToOrderAssumeDeploymentRole
aws iam detach-role-policy --role-name lsk-cash-to-order-deployment --policy-arn arn:aws:iam::<account>:policy/LSKCashToOrderDeploymentPolicy
aws iam detach-role-policy --role-name lsk-cash-to-order-deployment --policy-arn arn:aws:iam::<account>:policy/LSKCashToOrderDeploymentPolicy-Data
aws iam detach-role-policy --role-name lsk-cash-to-order-deployment --policy-arn arn:aws:iam::<account>:policy/LSKCashToOrderDeploymentPolicy-IAM
aws iam delete-role --role-name lsk-cash-to-order-deployment
aws iam delete-policy --policy-arn arn:aws:iam::<account>:policy/LSKCashToOrderDeploymentPolicy
aws iam delete-policy --policy-arn arn:aws:iam::<account>:policy/LSKCashToOrderDeploymentPolicy-Data
aws iam delete-policy --policy-arn arn:aws:iam::<account>:policy/LSKCashToOrderDeploymentPolicy-IAM
aws iam delete-policy --policy-arn arn:aws:iam::<account>:policy/lsk-development-role-boundary
```

Delete the `cash-to-order-aws` profile from `~/.aws/config`. Delete `~/.lsk-config/iam/` when no longer needed.

Remove the temporary `LSKCashToOrderPreflight` inline policy from `aiengineer` only after `verify-aws-permissions.sh` passes (it was added for read-only preflight).
