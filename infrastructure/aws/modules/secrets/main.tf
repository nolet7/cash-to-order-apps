terraform {
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.80" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
}

variable "name" { type = string }

variable "applications" {
  type        = list(string)
  description = "Application names. Each gets one Secrets Manager secret for its runtime settings."
}

variable "kms_key_arn" { type = string }

variable "db_host" { type = string }

variable "db_port" { type = number }

variable "db_master_username" { type = string }

variable "db_master_password" {
  type      = string
  sensitive = true
}

variable "tags" {
  type    = map(string)
  default = {}
}

# The application database users and passwords are created by the bootstrap job (scripts/aws/bootstrap-databases.sh),
# which writes the final DATABASE_URL into the secret for each application. Terraform creates the empty secret,
# the generated application key material and the demo password, so that no value is typed into a file.
resource "random_password" "demo" {
  length  = 24
  special = false
}

resource "random_password" "db" {
  for_each = toset(var.applications)
  length   = 32
  special  = false
}

resource "aws_secretsmanager_secret" "app" {
  for_each                = toset(var.applications)
  name                    = "${var.name}/${each.value}/runtime"
  description             = "Runtime settings for the ${each.value} application (DATABASE_URL, DEMO_PASSWORD)"
  kms_key_id              = var.kms_key_arn
  recovery_window_in_days = 30
  tags                    = var.tags
}

resource "aws_secretsmanager_secret_version" "app" {
  for_each  = toset(var.applications)
  secret_id = aws_secretsmanager_secret.app[each.value].id
  secret_string = jsonencode({
    DATABASE_URL  = "postgresql+asyncpg://${each.value}_app:${random_password.db[each.value].result}@${var.db_host}:${var.db_port}/${each.value}?ssl=require"
    DB_USER       = "${each.value}_app"
    DB_PASSWORD   = random_password.db[each.value].result
    DEMO_PASSWORD = random_password.demo.result
  })
}

resource "aws_secretsmanager_secret" "rds_master" {
  name                    = "${var.name}/rds/master"
  description             = "RDS PostgreSQL master credentials. Used only by the bootstrap job; never mounted into applications."
  kms_key_id              = var.kms_key_arn
  recovery_window_in_days = 30
  tags                    = var.tags
}

resource "aws_secretsmanager_secret_version" "rds_master" {
  secret_id = aws_secretsmanager_secret.rds_master.id
  secret_string = jsonencode({
    username = var.db_master_username
    password = var.db_master_password
    host     = var.db_host
    port     = var.db_port
  })
}

output "secret_arns" {
  value = { for k, s in aws_secretsmanager_secret.app : k => s.arn }
}

output "rds_master_secret_arn" {
  value = aws_secretsmanager_secret.rds_master.arn
}
