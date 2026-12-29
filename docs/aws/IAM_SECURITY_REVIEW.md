# IAM security review: AWS deployment identity (development)

Status: review complete for the templates in `infrastructure/aws/bootstrap-iam/`. **No IAM resource has been created or changed.** Bootstrap execution needs explicit approval.

## 0. Update: validation and Finding 3 (this revision)

- **Access Analyzer (IDENTITY_POLICY) on all four identity policies:** no errors remain. Fixed: four non-existent Budgets actions removed; wildcard `ec2:Delete*` and `elasticloadbalancing:*` replaced with explicit lists so tag conditions apply to actions that support them; route and association actions moved to a region-scoped statement. Remaining suggestions are REDUNDANT_RESOURCE on S3 object and log-group ARNs, accepted: both forms are needed for object-level and log-stream actions, and the broader ARN covers the narrower one.
- **Access Analyzer (trust policy):** the role trust policy reports MISSING_RESOURCE, which is expected because trust policies carry no Resource element. An equivalent copy with the role ARN as Resource was validated with no findings.
- The temporary validation grant (`LSKIAMPolicyValidation`) was attached for validation only and has been detached and deleted. It was a customer-managed policy, not the inline policy requested, because the user's inline policy size quota (2,048 bytes) was exceeded.
- **Finding 3 (Pod Identity association):** AWS documents that creating a Pod Identity association requires `iam:PassRole` on the role, with `iam:PassedToService = pods.eks.amazonaws.com`. The deployment policy allows PassRole only on project-named roles and only for those services. The risk is mitigated by design. It is **not yet verified** by simulation, because the deployment role does not exist yet. Verification (no cluster needed): after bootstrap, simulate `iam:PassRole` on a non-project role (for example a MediNotes role) with `iam:PassedToService = pods.eks.amazonaws.com`, expecting an implicit or explicit deny, and on a project role, expecting allow. No EKS cluster is created until this passes.

## 1. What was checked

- Rendered copies (`~/.lsk-config/iam/`, outside the repository) compared with the templates after normalising the account and region: all six files match.
- Policy size: each policy is below the 6,144 non-whitespace character limit (`check_policies.py`).
- IAM Access Analyzer validation: **not run**. The deploying identity is not authorised for `access-analyzer:ValidatePolicy` (AccessDenied). Not worked around. Run it after the owner grants that permission, or from an identity that has it.
- Policy simulation against the deployment role: **not possible yet** because the role does not exist. `verify-aws-permissions.sh` runs it after bootstrap.

## 2. Effective permissions (summary)

| Area | Granted to the deployment role | Scope |
|---|---|---|
| Read and discovery | Describe/List/Get for the services in use, cost-tag listing, quotas | All resources (reads only) |
| Network | VPC, subnets, route tables, internet and NAT gateways, addresses, security groups, launch templates | Region `us-east-2`; create requires `project=lsk` tag; modify and delete require the same tag on the resource |
| Container registry | Create and manage repositories under `lsk/*`; push and pull images | Region; repository name prefix |
| EKS | Create, update and delete the development cluster, node group, add-ons and Pod Identity associations | Names `lsk-development*`; region |
| RDS | Create, modify, stop, start, snapshot and delete instances, subnet groups, parameter groups | Names `lsk-development-*`; region |
| KMS | Create keys (tagged `project=lsk`); manage keys tagged `project=lsk`; grants for AWS resources only | Region; tags |
| Secrets Manager | Create, write, read and delete secrets under `lsk-development/*` | Name prefix; region |
| S3 | Create and configure buckets `lsk-development-*`; delete objects in them; state bucket and lock object | Name prefix; region; public ACLs explicitly denied |
| ACM | Request and delete certificates; tags | Region |
| Budgets | Create, modify and delete budgets `lsk-development-*` | Name prefix |
| Logs | Log groups `/aws/eks/lsk-development*` and `/aws/rds/instance/lsk-development*` | Name prefix |
| IAM | Create roles only as `lsk-development-*-pod`, the three platform roles (with the boundary), and the two EKS service roles (without it); delete and update inline policies on `lsk-development-*`; attach only an allowlist of managed policies; pass project roles only to the named services; create only the named service-linked roles | Role names; boundary; allowlist |

Hard stops (explicit deny): organisations, account, billing, IAM users, access keys, console passwords, groups, MFA devices, identity providers, account password policy.

Not granted: `AdministratorAccess`, `iam:*`, `sts:AssumeRole` on any role, any action on MediNotes, Digital Twin or other unrelated resources.

## 3. Findings and compensating controls

| # | Finding | Severity | Control in place | Residual risk |
|---|---|---|---|---|
| 1 | Permissions boundary is not applied to the EKS cluster and node roles | Medium | Attach only the five AWS-managed EKS policies to those roles; deny inline policies and other attachments on them; name-restricted (`lsk-development-eks-*`) | Those roles can be created with any trust policy. A trust policy can name an external principal, but the role's permissions stay limited to the allowlisted managed policies. |
| 2 | Pod and platform roles accept any trust policy at creation | Medium | Boundary caps their permissions, including inline policies; name restriction; the deployment role has no `sts:AssumeRole`, so it cannot use those roles itself | A trust policy could name another principal. The boundary still caps what that principal gets. |
| 3 | Pod Identity association could bind a project service account to a role outside the project | **High if unverified** | The deployment role may pass only project roles, and only to the named services. Whether Pod Identity association creation checks `iam:PassRole` is **not verified**. | Verify after bootstrap: simulate `iam:PassRole` on a non-project role with `iam:PassedToService = pods.eks.amazonaws.com` (expect deny) and confirm no association can name a non-project role. If it can, add a deny on associations for non-project role ARNs before development use. |
| 4 | Deployment role can read the database master secret | Low | Needed to bootstrap database roles; secret scoped to `lsk-development/*` | Accepted for development. |
| 5 | Tags are the boundary between this project and other resources | Medium | Modify and delete require `project=lsk` on the resource. Tags are set by the same identity, so tags protect other projects but do not stop the deployer from tagging its own resources. | Any resource that is wrongly tagged `project=lsk` becomes modifiable. Inventory tags before apply (none found in preflight). |
| 6 | Terraform state holds generated passwords | Medium | State bucket is encrypted, versioned, public access blocked; deployment role is the only grant | Add a bucket policy limiting access to the deployment role and the account break-glass role, and document it. |
| 7 | Policy evaluation of the EBS CSI managed policy under the boundary | Low (unverified) | Boundary allows the volume actions the driver uses, with tag conditions | The managed EBS policy may need an action not in the boundary; EBS volumes would then fail. Verify with live volume test after deployment. |
| 8 | Cluster creator is cluster administrator | Accepted | Standard EKS behaviour; the creating identity is the deployment role | Anyone with the deployment role can run any Kubernetes command on the development cluster. Acceptable for a single-owner environment. |

## 4. Bug found and corrected in this review

- The boundary's service-linked role permission carried a resource-tag condition that a create call can never satisfy, so the Load Balancer Controller could not create its service-linked role. It is now a separate statement limited to `elasticloadbalancing.amazonaws.com`.

## 5. Permissions boundary for EKS roles: investigation

- Is it an AWS limitation? **No.** AWS supports a permissions boundary on a service role. eksctl exposes it as `serviceRolePermissionsBoundary` for the cluster role, and `instanceRolePermissionsBoundary` for nodes (documentation: https://docs.aws.amazon.com/eks/latest/eksctl/iam-permissions-boundary.html). The effective permissions of any role are the intersection of its identity policies and its boundary (https://docs.aws.amazon.com/eks/latest/userguide/security-iam.html).
- Is it a Terraform module limitation? **No.** The EKS module does not set a boundary, and `aws_iam_role` accepts `permissions_boundary`.
- Is it a limitation of this implementation? **Yes.** The earlier statement that EKS roles cannot take a boundary was my design assumption, not a fact. The real cost: the boundary must allow every action in the five managed EKS policies (EC2 network interfaces and load balancer actions for the cluster role; EC2 and ECR actions for nodes). That boundary is larger than the other boundary and has not been written or tested.
- Recommendation: keep the compensating controls for development. Write and test a boundary for the EKS roles from the managed policies' actions before any production use.

## 6. Decision requested

Approve the bootstrap (`infrastructure/aws/bootstrap-iam/bootstrap-aws-iam.sh --apply`). It creates the five customer managed policies (four deployment policies and the assume-role policy), the role, and attaches the assume-role policy to `aiengineer`. It was changed from an inline policy because the user's inline quota is exceeded. Before apply, the owner should confirm:
- The development project tag `project = lsk` will be used on all project resources.
- Finding 3 is verified after bootstrap, before any cluster is created.
- The temporary `LSKCashToOrderPreflight` policy is removed only after `verify-aws-permissions.sh` passes.
