terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.80" }
  }
}

variable "hostnames" {
  type        = list(string)
  description = "Exact application hostnames. No wildcard unless explicitly approved."
  validation {
    condition     = alltrue([for h in var.hostnames : !startswith(h, "*")])
    error_message = "Wildcard certificates require explicit approval; list the exact hostnames."
  }
}

variable "reserved_hostnames" {
  type        = list(string)
  default     = []
  description = "Reserved future hostnames. Must never be listed in hostnames."
  validation {
    condition     = length(setintersection(var.hostnames, var.reserved_hostnames)) == 0
    error_message = "Reserved subdomains must not be issued certificates or routes now."
  }
}

variable "tags" {
  type    = map(string)
  default = {}
}

# The certificate is requested in the region of the Application Load Balancer (the environment region).
resource "aws_acm_certificate" "apps" {
  domain_name               = var.hostnames[0]
  subject_alternative_names = slice(var.hostnames, 1, length(var.hostnames))
  validation_method         = "DNS"
  key_algorithm             = "EC_prime256v1"
  tags                      = var.tags

  lifecycle {
    create_before_destroy = true
  }
}

output "certificate_arn" {
  value = aws_acm_certificate.apps.arn
}

# DNS validation records. These must be created at the authoritative DNS provider (Mode A) or in the hosted zone (Mode B).
output "validation_records" {
  value = [
    for o in aws_acm_certificate.apps.domain_validation_options : {
      domain = o.domain_name
      name   = o.resource_record_name
      type   = o.resource_record_type
      value  = o.resource_record_value
    }
  ]
}
