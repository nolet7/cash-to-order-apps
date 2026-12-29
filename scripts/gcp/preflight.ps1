# PowerShell equivalent of scripts/gcp/preflight.sh: verifies tools, the active project and billing. Creates nothing.
$ErrorActionPreference = "Stop"

if (-not $env:LSK_GCP_PROJECT_ID) { throw "Set LSK_GCP_PROJECT_ID to the approved project ID." }
if (-not $env:LSK_GCP_REGION) { $env:LSK_GCP_REGION = "us-central1" }

foreach ($tool in @("terraform", "helm", "kubectl", "gcloud", "docker")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "missing tool: $tool" }
    Write-Output "ok tool: $tool"
}

$active = (gcloud config get-value project 2>$null).Trim()
if ($active -ne $env:LSK_GCP_PROJECT_ID) {
    throw "refusing to continue: active project '$active' is not the approved '$($env:LSK_GCP_PROJECT_ID)'"
}
Write-Output "ok project: $active (approved)"

$billing = (gcloud billing projects describe $env:LSK_GCP_PROJECT_ID --format='value(billingEnabled)').Trim()
if ($billing -ne "True") { throw "billing is not enabled on $($env:LSK_GCP_PROJECT_ID)" }
Write-Output "ok billing: enabled"
Write-Output "ok region: $($env:LSK_GCP_REGION)"
Write-Output "preflight passed"
