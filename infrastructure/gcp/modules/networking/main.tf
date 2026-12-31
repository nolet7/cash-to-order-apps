# VPC with custom subnets, Cloud NAT (configurable), private services access for Cloud SQL, and a firewall rule that lets
# only the Google load balancer and health check ranges reach the application ports.
resource "google_compute_network" "this" {
  name                    = "${var.name}-vpc"
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"
}

resource "google_compute_subnetwork" "nodes" {
  name                     = "${var.name}-nodes"
  region                   = var.region
  network                  = google_compute_network.this.id
  ip_cidr_range            = var.nodes_cidr
  private_ip_google_access = true

  secondary_ip_range {
    range_name    = "pods"
    ip_cidr_range = var.pods_cidr
  }

  secondary_ip_range {
    range_name    = "services"
    ip_cidr_range = var.services_cidr
  }

  log_config {
    aggregation_interval = "INTERVAL_10_MIN"
    flow_sampling        = 0.5
    metadata             = "INCLUDE_ALL_METADATA"
  }
}

resource "google_compute_router" "this" {
  count   = var.nat_enabled ? 1 : 0
  name    = "${var.name}-router"
  region  = var.region
  network = google_compute_network.this.id
}

resource "google_compute_router_nat" "this" {
  count                              = var.nat_enabled ? 1 : 0
  name                               = "${var.name}-nat"
  router                             = google_compute_router.this[0].name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "LIST_OF_SUBNETWORKS"

  subnetwork {
    name                    = google_compute_subnetwork.nodes.id
    source_ip_ranges_to_nat = ["ALL_IP_RANGES"]
  }

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}

resource "google_compute_global_address" "sql_private" {
  name          = "${var.name}-sql-private"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = 16
  address       = var.sql_private_range
  network       = google_compute_network.this.id
}

resource "google_service_networking_connection" "sql" {
  network                 = google_compute_network.this.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.sql_private.name]
}

# Only the Google Front End and health checks reach the application ports on the nodes.
resource "google_compute_firewall" "lb_to_apps" {
  name          = "${var.name}-allow-lb-to-apps"
  network       = google_compute_network.this.name
  direction     = "INGRESS"
  source_ranges = ["130.211.0.0/22", "35.191.0.0/16"]
  target_tags   = [var.node_tag]

  allow {
    protocol = "tcp"
    ports    = ["8101-8107"]
  }
}

variable "name" {
  type = string
}

variable "region" {
  type = string
}

variable "node_tag" {
  description = "Network tag applied to GKE nodes; the firewall rule targets it."
  type        = string
}

variable "nodes_cidr" {
  type    = string
  default = "10.52.0.0/20"
}

variable "pods_cidr" {
  type    = string
  default = "10.56.0.0/14"
}

variable "services_cidr" {
  type    = string
  default = "10.60.0.0/20"
}

variable "sql_private_range" {
  description = "Start address of a /16 reserved for private services access (Cloud SQL private IP)."
  type        = string
  default     = "10.64.0.0"
}

variable "nat_enabled" {
  description = "Cloud NAT gives private nodes outbound access. Disable only if egress is provided another way."
  type        = bool
  default     = true
}

output "network_name" {
  value = google_compute_network.this.name
}

output "network_id" {
  value = google_compute_network.this.id
}

output "subnetwork_name" {
  value = google_compute_subnetwork.nodes.name
}

output "pods_range_name" {
  value = "pods"
}

output "services_range_name" {
  value = "services"
}

output "sql_private_cidr" {
  value = "${var.sql_private_range}/16"
}
