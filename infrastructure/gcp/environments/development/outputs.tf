output "cluster_name" {
  value = module.gke.cluster_name
}

output "cluster_location" {
  value = module.gke.cluster_location
}

output "ingress_ip_addresses" {
  description = "One reserved IP per application. Create the A record for each host (DNS_RECORDS_REQUIRED.md)."
  value       = module.static_ip.addresses
}

output "ingress_ip_names" {
  description = "Global address name per application, referenced by that application's Ingress annotation."
  value       = module.static_ip.names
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
