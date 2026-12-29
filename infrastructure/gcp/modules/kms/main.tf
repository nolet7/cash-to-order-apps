# Customer managed key for GKE secrets, Cloud SQL, Cloud Storage and Artifact Registry. Rotates every 90 days.
resource "google_kms_key_ring" "this" {
  name     = "${var.name}-keys"
  location = var.region
}

# Google Cloud does not delete KMS key rings or keys. A destroy removes the key from Terraform state only; the key stays in the
# project (no meaningful charge) and its versions can be scheduled for destruction separately. prevent_destroy was removed
# on the owner's approval so that a development teardown can complete. The key ring is not deletable at all.
resource "google_kms_crypto_key" "this" {
  name            = "${var.name}-key"
  key_ring        = google_kms_key_ring.this.id
  rotation_period = "7776000s"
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
