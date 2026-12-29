terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.80" }
  }
}

# Option B: every project role is created and trusted by an administrator before this root runs
# (scripts/aws/admin-create-project-roles.sh). This module only reads them and binds them to Kubernetes service accounts
# with Pod Identity associations. A missing role fails the plan, which is the intended fail-closed behaviour.
#
# Inline policies (object storage, load-balancer controller, external secrets) and managed attachments are written by the
# administrator script from the reviewed policy files in infrastructure/aws/bootstrap-iam/.

variable "name" { type = string }

variable "cluster_name" { type = string }

variable "applications" {
  type = map(object({
    namespace       = string
    service_account = string
    # Retained for the caller's map shape. Object-store policies are written by the administrator script, not here.
    bucket_arn  = optional(string)
    kms_key_arn = string
  }))
  description = "Per-application pod identity: the Kubernetes service account bound to the pre-created role <name>-<app>-pod."
}

variable "tags" {
  type    = map(string)
  default = {}
}

data "aws_iam_role" "app" {
  for_each = var.applications
  name     = "${var.name}-${each.key}-pod"
}

resource "aws_eks_pod_identity_association" "app" {
  for_each        = var.applications
  cluster_name    = var.cluster_name
  namespace       = each.value.namespace
  service_account = each.value.service_account
  role_arn        = data.aws_iam_role.app[each.key].arn
  tags            = var.tags
}

output "role_arns" {
  value = { for k, r in data.aws_iam_role.app : k => r.arn }
}

# Platform roles: the add-on script installs these controllers. Their roles are pre-created by the administrator.

data "aws_iam_role" "lb_controller" {
  name = "${var.name}-aws-lb-controller"
}

resource "aws_eks_pod_identity_association" "lb_controller" {
  cluster_name    = var.cluster_name
  namespace       = "kube-system"
  service_account = "aws-load-balancer-controller"
  role_arn        = data.aws_iam_role.lb_controller.arn
  tags            = var.tags
}

data "aws_iam_role" "external_secrets" {
  name = "${var.name}-external-secrets"
}

resource "aws_eks_pod_identity_association" "external_secrets" {
  cluster_name    = var.cluster_name
  namespace       = "external-secrets"
  service_account = "external-secrets"
  role_arn        = data.aws_iam_role.external_secrets.arn
  tags            = var.tags
}

data "aws_iam_role" "ebs_csi" {
  name = "${var.name}-ebs-csi"
}

resource "aws_eks_pod_identity_association" "ebs_csi" {
  cluster_name    = var.cluster_name
  namespace       = "kube-system"
  service_account = "ebs-csi-controller-sa"
  role_arn        = data.aws_iam_role.ebs_csi.arn
  tags            = var.tags
}

output "platform_role_arns" {
  value = {
    lb_controller    = data.aws_iam_role.lb_controller.arn
    external_secrets = data.aws_iam_role.external_secrets.arn
    ebs_csi          = data.aws_iam_role.ebs_csi.arn
  }
}
