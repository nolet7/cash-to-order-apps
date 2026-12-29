terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.80" }
  }
}

variable "name" { type = string }

variable "cluster_name" { type = string }

variable "applications" {
  type = map(object({
    namespace       = string
    service_account = string
    bucket_arn      = optional(string)
    kms_key_arn     = string
  }))
  description = "Per-application pod identity: the Kubernetes service account that may assume the role, and at most one bucket it may read and write."
}

variable "tags" {
  type    = map(string)
  default = {}
}

# Caps every pod and platform role (see bootstrap-iam/role-boundary-policy.json). Null until the boundary policy exists.
variable "permissions_boundary_arn" {
  type    = string
  default = null
}

data "aws_iam_policy_document" "pod_assume" {
  statement {
    actions = ["sts:AssumeRole", "sts:TagSession"]
    principals {
      type        = "Service"
      identifiers = ["pods.eks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "app" {
  for_each             = var.applications
  name                 = "${var.name}-${each.key}-pod"
  assume_role_policy   = data.aws_iam_policy_document.pod_assume.json
  permissions_boundary = var.permissions_boundary_arn
  tags                 = var.tags
}

variable "storage_applications" {
  description = "Names of applications that get an object-store policy. Static, so plans do not depend on apply-time ARNs."
  type        = list(string)
  default     = []
}

# Keys come from storage_applications (static), so the plan does not depend on bucket ARNs that exist only after apply.
locals {
  app_storage = { for k in var.storage_applications : k => var.applications[k] }
}

data "aws_iam_policy_document" "app_storage" {
  for_each = local.app_storage
  statement {
    sid       = "ListOwnBucket"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = [each.value.bucket_arn]
  }
  statement {
    sid       = "ReadWriteOwnObjects"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:GetObjectVersion"]
    resources = ["${each.value.bucket_arn}/*"]
  }
  statement {
    sid       = "UseEncryptionKey"
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey"]
    resources = [each.value.kms_key_arn]
  }
}

resource "aws_iam_role_policy" "app_storage" {
  for_each = data.aws_iam_policy_document.app_storage
  name     = "object-storage"
  role     = aws_iam_role.app[each.key].id
  policy   = each.value.json
}

resource "aws_eks_pod_identity_association" "app" {
  for_each        = var.applications
  cluster_name    = var.cluster_name
  namespace       = each.value.namespace
  service_account = each.value.service_account
  role_arn        = aws_iam_role.app[each.key].arn
  tags            = var.tags
}

output "role_arns" {
  value = { for k, r in aws_iam_role.app : k => r.arn }
}

# Platform roles. The add-on script installs these controllers; without these roles they have no AWS permissions.
# Each role is bound to exactly one service account by a Pod Identity association.

data "aws_caller_identity" "platform" {}

locals {
  platform_account = data.aws_caller_identity.platform.account_id
}

resource "aws_iam_role" "lb_controller" {
  name                 = "${var.name}-aws-lb-controller"
  assume_role_policy   = data.aws_iam_policy_document.pod_assume.json
  permissions_boundary = var.permissions_boundary_arn
  tags                 = var.tags
}

# Scoped to resources this cluster created (tag elbv2.k8s.aws/cluster). Features this project does not use (WAF, Shield,
# Cognito) are not granted.
data "aws_iam_policy_document" "lb_controller" {
  statement {
    sid       = "ReadOnlyDiscovery"
    actions   = ["ec2:Describe*", "elasticloadbalancing:Describe*", "acm:ListCertificates", "acm:DescribeCertificate", "iam:ListServerCertificates", "iam:GetServerCertificate"]
    resources = ["*"]
  }
  statement {
    sid       = "ServiceLinkedRole"
    actions   = ["iam:CreateServiceLinkedRole"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "iam:AWSServiceName"
      values   = ["elasticloadbalancing.amazonaws.com"]
    }
  }
  statement {
    sid       = "CreateClusterTaggedResources"
    actions   = ["ec2:CreateSecurityGroup", "ec2:CreateTags", "elasticloadbalancing:CreateLoadBalancer", "elasticloadbalancing:CreateTargetGroup", "elasticloadbalancing:CreateListener", "elasticloadbalancing:CreateRule", "elasticloadbalancing:AddTags"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/elbv2.k8s.aws/cluster"
      values   = [var.cluster_name]
    }
  }
  statement {
    sid       = "ManageClusterTaggedResources"
    actions   = ["ec2:AuthorizeSecurityGroupIngress", "ec2:RevokeSecurityGroupIngress", "ec2:DeleteSecurityGroup", "elasticloadbalancing:ModifyLoadBalancerAttributes", "elasticloadbalancing:SetIpAddressType", "elasticloadbalancing:SetSecurityGroups", "elasticloadbalancing:SetSubnets", "elasticloadbalancing:ModifyTargetGroup", "elasticloadbalancing:ModifyTargetGroupAttributes", "elasticloadbalancing:DeleteLoadBalancer", "elasticloadbalancing:DeleteTargetGroup", "elasticloadbalancing:ModifyListener", "elasticloadbalancing:DeleteListener", "elasticloadbalancing:ModifyRule", "elasticloadbalancing:DeleteRule", "elasticloadbalancing:RegisterTargets", "elasticloadbalancing:DeregisterTargets", "elasticloadbalancing:RemoveTags", "elasticloadbalancing:SetWebAcl"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/elbv2.k8s.aws/cluster"
      values   = [var.cluster_name]
    }
  }
}

resource "aws_iam_role_policy" "lb_controller" {
  name   = "load-balancer-controller"
  role   = aws_iam_role.lb_controller.id
  policy = data.aws_iam_policy_document.lb_controller.json
}

resource "aws_eks_pod_identity_association" "lb_controller" {
  cluster_name    = var.cluster_name
  namespace       = "kube-system"
  service_account = "aws-load-balancer-controller"
  role_arn        = aws_iam_role.lb_controller.arn
  tags            = var.tags
}

resource "aws_iam_role" "external_secrets" {
  name                 = "${var.name}-external-secrets"
  assume_role_policy   = data.aws_iam_policy_document.pod_assume.json
  permissions_boundary = var.permissions_boundary_arn
  tags                 = var.tags
}

# Reads only this project's runtime secrets (lsk-development/...), never other secrets in the account.
data "aws_iam_policy_document" "external_secrets" {
  statement {
    sid       = "ReadProjectSecrets"
    actions   = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
    resources = ["arn:aws:secretsmanager:*:${local.platform_account}:secret:${var.name}/*"]
  }
}

resource "aws_iam_role_policy" "external_secrets" {
  name   = "read-project-secrets"
  role   = aws_iam_role.external_secrets.id
  policy = data.aws_iam_policy_document.external_secrets.json
}

resource "aws_eks_pod_identity_association" "external_secrets" {
  cluster_name    = var.cluster_name
  namespace       = "external-secrets"
  service_account = "external-secrets"
  role_arn        = aws_iam_role.external_secrets.arn
  tags            = var.tags
}

resource "aws_iam_role" "ebs_csi" {
  name                 = "${var.name}-ebs-csi"
  assume_role_policy   = data.aws_iam_policy_document.pod_assume.json
  permissions_boundary = var.permissions_boundary_arn
  tags                 = var.tags
}

resource "aws_iam_role_policy_attachment" "ebs_csi" {
  role       = aws_iam_role.ebs_csi.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"
}

resource "aws_eks_pod_identity_association" "ebs_csi" {
  cluster_name    = var.cluster_name
  namespace       = "kube-system"
  service_account = "ebs-csi-controller-sa"
  role_arn        = aws_iam_role.ebs_csi.arn
  tags            = var.tags
}

output "platform_role_arns" {
  value = {
    lb_controller    = aws_iam_role.lb_controller.arn
    external_secrets = aws_iam_role.external_secrets.arn
    ebs_csi          = aws_iam_role.ebs_csi.arn
  }
}
