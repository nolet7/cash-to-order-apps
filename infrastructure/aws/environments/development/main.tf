# Development profile for the AWS customer environment (rtellus-maint.com).
# Cost-conscious: one NAT gateway, two small nodes, one shared RDS instance with seven databases.
# Apply only after explicit approval and a reviewed plan (see docs/aws/CLOUD_DEPLOYMENT_GUIDE.md).

terraform {
  required_version = ">= 1.10.0, < 2.0.0"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.80" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
  backend "s3" {
    # Supplied by backend.hcl at init time (see backend.hcl.example). Never commit real bucket names with account IDs.
    use_lockfile = true
    encrypt      = true
  }
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.expected_account_id]
  default_tags {
    tags = local.tags
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "environment" {
  type    = string
  default = "development"
}

variable "base_domain" {
  type    = string
  default = "rtellus-maint.com"
}

variable "admin_cidrs" {
  type        = list(string)
  description = "Administrator source CIDRs allowed to reach the Kubernetes API endpoint."
}

variable "alert_emails" {
  type = list(string)
}

variable "monthly_budget_usd" {
  type    = number
  default = 75
}

variable "expected_account_id" {
  description = "AWS account the provider may act in. Supplied in the git-ignored tfvars; the provider refuses any other account."
  type        = string
}

variable "availability_zones" {
  description = "Explicit zones for the development VPC (avoids ec2:DescribeAvailabilityZones)."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "node_instance_types" {
  type    = list(string)
  default = ["t3.large"]
}

variable "node_desired" {
  type    = number
  default = 2
}

variable "rds_instance_class" {
  type    = string
  default = "db.t4g.small"
}

variable "rds_multi_az" {
  type    = bool
  default = false
}

variable "deletion_protection" {
  type    = bool
  default = true
}

locals {
  name         = "lsk-${var.environment}"
  applications = ["erp", "wms", "tms", "crm", "knowledge", "analytics", "edi"]
  # Only these applications have an object-storage bucket in this profile.
  bucket_for = {
    knowledge = "knowledge"
    crm       = "crm-attachments"
    analytics = "analytics"
    edi       = "edi-archive"
    tms       = "tms-documents"
  }
  hostnames = { for app in local.applications : app => "${app}.${var.base_domain}" }
  # Reserved for the future enterprise integration and AI platform. Never routed, certified or created here.
  reserved_hostnames = [
    "portal.${var.base_domain}", "ai.${var.base_domain}", "api.${var.base_domain}", "auth.${var.base_domain}",
    "mcp.${var.base_domain}", "monitoring.${var.base_domain}", "developer.${var.base_domain}",
  ]
  tags = {
    Project     = "lsk-enterprise"
    Environment = var.environment
    Provider    = "aws"
    ManagedBy   = "terraform"
  }
}

module "kms" {
  source = "../../modules/kms"
  name   = local.name
  tags   = local.tags
}

module "network" {
  source             = "../../modules/networking"
  name               = local.name
  nat_mode           = "single"
  az_count           = 2
  availability_zones = var.availability_zones
  tags               = local.tags
}

module "ecr" {
  source       = "../../modules/ecr"
  applications = local.applications
  kms_key_arn  = module.kms.key_arn
  tags         = local.tags
}

module "eks" {
  source              = "../../modules/eks"
  name                = local.name
  subnet_ids          = module.network.private_subnet_ids
  public_api_cidrs    = var.admin_cidrs
  node_instance_types = var.node_instance_types
  node_desired        = var.node_desired
  node_min            = 1
  node_max            = 4
  kms_key_arn         = module.kms.key_arn
  tags                = local.tags
}

module "rds" {
  source                     = "../../modules/rds"
  name                       = local.name
  vpc_id                     = module.network.vpc_id
  subnet_ids                 = module.network.private_subnet_ids
  allowed_security_group_ids = [module.eks.node_security_group_id]
  kms_key_arn                = module.kms.key_arn
  instance_class             = var.rds_instance_class
  multi_az                   = var.rds_multi_az
  deletion_protection        = var.deletion_protection
  tags                       = local.tags
}

module "storage" {
  source      = "../../modules/s3"
  name        = local.name
  buckets     = distinct(values(local.bucket_for))
  kms_key_arn = module.kms.key_arn
  tags        = local.tags
}

module "iam" {
  source               = "../../modules/iam"
  storage_applications = keys(local.bucket_for)
  name                 = local.name
  cluster_name         = module.eks.cluster_name
  applications = {
    for app in local.applications : app => {
      namespace       = "lsk-${app}"
      service_account = app
      kms_key_arn     = module.kms.key_arn
      bucket_arn      = contains(keys(local.bucket_for), app) ? module.storage.bucket_arns[local.bucket_for[app]] : null
    }
  }
  tags = local.tags
}

module "secrets" {
  source             = "../../modules/secrets"
  name               = local.name
  applications       = local.applications
  kms_key_arn        = module.kms.key_arn
  db_host            = module.rds.address
  db_port            = module.rds.port
  db_master_username = module.rds.master_username
  db_master_password = module.rds.master_password
  tags               = local.tags
}

module "certificates" {
  source             = "../../modules/certificates"
  hostnames          = values(local.hostnames)
  reserved_hostnames = local.reserved_hostnames
  tags               = local.tags
}

module "budgets" {
  source            = "../../modules/budgets"
  name              = local.name
  monthly_limit_usd = var.monthly_budget_usd
  alert_emails      = var.alert_emails
}

module "dns" {
  source         = "../../modules/dns"
  manage_route53 = false
}
