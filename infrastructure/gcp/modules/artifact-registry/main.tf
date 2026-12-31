# One Docker repository for the seven images (lsk/<app>). Immutable tags are enforced by Artifact Registry, and the
# 30 most recent versions are kept per image.
resource "google_artifact_registry_repository" "apps" {
  location      = var.region
  repository_id = var.repository_id
  format        = "DOCKER"

  docker_config {
    immutable_tags = true
  }

  cleanup_policies {
    id     = "keep-recent-versions"
    action = "KEEP"
    most_recent_versions {
      keep_count = 30
    }
  }
}

variable "region" {
  type = string
}

variable "repository_id" {
  type    = string
  default = "lsk"
}

output "repository_url" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${var.repository_id}"
}

variable "project_id" {
  type = string
}
