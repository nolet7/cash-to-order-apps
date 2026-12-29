terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.80" }
  }
}

variable "name" { type = string }

variable "kubernetes_version" {
  type    = string
  default = "1.31"
}

variable "subnet_ids" { type = list(string) }

variable "node_instance_types" {
  type    = list(string)
  default = ["t3.large"]
}

variable "node_min" {
  type    = number
  default = 2
}

variable "node_desired" {
  type    = number
  default = 2
}

variable "node_max" {
  type    = number
  default = 4
}

variable "public_api_cidrs" {
  type        = list(string)
  description = "CIDRs allowed to reach the public Kubernetes API endpoint. Set these to administrator addresses."
  validation {
    condition     = length(var.public_api_cidrs) > 0
    error_message = "Set public_api_cidrs to the administrator addresses. An open Kubernetes API endpoint is not allowed."
  }
}

variable "kms_key_arn" { type = string }

variable "tags" {
  type    = map(string)
  default = {}
}

# The cluster role is created and trusted by an administrator before this root runs (scripts/aws/admin-create-project-roles.sh).
# Terraform only reads it: a missing role fails the plan, which is the intended fail-closed behaviour.
data "aws_iam_role" "cluster" {
  name = "${var.name}-eks-cluster"
}

resource "aws_eks_cluster" "this" {
  name     = var.name
  role_arn = data.aws_iam_role.cluster.arn
  version  = var.kubernetes_version

  vpc_config {
    subnet_ids              = var.subnet_ids
    endpoint_private_access = true
    endpoint_public_access  = true
    public_access_cidrs     = var.public_api_cidrs
  }

  encryption_config {
    resources = ["secrets"]
    provider {
      key_arn = var.kms_key_arn
    }
  }

  enabled_cluster_log_types = ["api", "audit", "authenticator"]
  tags                      = var.tags
}

# Node role: created and trusted by an administrator (see the cluster role above). Managed policies are attached by the
# administrator, not by this root.
data "aws_iam_role" "node" {
  name = "${var.name}-eks-nodes"
}

resource "aws_eks_node_group" "default" {
  cluster_name    = aws_eks_cluster.this.name
  node_group_name = "${var.name}-default"
  node_role_arn   = data.aws_iam_role.node.arn
  subnet_ids      = var.subnet_ids
  instance_types  = var.node_instance_types

  scaling_config {
    min_size     = var.node_min
    desired_size = var.node_desired
    max_size     = var.node_max
  }

  update_config {
    max_unavailable = 1
  }

  tags = var.tags
}

resource "aws_eks_addon" "pod_identity" {
  cluster_name = aws_eks_cluster.this.name
  addon_name   = "eks-pod-identity-agent"
  tags         = var.tags
}

resource "aws_eks_addon" "vpc_cni" {
  cluster_name = aws_eks_cluster.this.name
  addon_name   = "vpc-cni"
  # The VPC CNI network policy agent enforces the default-deny NetworkPolicies in the application chart.
  configuration_values = jsonencode({
    enableNetworkPolicy = "true"
  })
  tags = var.tags
}

output "cluster_name" { value = aws_eks_cluster.this.name }
output "cluster_endpoint" { value = aws_eks_cluster.this.endpoint }
output "cluster_ca" { value = aws_eks_cluster.this.certificate_authority[0].data }
output "node_security_group_id" { value = aws_eks_cluster.this.vpc_config[0].cluster_security_group_id }

# Persistent volumes for the applications use the gp3 storage class, which needs the EBS CSI driver. Its role is in module iam.
resource "aws_eks_addon" "ebs_csi" {
  cluster_name = aws_eks_cluster.this.name
  addon_name   = "aws-ebs-csi-driver"
  tags         = var.tags
}
