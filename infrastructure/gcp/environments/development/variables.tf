variable "project_id" {
  description = "Approved GCP project ID for development. Verified by scripts/gcp/preflight.sh before any plan."
  type        = string
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "domain" {
  description = "Approved domain for GCP. Hostnames are <app>.<domain>."
  type        = string
  default     = "tech-reliant.com"
}

variable "billing_account_id" {
  description = "Billing account for the budget. Not committed; set in terraform.tfvars."
  type        = string
}

variable "admin_cidrs" {
  description = "CIDRs allowed to reach the Kubernetes API. Required."
  type        = list(string)

  validation {
    condition     = length(var.admin_cidrs) > 0
    error_message = "admin_cidrs must list at least one administrator CIDR."
  }
}

variable "alert_emails" {
  description = "Addresses for budget notifications."
  type        = list(string)

  validation {
    condition     = length(var.alert_emails) > 0
    error_message = "alert_emails must list at least one address."
  }
}

variable "budget_amount" {
  description = "Budget in USD for notifications (not a spending limit). Alerts at 25, 50 and 100 percent."
  type        = number
  default     = 100
}

variable "cluster_location" {
  description = "Zone for the zonal development cluster."
  type        = string
  default     = "us-central1-a"
}

variable "master_cidr" {
  type    = string
  default = "172.16.0.0/28"
}

variable "machine_type" {
  type    = string
  default = "e2-standard-2"
}

variable "min_nodes" {
  type    = number
  default = 2
}

variable "max_nodes" {
  type    = number
  default = 2
}

variable "nat_enabled" {
  type    = bool
  default = true
}

variable "sql_tier" {
  type    = string
  default = "db-custom-1-3840"
}

variable "sql_availability" {
  type    = string
  default = "ZONAL"
}

variable "sql_disk_gb" {
  type    = number
  default = 20
}

variable "backup_retention_days" {
  type    = number
  default = 7
}

variable "deletion_protection" {
  description = "Off in development so the environment can be torn down. On in production-style."
  type        = bool
  default     = false
}

variable "demo_password" {
  description = "Shared demo password. Set via TF_VAR_demo_password by scripts/gcp/deploy.sh from a protected local file; null generates random passwords."
  type        = string
  default     = null
  sensitive   = true
}
