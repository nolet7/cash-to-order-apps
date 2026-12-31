# Disaster recovery guide: GCP

## What is protected

| Asset | Protection | Recovery point | Recovery time (target, not tested) |
|---|---|---|---|
| Cloud SQL (seven databases) | Automated backups (7 days development, 14 days production-style), point-in-time recovery, regional standby in production-style | Up to about 5 minutes (point-in-time) | Clone to a new instance: about one hour for this data size (estimate) |
| Cloud Storage buckets | Versioning, old versions deleted after 90 days | Last written version | Minutes; object-level |
| Secret Manager | Versioned secret values | Previous version | Minutes |
| GKE workloads | Stateless pods; Helm chart in Git and images in Artifact Registry | Redeploy from Git and Artifact Registry | About 30 minutes for a rebuilt cluster (estimate) |
| Terraform state | Versioned Cloud Storage bucket | Previous state version | Minutes |
| Application signing keys | Persistent volume (PVC) on the pod | Volume snapshot | Not tested |

## What is not protected

- Development: a zonal Cloud SQL instance. A zone failure stops the database until it is restored.
- The application signing keys are per application; losing a key invalidates user tokens (users sign in again).
- Container images are retained by the cleanup policy (30 most recent versions). Older images must be rebuilt from Git.
- Analytics model artifacts on the data volume are not in Cloud Storage yet; the training job rebuilds them from the synthetic history.

## Recovery procedure (database)

Follow docs/gcp/RESTORE.md. Clone to a new instance, verify application records, then switch the secret. Do not restore over
the live instance.

## Recovery procedure (cluster)

1. Recreate the cluster from Terraform (approved plan).
2. Run `platform-addons.sh` and `bootstrap-databases.sh`.
3. Render values and run `helm-deploy.sh`.
4. Wait for the managed certificates to become `Active` (DNS unchanged) and run `smoke-test.sh`.

## Testing

Not run. A disaster-recovery drill (clone the database, run the seven applications against it, verify a known record) must be
performed before any production-style use. Record the result in TEST_REPORT.md.
