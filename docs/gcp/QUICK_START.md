# GCP development environment: quick start

Seven applications on Google Kubernetes Engine, each with its own public HTTPS address under `tech-reliant.com`. Run every
command from **Git Bash** (or the MSYS2 UCRT64 shell) in the repository root, on the `feature/gcp-deployment` branch.

    cd /c/Users/<you>/OneDrive/Documents/backup/forward-devop-eng/cash-to-order-apps
    git switch feature/gcp-deployment

## 1. Prerequisites

| Tool | Check | Notes |
|---|---|---|
| Git for Windows / UCRT64 | `git --version` | |
| Google Cloud SDK | `gcloud --version` | Run `gcloud` from Git Bash through `~/bin/gcloud` if Git Bash crashes with OpenSSL_Uplink (see TROUBLESHOOTING) |
| kubectl, Helm 3 | `kubectl version --client`, `helm version` | |
| Docker Desktop | `docker info` | Must be running. Used for Terraform 1.10 and image builds |
| Python 3 | `python3 --version` | |
| curl, sha256sum, jq | `curl --version`, `sha256sum --version`, `jq --version` | `jq` is required (database step reads Terraform outputs) |
| PowerShell 7 | `pwsh -v` | Used for public DNS checks (`Resolve-DnsName`) |

Terraform is not needed on the host. It runs in the pinned `hashicorp/terraform:1.10` container.

## 2. Authenticate (run these yourself; they open a browser)

    ! gcloud auth login
    ! gcloud auth application-default login
    gcloud config set project <your-project-id>

Use the `!` prefix in the Claude Code prompt to run them in this session. The application-default login is what the Terraform
container uses; its credentials are mounted read-only.

## 3. Protected local configuration (outside the repository)

Nothing secret or account-specific is committed. Create these two files once:

    mkdir -p ~/.lsk-config && chmod 700 ~/.lsk-config
    cp scripts/gcp/config.example.env ~/.lsk-config/gcp-environment.env
    # edit it: set LSK_GCP_PROJECT_ID

Create the shared demo password file. Type the password when prompted; it is not echoed or stored in shell history:

    ( read -r -s -p "Shared demo password: " PW; echo; umask 077; printf '%s\n' "$PW" > ~/.lsk-config/gcp-demo-password.txt; unset PW )
    chmod 600 ~/.lsk-config/gcp-demo-password.txt

The first line of that file is the shared login password for all seven applications. If the file is absent, Terraform generates
random passwords instead, and the shared login will not work.

Terraform's backend and variables are in `infrastructure/gcp/environments/development/backend.hcl` and `terraform.tfvars`. Copy
the `*.example` files there and fill them in. Both are git-ignored.

## 4. Check the environment (read-only)

    scripts/gcp/deploy.sh status

It prints `ok`/`FAIL`/`WARN` per check, a `RESULT:` line, and the billable inventory. Add `--drift` to also run a plan (no
changes): `scripts/gcp/status.sh --drift`.

## 5. Start

    scripts/gcp/deploy.sh start

This runs preflight, the administrator address check, plan, apply (only with approval), cluster access, add-ons, database
grants, images, Helm, DNS, certificates, verification and the acceptance report. Each step is idempotent. If a step fails, fix
the cause and resume from that step:

    scripts/gcp/deploy.sh start --from <step>

Steps: `preflight cidr plan apply access addons databases images helm dns certs verify report`.

**Plan approval.** When the plan contains changes, `start` stops with exit code 3 and prints the approval command. Review
`infrastructure/gcp/environments/development/tfplan.txt`, then:

    LSK_APPROVED_PLAN=<sha256 printed by start> scripts/gcp/deploy.sh start --from apply

**DNS.** If public DNS does not yet match the seven reserved addresses, `start` prints the A records and waits. Create or correct
them at GoDaddy (section 6), then continue with `scripts/gcp/deploy.sh start --from dns`.

## 6. DNS records (GoDaddy, manual)

`start` prints the current table. Create one A record per host under `tech-reliant.com`, TTL 300. Do not change MX, SPF,
verification or any other record.

| Host | Points to |
|---|---|
| erp | the `lsk-development-erp-ingress` address |
| wms, tms, crm, knowledge, analytics, edi | the matching `lsk-development-<app>-ingress` address |

Read the addresses at any time:

    gcloud compute addresses list --global --filter='name~ingress' --format='table(name,address)'

## 7. Verify logins and demo data

    scripts/gcp/verify-demo-logins.sh ~/.lsk-config/gcp-demo-password.txt

For each host it checks the shared sign-in, the authenticated identity call, the authenticated demo-data collection, the frontend
and, for ERP, the golden order ORD-10245. Only pass/fail lines are printed. No passwords are printed.

Sample authenticated request (the password is read from the protected file, not typed into the command):

    PW="$(head -n 1 ~/.lsk-config/gcp-demo-password.txt)"
    TOKEN="$(curl -s -H 'Content-Type: application/json' -d "{\"username\":\"ada.admin\",\"password\":\"$PW\"}" \
      https://erp.tech-reliant.com/v2/auth/login | python3 scripts/gcp/json-field.py access_token)"
    curl -s -H "Authorization: Bearer $TOKEN" https://erp.tech-reliant.com/v2/sales-orders/ORD-10245
    unset PW TOKEN

## 8. Stop the spend (teardown)

Teardown is described in `docs/gcp/TEARDOWN_RUNBOOK.md`. Planning is safe and changes nothing:

    scripts/gcp/teardown.sh plan

Destruction needs an explicit approval token and is not run by this quick start.

## Documentation

- `docs/gcp/STEP_BY_STEP_STARTUP.md`: start again after a teardown, one step at a time
- `docs/gcp/STEP_BY_STEP_TEARDOWN.md`: tear down with approval, one step at a time
- `docs/gcp/DEPLOYMENT_RUNBOOK.md`: architecture, configuration, the full start sequence
- `docs/gcp/REBUILD_RUNBOOK.md`: recreating the environment after teardown
- `docs/gcp/TEARDOWN_RUNBOOK.md`: backups, destruction, retained resources, billing checks
- `docs/gcp/TROUBLESHOOTING.md`: the problems met during this deployment, and their fixes
- `docs/gcp/COST_72H.md`: cost estimates
