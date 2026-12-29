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
  for_each           = var.applications
  name               = "${var.name}-${each.key}-pod"
  assume_role_policy = data.aws_iam_policy_document.pod_assume.json
  tags               = var.tags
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
