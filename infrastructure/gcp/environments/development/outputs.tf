output "cluster_name" {
  value = module.gke.cluster_name
}

output "cluster_location" {
  value = module.gke.cluster_location
}

output "ingress_ip_address" {
  description = "Create one A record per application host pointing here (DNS_RECORDS_REQUIRED.md)."
  value       = module.static_ip.address
}

output "ingress_ip_name" {
  description = "Global address name the Ingress annotation references."
  value       = module.static_ip.name
}

output "artifact_repository_url" {
  value = module.registry.repository_url
}

output "cloud_sql_private_ip" {
  value = module.cloud_sql.private_ip_address
}

output "application_hostnames" {
  value = local.hostnames
}

output "application_service_accounts" {
  value = module.iam.app_service_accounts
}

output "external_secrets_service_account" {
  value = module.iam.external_secrets_service_account
}

output "application_secret_ids" {
  value = module.secrets.app_secret_ids
}

output "bucket_names" {
  value = module.storage.bucket_names
}

output "budget_name" {
  value = module.budgets.budget_name
}
