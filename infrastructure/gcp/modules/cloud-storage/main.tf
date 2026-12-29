# Cloud Storage buckets: uniform access, public access prevention enforced, versioning, CMEK, and deletion of old versions
# after 90 days. Force destroy is off, so a bucket with data cannot be removed by a plan.
resource "google_storage_bucket" "this" {
  for_each                    = toset(var.purposes)
  name                        = "${var.project_id}-${var.name}-${each.value}"
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  versioning {
    enabled = true
  }

  encryption {
    default_kms_key_name = var.kms_key_id
  }

  lifecycle_rule {
    condition {
      days_since_noncurrent_time = 90
    }
    action {
      type = "Delete"
    }
  }
}

variable "project_id" {
  type = string
}

variable "name" {
  type = string
}

variable "region" {
  type = string
}

variable "purposes" {
  type = list(string)
}

variable "kms_key_id" {
  type = string
}

output "bucket_names" {
  value = { for purpose, bucket in google_storage_bucket.this : purpose => bucket.name }
}
