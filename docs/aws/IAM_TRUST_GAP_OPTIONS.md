# IAM trust gap: options for approval (not executed)

Status: analysis only. Nothing has been created or changed in IAM. The IAM bootstrap and any Terraform apply wait for an explicit option selection.

## 1. The gap in one paragraph

The deployment role `lsk-cash-to-order-deployment` may create roles named `lsk-development-*-pod`, `lsk-development-aws-lb-controller`,
`lsk-development-external-secrets`, `lsk-development-ebs-csi`, `lsk-development-eks-cluster` and `lsk-development-eks-nodes`. IAM does not
constrain the **trust policy** supplied at `CreateRole`: no condition key restricts which principals a new role may trust. The deployer can
therefore create a project-named role that trusts an arbitrary principal, including `*` or an external account. The risk is greatest for the
EKS cluster and node roles, because their managed policies carry account-wide permissions that a permissions boundary on those roles would
limit.

## 2. Root cause

- `iam:CreateRole` is authorised by role name and, for pod and platform roles, by the boundary condition. Neither controls the trust document.
- Terraform (`infrastructure/aws/modules/iam/main.tf`, `eks/main.tf`) creates these roles with the trust documents below, so the deployer is
  the only identity able to create them. That is the design gap: the deployer can choose a different trust document.

## 3. Trust documents

### 3.1 Pod and platform roles (`*-pod`, `aws-lb-controller`, `external-secrets`, `ebs-csi`)

Current, as rendered from `data.aws_iam_policy_document.pod_assume`:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Action": ["sts:AssumeRole", "sts:TagSession"],
      "Effect": "Allow",
      "Principal": { "Service": "pods.eks.amazonaws.com" }
    }
  ]
}
```

Nothing stops the deployer from creating the same name with a different document, for example `"Principal": { "AWS": "*" }`.

### 3.2 EKS cluster role (`lsk-development-eks-cluster`)

Current (`aws_iam_role.cluster`, from `eks/main.tf`):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Action": "sts:AssumeRole",
      "Effect": "Allow",
      "Principal": { "Service": "eks.amazonaws.com" }
    }
  ]
}
```

### 3.3 EKS node role (`lsk-development-eks-nodes`)

Current: the same shape with `"Principal": { "Service": "ec2.amazonaws.com" }`.

## 4. What the trust gap can reach

| Role | Attached permissions | Boundary | If trusted by an unintended principal |
|---|---|---|---|
| `*-pod` (7 application roles) | project-scoped S3, Secrets Manager, KMS | yes, `lsk-development-role-boundary` | Limited to project resources by the boundary |
| `aws-lb-controller` | ELB and EC2 for cluster-tagged resources | yes | Limited to cluster-tagged resources |
| `external-secrets` | Secrets Manager `lsk-development/*` | yes | Limited to project secrets |
| `ebs-csi` | AWS-managed EBS driver policy | yes | Limited by the boundary to cluster-tagged volumes |
| `eks-cluster` | **AWS-managed `AmazonEKSClusterPolicy`** | **no** | Account-wide: `ec2:ModifyInstanceAttribute`, `ec2:CreateSecurityGroup`, `ec2:AuthorizeSecurityGroupIngress`, `ec2:CreateRoute`, `ec2:CreateVolume`, `ec2:DeleteVolume` on `*` |
| `eks-nodes` | `AmazonEKSWorkerNodePolicy`, `AmazonEKS_CNI_Policy`, `AmazonEC2ContainerRegistryReadOnly` | no | Account-wide ENI management; read access to every ECR repository in the account |

The `AmazonEKSClusterPolicy` (current version) includes the account-wide actions listed above on `*`. These are the reasons the EKS roles are
the material exposure. This was read from the managed policy documents on 2026-12-29.

## 5. Escalation path (concrete)

1. An attacker holds the deployer credentials (the only way to create roles).
2. They call `iam:CreateRole` with `lsk-development-eks-cluster` (or `-eks-nodes`) before Terraform does, with a trust document naming an
   external principal they control. Role names are unique, so this works only while the name is free. Once Terraform has created the role, the
   name is taken and the attacker cannot replace it. Under option A the deployer runs the apply, so the window is one apply.
3. They assume the role from outside the account and call `ec2:ModifyInstanceAttribute` on any instance in the account, including MediNotes or
   Digital Twin instances.

For pod roles the same step gives the attacker only the boundary-capped project permissions, so the impact is limited to project resources.
The EKS roles are the material exposure because they are not capped.

## 6. Options

### Option A: accept the residual risk and proceed

- **Configuration:** unchanged.
- **Mitigation:** none beyond existing controls.
- **Terraform impact:** none.
- **Additional IAM permissions:** none.
- **Enterprise production suitability:** **no**. The deployer is both creator and consumer of trust, which is a separation-of-duties failure.
- **Recommendation:** not recommended.

### Option B: pre-create the trust-bearing roles outside the deployer (recommended)

- **Change:** an administrator creates the 12 roles once, with reviewed trust documents and boundaries (cluster and node roles keep their
  managed-policy attachments). The deployer keeps only `iam:PassRole` on those names, plus `iam:GetRole`. Terraform references them with
  `data "aws_iam_role"` instead of creating them.
- **Deployer IAM after change:** remove `iam:CreateRole`, `iam:TagRole`, `iam:PutRolePolicy`, `iam:DeleteRolePolicy`, `iam:AttachRolePolicy` and
  `iam:DetachRolePolicy` on project roles. Terraform attaches nothing to them.
- **Root cause addressed:** the deployer cannot choose a trust document.
- **Trust documents:** as in section 3, plus `Condition` where the service supports it. The pod-role trust can require `aws:SourceAccount`
  (`pods.eks.amazonaws.com` accepts source-account conditions per AWS documentation; to be confirmed in a test association).
- **Terraform impact:** the 12 `aws_iam_role` resources, their inline policies and attachments, and the boundary arguments are removed from
  state and replaced by data sources. The Pod Identity associations, which reference role ARNs, remain in Terraform. Plan changes: about 12 fewer
  resources to add. Teardown does **not** delete the roles; the administrator removes them after teardown (a documented manual step).
- **Additional IAM permissions:** none for the deployer. One administrator action, which the existing `aiengineer` identity can perform
  (it has IAM full access through its group) but which should be done by a separate identity wherever possible.
- **Enterprise production suitability:** **yes**. This is the standard separation between role administration and role consumption.
- **Residual risk:** an administrator who creates the roles with a wrong trust document. Mitigation: review by Access Analyzer validation before
  creation (`RESOURCE_POLICY`, with the role as resource for the copy) and an external-access check afterwards.

### Option C: permissions boundary on the EKS cluster and node roles

- **Change:** attach a boundary to `eks-cluster` and `eks-nodes` that allows only the actions their managed policies need, scoped by the
  project tag or the cluster tag where the action supports it. A boundary intersects with the attached managed policies, so an action missing
  from the boundary is denied.
- **Root cause addressed:** no. This **caps the damage** of a hijacked EKS role; it does not stop the trust document being chosen. It is a
  compensating control, and it should be combined with B.
- **Boundary draft (illustrative, not yet tested):**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ClusterTaggedNetworking",
      "Effect": "Allow",
      "Action": ["ec2:CreateSecurityGroup", "ec2:CreateTags", "ec2:AuthorizeSecurityGroupIngress",
                 "ec2:RevokeSecurityGroupIngress", "ec2:DeleteSecurityGroup", "ec2:CreateRoute", "ec2:DeleteRoute",
                 "ec2:CreateVolume", "ec2:DeleteVolume", "ec2:AttachVolume", "ec2:DetachVolume", "ec2:ModifyVolume",
                 "ec2:ModifyInstanceAttribute", "ec2:CreateNetworkInterface", "ec2:AttachNetworkInterface",
                 "ec2:DeleteNetworkInterface", "ec2:DetachNetworkInterface", "ec2:AssignPrivateIpAddresses",
                 "ec2:UnassignPrivateIpAddresses", "ec2:ModifyNetworkInterfaceAttribute"],
      "Resource": "*",
      "Condition": { "StringEquals": { "aws:ResourceTag/project": "lsk" } }
    },
    {
      "Sid": "ReadOnlyEksDiscovery",
      "Effect": "Allow",
      "Action": ["ec2:Describe*", "autoscaling:DescribeAutoScalingGroups", "eks:DescribeCluster", "ecr:GetAuthorizationToken",
                 "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability", "ecr:DescribeRepositories",
                 "ecr:DescribeImages", "ecr:ListImages"],
      "Resource": "*"
    }
  ]
}
```

  Note the create actions carry no resource tag yet, so the first statement must use `aws:RequestTag` for creates. The draft is incomplete
  on purpose: it must be simulated against each managed policy (`simulate-custom-policy`) before use, because a missing action silently breaks
  cluster creation.
- **Terraform impact:** `permissions_boundary` added to two role resources. If option B is chosen, the boundary is set by the administrator
  instead.
- **Additional IAM permissions:** none for the deployer; the administrator sets the boundary.
- **Enterprise production suitability:** yes, as a compensating control. It must be tested before use, and every new EKS feature may need an
  action added.

### Option D: detective control and trust verification (complement)

- **Change:** an IAM Access Analyzer external-access analyzer in us-east-2 (owner-created, account scope) reports any role trusted by a principal
  outside the project's expected set. Pair with an AWS Config rule or a scheduled `list-roles` check that flags any `lsk-development-*` role
  whose trust is not the reviewed document.
- **Root cause addressed:** no. It detects after the fact.
- **Terraform impact:** none.
- **Additional IAM permissions:** the analyzer needs owner-level permissions to create; the deployer does not need any.
- **Enterprise production suitability:** yes as a detective layer. Not sufficient alone.

## 7. Recommendation

Adopt **B** (pre-created roles, deployer limited to `iam:PassRole`), then **C** for the EKS cluster and node roles as defence in depth, and **D**
as an ongoing check. Option A is rejected.

Technical justification: B is the only option that removes the deployer's ability to choose a trust document, which is the root cause. C limits
the blast radius if B's administrator makes a mistake. D detects drift. Together they match standard enterprise practice for workload identity.

## 8. Before and after (deployer policy, statements affected)

Before (`deployment-policy-iam.json`):

```json
{
  "Sid": "CreatePodAndPlatformRolesOnlyWithBoundary",
  "Effect": "Allow",
  "Action": ["iam:CreateRole", "iam:TagRole"],
  "Resource": ["arn:aws:iam::<ACCOUNT>:role/lsk-development-*-pod", "...aws-lb-controller", "...external-secrets", "...ebs-csi"],
  "Condition": { "StringEquals": { "iam:PermissionsBoundary": "arn:aws:iam::<ACCOUNT>:policy/lsk-development-role-boundary" } }
},
{
  "Sid": "CreateEksServiceRolesWithoutBoundary",
  "Effect": "Allow",
  "Action": ["iam:CreateRole", "iam:TagRole"],
  "Resource": ["arn:aws:iam::<ACCOUNT>:role/lsk-development-eks-cluster", "arn:aws:iam::<ACCOUNT>:role/lsk-development-eks-nodes"]
}
```

After option B (both statements removed; no `iam:CreateRole` for any project role remains):

```json
{
  "Sid": "ReadProjectRolesOnly",
  "Effect": "Allow",
  "Action": ["iam:GetRole", "iam:ListAttachedRolePolicies", "iam:ListRolePolicies", "iam:GetRolePolicy"],
  "Resource": "arn:aws:iam::<ACCOUNT>:role/lsk-development-*"
}
```

The `ManageProjectRoleInlinePoliciesAndDelete` and `AttachOnlyApprovedManagedPolicies` statements are removed for the same reason: Terraform
no longer writes to those roles.

## 9. What is not changed by this analysis

- No SCP, no existing role, no MediNotes or Digital Twin policy.
- The temporary validation grant `LSKIAMPolicyValidation` remains until the decision is made.
- `LSKCashToOrderPreflight` remains until deployment role verification passes.
