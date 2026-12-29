# PowerShell equivalent of scripts/aws/preflight.sh: verifies tools and the approved AWS account before any plan or apply.
# Usage: $env:LSK_AWS_ACCOUNT_ID = "123456789012"; .\scripts\aws\preflight.ps1
$ErrorActionPreference = "Stop"

if (-not $env:LSK_AWS_ACCOUNT_ID) { throw "Set LSK_AWS_ACCOUNT_ID to the approved AWS account ID." }
if (-not $env:LSK_AWS_REGION) { $env:LSK_AWS_REGION = "us-east-2" }

foreach ($tool in @("terraform", "helm", "kubectl", "aws", "docker")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "missing tool: $tool" }
    Write-Output "ok tool: $tool"
}

$identity = aws sts get-caller-identity --output json | ConvertFrom-Json
if ($identity.Account -ne $env:LSK_AWS_ACCOUNT_ID) {
    throw "refusing to continue: active account $($identity.Account) does not match the approved $($env:LSK_AWS_ACCOUNT_ID)"
}
Write-Output "ok account: $($identity.Account) (approved)"
Write-Output "ok region: $($env:LSK_AWS_REGION)"
terraform version | Select-Object -First 1
helm version --short
Write-Output "preflight passed"
