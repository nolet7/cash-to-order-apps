# One reserved global external IPv4 address per application. Each application has its own Ingress and its own load
# balancer, and a global IP can back only one forwarding rule, so the addresses cannot be shared. Reserved addresses do
# not change when a load balancer is recreated, so DNS A records stay valid.
resource "google_compute_global_address" "ingress" {
  for_each     = toset(var.applications)
  name         = "${var.name}-${each.value}-ingress"
  address_type = "EXTERNAL"
  ip_version   = "IPV4"
}

variable "name" {
  type = string
}

variable "applications" {
  type = list(string)
}

output "addresses" {
  value = { for app, ip in google_compute_global_address.ingress : app => ip.address }
}

output "names" {
  value = { for app, ip in google_compute_global_address.ingress : app => ip.name }
}
