# GCP development troubleshooting

Each entry is a problem met during this deployment. "Fixed in" names the file where the correction now lives, so a rebuild does
not repeat the investigation. Entries marked *workaround* depend on the local network, not on the repository.

## Ingress and load balancers

**Ingress has no address; no forwarding rules; certificates stay `Provisioning`.**
Cause: the GKE HTTP load-balancing add-on was not enabled, so the Ingress controller did not run.
Fixed in: `infrastructure/gcp/modules/gke/main.tf` (`addons_config.http_load_balancing.disabled = false`).
Check: `gcloud container clusters describe <cluster> --zone <zone> --format='value(addonsConfig.httpLoadBalancing.disabled)'` must print `false`.

**Ingress is ignored by the controller (no address), although `spec.ingressClassName: gce` is set.**
Cause: on this cluster the controller selects Ingresses by the legacy annotation, not by `spec.ingressClassName`.
Fixed in: `deployment/gcp/values/common.yaml`: `kubernetes.io/ingress.class: "gce"` and `className: ""`. Regression test:
`scripts/gcp/tests/test-ingress.sh`.
Do not add `ingressClassName` back for GCP. The AWS overlay is separate.

**`gce` IngressClass object absent.**
During this deployment the object was missing and was created manually, after which the controller ran. Whether a rebuild needs it
has not been verified. After a rebuild, check `kubectl get ingressclass` and the seven ingress addresses before concluding it is fine.

**Managed certificate `FailedNotVisible`.**
Cause: no load balancer existed yet, so Google could not reach the host to validate it. It clears once the load balancer serves
the host and DNS points to the reserved address.
Action: confirm the seven addresses (section 'DNS' below), then wait. `start --from certs` waits up to 45 minutes.

**Certificate stays `Provisioning` for a long time.**
Usual cause: DNS does not yet resolve to the reserved address from a public resolver. Check each host with
`scripts/gcp/status.sh`, then correct the GoDaddy A record. Managed certificates can take up to about an hour after DNS is right.

## DNS

**Public DNS returns an old address, or nothing.**
Cause: the A record at GoDaddy is missing or points to a previous (released) address. Rebuilds allocate new addresses.
Action: `gcloud compute addresses list --global --filter='name~ingress' --format='table(name,address)'`, then update the seven
A records. Only the seven application records change.
Note: TTL is 300 seconds, so changes are usually visible within minutes.

**Windows `nslookup` output is hard to parse.**
Use the PowerShell resolver instead: `Resolve-DnsName <host> -Server 8.8.8.8 -Type A`. The scripts do this in `lib.sh`.

## Administrator public IP

**`kubectl` or Helm times out (TCP timeouts to the API endpoint).**
Cause: the GKE control-plane allowlist holds the previous administrator address. Home and mobile addresses change.
Action: `scripts/gcp/reconcile-admin-cidr.sh --apply`. It updates the live allowlist and the local `terraform.tfvars` to a single
`/32`. `start` runs this automatically. Never widen the allowlist to a range.

**Terraform shows a one-line change to the allowlist display name.**
Cause: the allowlist entry had no display name; Terraform added `administrator`. Resolved by an approved apply of the
reconciliation plan. It should not recur unless the allowlist is edited outside Terraform.

## Windows TLS interception (local environment)

**`x509: certificate signed by unknown authority` from Terraform, gcloud, AWS CLI or pip.**
Cause: a local security product re-signs TLS traffic (issuer seen: "Avast Web/Mail Shield Root").
Workaround (local only): export the Windows trusted roots to a PEM file and point the tools at it
(`CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE`, `AWS_CA_BUNDLE`). Verification stays on. Never set `NODE_TLS_REJECT_UNAUTHORIZED=0`,
`--trusted-host` or any other bypass.
Terraform: run it in the pinned container (`scripts/gcp/tf.sh`), as the scripts do.

**`kubectl` fails with an untrusted-root error for the GKE endpoint.**
Cause: the local product re-signs the Kubernetes API endpoint. Action: exclude the endpoint from interception, or run from an
unintercepted network. Do not disable verification and do not use `--insecure-skip-tls-verify`.

**`curl --cacert` fails with schannel errors.**
Use Windows' own trust store: plain `curl` (Schannel) without `--cacert` succeeds for these hosts.

## Terraform provider initialisation

**`missing or corrupted provider plugins … no package … cached in .terraform`.**
Cause: a provider download was interrupted or intercepted, and the host cache is inconsistent.
Action: remove the environment's `.terraform` directory and run init again through the container, or use `scripts/gcp/tf.sh`.
Git-ignored; safe to delete.

**Host Terraform is version 1.17 but the repository pins 1.10.**
The scripts use the pinned container image (`LSK_TF_IMAGE`, default `hashicorp/terraform:1.10`). `required_version` in the module is
`>= 1.10.0, < 2.0.0`.

## Service Networking and Workload Identity dependencies

**First apply: `invalid credentials` from Service Networking.**
Cause: a transient failure while the private service connection for Cloud SQL was being created.
Action: run the apply again. It is idempotent and succeeded on retry.

**Workload Identity bindings fail with "Identity Pool does not exist".**
Cause: a race. The identity pool is created by the cluster; bindings were attempted first.
Action: plan and apply again once the cluster exists. The apply succeeded on the next run.

## Database grants

**`ALTER DATABASE … OWNER TO <app>_app` fails: "must be able to SET ROLE".**
Cause: the Cloud SQL master user cannot assume the application roles.
Fixed in: `scripts/gcp/bootstrap-databases.sh`. Ownership is not transferred. Each application role gets `CONNECT` and `CREATE`/
`USAGE` on the public schema.

**asyncpg rejects `?ssl=require` in the database URL (`CantChangeRuntimeParamError`).**
Cause: `ssl` is a query parameter the application's URL carries; asyncpg does not accept it as a runtime setting.
Fixed in: `scripts/gcp/set-demo-password.py` strips the query and requests TLS explicitly (TLS stays required). The applications
themselves connect with their own configuration and are unaffected.

## Shared demo password and Terraform state

**After a Terraform apply, the shared password stops working on new deployments.**
Cause: the secrets module generated a random `DEMO_PASSWORD` per application. A password changed directly in Secret Manager
differs from Terraform state, so a plan shows the secret versions as "must be replaced" and an apply would restore random values.
Fixed in: `infrastructure/gcp/modules/secrets/main.tf` (`demo_password`, sensitive, `coalesce` with the random value) and
`scripts/gcp/lib.sh` / `deploy.sh`, which pass `TF_VAR_demo_password` from `~/.lsk-config/gcp-demo-password.txt`.
Rule: never change a secret or a password outside Terraform, or change it with `scripts/gcp/set-demo-password.sh`, which also
updates the database. Run `deploy.sh plan` before any apply; with the password file present it should report no changes.

**Login returns 200 but `/v2/auth/me` returns 401.**
Cause (in a verification script, not the applications): the response body was lost in a subshell, so the token was empty.
Fixed in: `scripts/gcp/verify-demo-logins.sh` (login runs in the current shell).

## Shell and Windows tooling

**`gcloud` in Git Bash crashes with `OPENSSL_Uplink`.**
Workaround: call the Windows binary through `cmd.exe` (a wrapper in `~/bin/gcloud`), or run gcloud from PowerShell with
`C:\Users\<you>\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd`.

**Git Bash rewrites `/tmp/...` inside `kubectl exec` arguments into a Windows path.**
Fixed in: `scripts/gcp/set-demo-password.sh` sets `MSYS_NO_PATHCONV=1` on the `kubectl` calls only.
Do not set it globally: `gcloud` calls depend on normal path handling.

**`curl` exits with code 23 ("failed writing received data to disk") when writing to a `/tmp` file.**
Cause: `mktemp` returns a Git Bash `/tmp` path that Windows curl cannot write. Fixed in `verify-demo-logins.sh`, which keeps
responses in variables.

**Inline multi-line `python3 -c` breaks in this shell.**
Put the code in a file and run it (`scripts/gcp/json-field.py`).

## Budget and quota

**Billing budget call returns 403.**
Cause: application-default credentials need a quota project for billing APIs.
Fixed in: `infrastructure/gcp/environments/development/main.tf` (`user_project_override = true`, `billing_project`).

## Pods and capacity

**Pods stay `Pending` with `Insufficient cpu`.**
Cause: the node pool is limited to its maximum (currently 2 nodes, the same as its minimum). Raising it is a Terraform change.
Action: check `kubectl get events -A`. Reduce requests in the Helm values only if the application can run with less.

## Application checks

**Knowledge has no `/v2/dashboard` route and returns 404.**
Not an outage. Knowledge's demo-data check uses `/v2/libraries` (`verify-demo-logins.sh`). Each other application uses `/v2/dashboard`.
