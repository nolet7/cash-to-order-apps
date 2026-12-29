# Workload Identity: each application's Kubernetes service account (lsk-<app>/<app>) is bound to its own Google service
# account. Each application gets only the bucket it needs. The External Secrets Operator has a separate identity that
# can read only the application secrets. No service account keys are created.
resource "google_service_account" "app" {
  for_each     = toset(var.applications)
  account_id   = substr("${var.env_short}-${each.value}", 0, 30)
  display_name = "LSK ${var.env} ${each.value}"
}

resource "google_service_account_iam_member" "app_workload_identity" {
  for_each           = toset(var.applications)
  service_account_id = google_service_account.app[each.value].name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.workload_pool}[lsk-${each.value}/${each.value}]"
}

resource "google_storage_bucket_iam_member" "app_bucket" {
  for_each = var.bucket_for
  bucket   = each.value
  role     = "roles/storage.objectUser"
  member   = "serviceAccount:${google_service_account.app[each.key].email}"
}

resource "google_service_account" "external_secrets" {
  account_id   = substr("${var.env_short}-eso", 0, 30)
  display_name = "LSK ${var.env} External Secrets Operator"
}

resource "google_service_account_iam_member" "external_secrets_workload_identity" {
  service_account_id = google_service_account.external_secrets.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.workload_pool}[external-secrets/external-secrets]"
}

resource "google_secret_manager_secret_iam_member" "external_secrets_read" {
  for_each  = var.secret_ids
  secret_id = each.value
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.external_secrets.email}"
}

variable "env" {
  type = string
}

variable "env_short" {
  description = "Short prefix for service account IDs (30 character limit)."
  type        = string
}

variable "workload_pool" {
  type = string
}

variable "applications" {
  type = list(string)
}

variable "bucket_for" {
  description = "Map of application name to the bucket name it may use."
  type        = map(string)
}

variable "secret_ids" {
  type = map(string)
}

output "app_service_accounts" {
  value = { for app, sa in google_service_account.app : app => sa.email }
}

output "external_secrets_service_account" {
  value = google_service_account.external_secrets.email
}
