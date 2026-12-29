# Reserved global external IPv4 address for the seven application hosts. The address is reserved, not ephemeral, so the
# DNS A records do not change when a load balancer is recreated.
resource "google_compute_global_address" "ingress" {
  name         = "${var.name}-ingress"
  address_type = "EXTERNAL"
  ip_version   = "IPV4"
}

variable "name" {
  type = string
}

output "address" {
  value = google_compute_global_address.ingress.address
}

output "name" {
  value = google_compute_global_address.ingress.name
}
