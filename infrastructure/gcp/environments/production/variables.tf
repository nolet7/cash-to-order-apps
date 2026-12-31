variable "project_id" {
  description = "Approved GCP project ID for production-style. Verified by scripts/gcp/preflight.sh before any plan."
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
  description = "Monthly budget in USD for notifications (not a spending limit)."
  type        = number
  default     = 1500
}

variable "cluster_location" {
  description = "Region for the regional production-style cluster: control plane and nodes span three zones."
  type        = string
  default     = "us-central1"
}

variable "master_cidr" {
  type    = string
  default = "172.16.0.16/28"
}

variable "machine_type" {
  type    = string
  default = "n2-standard-4"
}

variable "min_nodes" {
  description = "Per zone for a regional cluster."
  type        = number
  default     = 1
}

variable "max_nodes" {
  description = "Per zone for a regional cluster."
  type        = number
  default     = 2
}

variable "nat_enabled" {
  type    = bool
  default = true
}

variable "sql_tier" {
  type    = string
  default = "db-custom-4-15360"
}

variable "sql_availability" {
  description = "REGIONAL provides a standby in a second zone."
  type        = string
  default     = "REGIONAL"
}

variable "sql_disk_gb" {
  type    = number
  default = 100
}

variable "backup_retention_days" {
  type    = number
  default = 14
}

variable "deletion_protection" {
  type    = bool
  default = true
}
