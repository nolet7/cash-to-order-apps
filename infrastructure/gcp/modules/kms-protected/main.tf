# Production KMS: the same key as modules/kms, with destruction blocked. Used only by environments/production.
# prevent_destroy must be a literal (Terraform lifecycle values cannot come from variables), so this is a separate module.
# Destroying the key or its key ring requires removing this lifecycle block in a reviewed change, and that change is
# caught by scripts/gcp/check-production-safeguards.sh and by the plan check in the CI pipeline.
resource "google_kms_key_ring" "this" {
  name     = "${var.name}-keys"
  location = var.region

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_kms_crypto_key" "this" {
  name            = "${var.name}-key"
  key_ring        = google_kms_key_ring.this.id
  rotation_period = "7776000s"

  lifecycle {
    prevent_destroy = true
  }
}

variable "name" {
  type = string
}

variable "region" {
  type = string
}

output "key_id" {
  value = google_kms_crypto_key.this.id
}
