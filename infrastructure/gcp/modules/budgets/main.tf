# Billing budget with notifications only. A budget does not stop spending. Alerts go to email channels.
resource "google_monitoring_notification_channel" "email" {
  for_each     = toset(var.alert_emails)
  display_name = "LSK budget ${each.value}"
  type         = "email"

  labels = {
    email_address = each.value
  }
}

resource "google_billing_budget" "this" {
  billing_account = var.billing_account_id
  display_name    = var.name

  budget_filter {
    projects = ["projects/${var.project_number}"]
  }

  amount {
    specified_amount {
      currency_code = "USD"
      units         = tostring(var.amount)
    }
  }

  threshold_rules {
    threshold_percent = 0.8
  }

  threshold_rules {
    threshold_percent = 1.0
    spend_basis       = "FORECASTED_SPEND"
  }

  all_updates_rule {
    monitoring_notification_channels = [for c in google_monitoring_notification_channel.email : c.id]
    schema_version                   = "1.0"
  }
}

output "budget_name" {
  value = google_billing_budget.this.display_name
}

variable "name" {
  type = string
}

variable "billing_account_id" {
  type = string
}

variable "project_number" {
  type = string
}

variable "amount" {
  type = number
}

variable "alert_emails" {
  type = list(string)
}
