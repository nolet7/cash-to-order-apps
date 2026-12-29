# Cloud SQL for PostgreSQL 16 on private IP only, TLS required, CMEK, point-in-time recovery and automated backups.
# One instance hosts the seven application databases; each database has its own role (<app>_app) and password.
resource "random_password" "master" {
  length  = 32
  special = false
}

resource "random_password" "app" {
  for_each = toset(var.applications)
  length   = 32
  special  = false
}

resource "google_sql_database_instance" "this" {
  name                = var.name
  region              = var.region
  database_version    = "POSTGRES_16"
  deletion_protection = var.deletion_protection
  encryption_key_name = var.kms_key_id

  settings {
    tier              = var.tier
    edition           = "ENTERPRISE"
    availability_type = var.availability
    disk_type         = "PD_SSD"
    disk_size         = var.disk_gb
    disk_autoresize   = true

    ip_configuration {
      ipv4_enabled    = false
      private_network = var.network_id
      ssl_mode        = "ENCRYPTED_ONLY"
    }

    backup_configuration {
      enabled                        = true
      point_in_time_recovery_enabled = true
      transaction_log_retention_days = 7

      backup_retention_settings {
        retained_backups = var.backup_retention_days
      }
    }

    maintenance_window {
      day          = 7
      hour         = 3
      update_track = "stable"
    }

    insights_config {
      query_insights_enabled = true
    }
  }
}

resource "google_sql_user" "master" {
  name     = "lsk_master"
  instance = google_sql_database_instance.this.name
  password = random_password.master.result
}

resource "google_sql_database" "app" {
  for_each = toset(var.applications)
  name     = each.value
  instance = google_sql_database_instance.this.name
}

resource "google_sql_user" "app" {
  for_each = toset(var.applications)
  name     = "${each.value}_app"
  instance = google_sql_database_instance.this.name
  password = random_password.app[each.value].result
}

variable "name" {
  type = string
}

variable "region" {
  type = string
}

variable "network_id" {
  type = string
}

variable "tier" {
  type    = string
  default = "db-custom-1-3840"
}

variable "availability" {
  description = "ZONAL for development, REGIONAL (high availability) for production-style."
  type        = string
  default     = "ZONAL"
}

variable "disk_gb" {
  type    = number
  default = 20
}

variable "backup_retention_days" {
  type    = number
  default = 7
}

variable "kms_key_id" {
  type = string
}

variable "deletion_protection" {
  type    = bool
  default = true
}

variable "applications" {
  type = list(string)
}

output "instance_name" {
  value = google_sql_database_instance.this.name
}

output "private_ip_address" {
  value = google_sql_database_instance.this.private_ip_address
}

output "master_password" {
  value     = random_password.master.result
  sensitive = true
}

output "app_passwords" {
  value     = { for app, pw in random_password.app : app => pw.result }
  sensitive = true
}
