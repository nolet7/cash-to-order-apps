terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.80" }
  }
}

# Mode A (default): the DNS provider stays authoritative. This module creates nothing; it only documents the records
# that must be created by hand. See DNS_RECORDS_REQUIRED.md, which is populated from the outputs after approved apply.
#
# Mode B (optional): set manage_route53 = true and supply an EXISTING hosted zone id. The module never creates a
# hosted zone and never changes nameservers.

variable "manage_route53" {
  type    = bool
  default = false
}

variable "hosted_zone_id" {
  type    = string
  default = ""
  validation {
    condition     = !var.manage_route53 || var.hosted_zone_id != ""
    error_message = "hosted_zone_id is required when manage_route53 is true. Existing zones only."
  }
}

variable "records" {
  type = map(object({
    target = string
  }))
  default     = {}
  description = "Application hostname to the shared load balancer DNS name. Used only in Mode B."
}

data "aws_route53_zone" "existing" {
  count        = var.manage_route53 ? 1 : 0
  zone_id      = var.hosted_zone_id
  private_zone = false
}

resource "aws_route53_record" "app" {
  for_each = var.manage_route53 ? var.records : {}
  zone_id  = data.aws_route53_zone.existing[0].zone_id
  name     = each.key
  type     = "CNAME"
  ttl      = 300
  records  = [each.value.target]
}
