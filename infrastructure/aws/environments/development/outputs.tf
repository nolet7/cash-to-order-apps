output "cluster_name" {
  value = module.eks.cluster_name
}

output "ecr_repositories" {
  value = module.ecr.repository_urls
}

output "application_hostnames" {
  description = "Public HTTPS hostnames. Create the DNS records in DNS_RECORDS_REQUIRED.md."
  value       = local.hostnames
}

output "certificate_arn" {
  value = module.certificates.certificate_arn
}

output "certificate_validation_records" {
  description = "Create these CNAME records at the authoritative DNS provider so ACM can validate and renew the certificate."
  value       = module.certificates.validation_records
}

output "rds_address" {
  value = module.rds.address
}

output "application_secret_arns" {
  value = module.secrets.secret_arns
}

output "pod_identity_role_arns" {
  value = module.iam.role_arns
}

output "bucket_names" {
  value = module.storage.bucket_names
}

output "reserved_hostnames_not_created" {
  value = local.reserved_hostnames
}
