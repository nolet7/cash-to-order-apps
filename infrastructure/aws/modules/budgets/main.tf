terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.80" }
  }
}

variable "name" { type = string }

variable "monthly_limit_usd" {
  type        = number
  description = "Monthly budget limit in USD. A budget notifies; it does not stop spending."
}

variable "alert_thresholds_usd" {
  type        = list(number)
  description = "Absolute USD thresholds for actual-spend notifications."
  default     = [25, 50, 75]
}

variable "alert_emails" {
  type = list(string)
  validation {
    condition     = length(var.alert_emails) > 0
    error_message = "Set at least one alert email address."
  }
}

# Counts only resources carrying these cost allocation tags, so other workloads in the same account are excluded.
# The tags must be activated as cost allocation tags in Billing before AWS reports cost for them.
variable "cost_filter_tags" {
  type    = map(string)
  default = {}
}

resource "aws_budgets_budget" "monthly" {
  name         = "${var.name}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_limit_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "cost_filter" {
    for_each = length(var.cost_filter_tags) > 0 ? [1] : []
    content {
      name   = "TagKeyValue"
      values = [for k, v in var.cost_filter_tags : format("user:%s$%s", k, v)]
    }
  }

  dynamic "notification" {
    for_each = var.alert_thresholds_usd
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "ABSOLUTE_VALUE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = var.alert_emails
    }
  }
}
