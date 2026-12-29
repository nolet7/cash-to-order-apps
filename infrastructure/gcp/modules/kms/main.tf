# Customer managed key for GKE secrets, Cloud SQL, Cloud Storage and Artifact Registry. Rotates every 90 days.
resource "google_kms_key_ring" "this" {
  name     = "${var.name}-keys"
  location = var.region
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
