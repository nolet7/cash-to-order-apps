# One-time bootstrap: the encrypted, versioned GCS bucket that holds Terraform state for every GCP environment.
# This root uses local state only, because the bucket it creates cannot store its own state before it exists.
terraform {
  required_version = ">= 1.10.0, < 2.0.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

resource "google_storage_bucket" "state" {
  name                        = var.state_bucket_name
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      num_newer_versions = 50
    }
    action {
      type = "Delete"
    }
  }
}

variable "project_id" {
  description = "Approved GCP project ID. Verified by scripts/gcp/preflight.sh before this root runs."
  type        = string
}

variable "region" {
  description = "Region for the state bucket."
  type        = string
  default     = "us-central1"
}

variable "state_bucket_name" {
  description = "Globally unique name for the Terraform state bucket."
  type        = string
}

output "state_bucket" {
  value = google_storage_bucket.state.name
}
