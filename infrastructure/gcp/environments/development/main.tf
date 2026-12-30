# Development profile: cheap and small. Zonal GKE and Cloud SQL (single zone), one shared database instance with seven
# databases, one Cloud Storage bucket per purpose, one reserved IP, and budget notifications only.
terraform {
  required_version = ">= 1.10.0, < 2.0.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
  backend "gcs" {}
}

provider "google" {
  project = var.project_id
  region  = var.region
  # Billing Budget and other billing calls need an explicit quota project when running under application default credentials.
  user_project_override = true
  billing_project       = var.project_id

  default_labels = {
    project     = "lsk"
    environment = local.env
    managed-by  = "terraform"
  }
}

# Service agent identities exist only in the beta provider; used for Cloud KMS grants.
provider "google-beta" {
  project = var.project_id
  region  = var.region
}

data "google_project" "this" {
  project_id = var.project_id
}

locals {
  env           = "development"
  env_short     = "lsk-dev"
  name          = "lsk-${local.env}"
  node_tag      = "${local.name}-node"
  workload_pool = "${var.project_id}.svc.id.goog"

  applications = ["erp", "wms", "tms", "crm", "knowledge", "analytics", "edi"]

  # Only these applications have an object store. The others keep their data in their own databases.
  bucket_for = {
    knowledge = "knowledge"
    crm       = "crm-attachments"
    analytics = "analytics"
    edi       = "edi-archive"
    tms       = "tms-documents"
  }

  hostnames = { for app in local.applications : app => "${app}.${var.domain}" }

  apis = [
    "compute.googleapis.com",
    "container.googleapis.com",
    "artifactregistry.googleapis.com",
    "sqladmin.googleapis.com",
    "servicenetworking.googleapis.com",
    "secretmanager.googleapis.com",
    "cloudkms.googleapis.com",
    "storage.googleapis.com",
    "iam.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "billingbudgets.googleapis.com",
    "monitoring.googleapis.com",
    "logging.googleapis.com",
  ]
}

resource "google_project_service" "apis" {
  for_each           = toset(local.apis)
  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

module "networking" {
  source      = "../../modules/networking"
  name        = local.name
  region      = var.region
  node_tag    = local.node_tag
  nat_enabled = var.nat_enabled
  depends_on  = [google_project_service.apis]
}

module "kms" {
  source     = "../../modules/kms"
  name       = local.name
  region     = var.region
  depends_on = [google_project_service.apis]
}

# Google service agents must be allowed to use the key before the resources that encrypt with it are created.
resource "google_project_service_identity" "sql" {
  provider   = google-beta
  project    = var.project_id
  service    = "sqladmin.googleapis.com"
  depends_on = [google_project_service.apis]
}

resource "google_project_service_identity" "gke" {
  provider   = google-beta
  project    = var.project_id
  service    = "container.googleapis.com"
  depends_on = [google_project_service.apis]
}

data "google_storage_project_service_account" "gcs" {
  project    = var.project_id
  depends_on = [google_project_service.apis]
}

resource "google_kms_crypto_key_iam_member" "service_agents" {
  for_each = {
    sql = "serviceAccount:${google_project_service_identity.sql.email}"
    gke = "serviceAccount:${google_project_service_identity.gke.email}"
    gcs = "serviceAccount:${data.google_storage_project_service_account.gcs.email_address}"
  }
  crypto_key_id = module.kms.key_id
  role          = "roles/cloudkms.cryptoKeyEncrypterDecrypter"
  member        = each.value
}

module "gke" {
  source              = "../../modules/gke"
  name                = local.name
  project_id          = var.project_id
  location            = var.cluster_location
  network             = module.networking.network_name
  subnetwork          = module.networking.subnetwork_name
  pods_range          = module.networking.pods_range_name
  services_range      = module.networking.services_range_name
  master_cidr         = var.master_cidr
  admin_cidrs         = var.admin_cidrs
  node_tag            = local.node_tag
  machine_type        = var.machine_type
  min_nodes           = var.min_nodes
  max_nodes           = var.max_nodes
  kms_key_id          = module.kms.key_id
  deletion_protection = var.deletion_protection
  depends_on          = [google_kms_crypto_key_iam_member.service_agents]
}

module "registry" {
  source     = "../../modules/artifact-registry"
  project_id = var.project_id
  region     = var.region
  depends_on = [google_project_service.apis]
}

module "cloud_sql" {
  source                = "../../modules/cloud-sql"
  name                  = "${local.name}-pg"
  region                = var.region
  network_id            = module.networking.network_id
  tier                  = var.sql_tier
  availability          = var.sql_availability
  disk_gb               = var.sql_disk_gb
  backup_retention_days = var.backup_retention_days
  kms_key_id            = module.kms.key_id
  deletion_protection   = var.deletion_protection
  applications          = local.applications
  depends_on            = [module.networking, google_kms_crypto_key_iam_member.service_agents]
}

module "storage" {
  source     = "../../modules/cloud-storage"
  project_id = var.project_id
  name       = local.name
  region     = var.region
  purposes   = distinct(values(local.bucket_for))
  kms_key_id = module.kms.key_id
  depends_on = [google_kms_crypto_key_iam_member.service_agents]
}

module "secrets" {
  source          = "../../modules/secrets"
  env             = local.env
  region          = var.region
  applications    = local.applications
  db_host         = module.cloud_sql.private_ip_address
  app_passwords   = module.cloud_sql.app_passwords
  master_password = module.cloud_sql.master_password
  demo_password   = var.demo_password
  depends_on      = [google_project_service.apis]
}

module "iam" {
  source        = "../../modules/iam"
  env           = local.env
  env_short     = local.env_short
  workload_pool = local.workload_pool
  applications  = local.applications
  bucket_for    = { for app, purpose in local.bucket_for : app => module.storage.bucket_names[purpose] }
  secret_ids    = module.secrets.app_secret_ids
}

module "static_ip" {
  source       = "../../modules/static-ip"
  name         = local.name
  applications = local.applications
}

module "budgets" {
  source             = "../../modules/budgets"
  name               = "${local.name}-budget"
  billing_account_id = var.billing_account_id
  project_number     = data.google_project.this.number
  amount             = var.budget_amount
  alert_emails       = var.alert_emails
  depends_on         = [google_project_service.apis]
}
