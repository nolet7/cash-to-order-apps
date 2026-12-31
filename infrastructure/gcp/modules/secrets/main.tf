# One Secret Manager secret per application (lsk-<env>-<app>-runtime) and one for the database master credentials.
# The External Secrets Operator reads the application secrets into Kubernetes; application pods never call Secret Manager.
# Values are generated here and live in Terraform state, which is encrypted and access-restricted (see SECURITY.md).
resource "random_password" "demo" {
  for_each = toset(var.applications)
  length   = 24
  special  = false
}

resource "google_secret_manager_secret" "app" {
  for_each  = toset(var.applications)
  secret_id = "lsk-${var.env}-${each.value}-runtime"

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }
}

resource "google_secret_manager_secret_version" "app" {
  for_each = toset(var.applications)
  secret   = google_secret_manager_secret.app[each.value].id

  secret_data = jsonencode({
    DATABASE_URL  = "postgresql+asyncpg://${each.value}_app:${var.app_passwords[each.value]}@${var.db_host}:${var.db_port}/${each.value}?ssl=require"
    DB_USER       = "${each.value}_app"
    DB_PASSWORD   = var.app_passwords[each.value]
    DEMO_PASSWORD = coalesce(var.demo_password, random_password.demo[each.value].result)
  })
}

resource "google_secret_manager_secret" "sql_master" {
  secret_id = "lsk-${var.env}-sql-master"

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }
}

resource "google_secret_manager_secret_version" "sql_master" {
  secret = google_secret_manager_secret.sql_master.id

  secret_data = jsonencode({
    username = "lsk_master"
    password = var.master_password
  })
}

variable "env" {
  type = string
}

variable "region" {
  type = string
}

variable "applications" {
  type = list(string)
}

variable "db_host" {
  type = string
}

variable "db_port" {
  type    = number
  default = 5432
}

variable "app_passwords" {
  type      = map(string)
  sensitive = true
}

variable "master_password" {
  type      = string
  sensitive = true
}

# Shared demo password for every application. Supplied from a protected local file through TF_VAR_demo_password, so it is
# never in the repository. Null keeps the per-application random password.
variable "demo_password" {
  type      = string
  default   = null
  sensitive = true
}

output "app_secret_ids" {
  value = { for app, s in google_secret_manager_secret.app : app => s.id }
}

output "sql_master_secret_id" {
  value = google_secret_manager_secret.sql_master.id
}
