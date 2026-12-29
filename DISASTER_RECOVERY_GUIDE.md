# Disaster recovery guide: AWS

## What is protected

| Asset | Protection | Recovery point | Recovery time (target, not tested) |
|---|---|---|---|
| RDS (seven databases) | Automated backups (7 days, development; 14 days recommended for production-style), point-in-time recovery, Multi-AZ in production-style | Up to 5 minutes (PITR) | Restore to a new instance: about one hour for this data size (estimate) |
| S3 buckets | Versioning, 90-day retention of old versions | Last written version | Minutes; object-level |
| Secrets Manager | 30-day recovery window | Last version | Minutes |
| EKS workloads | Stateless pods; Helm releases in Git and the chart | Redeploy from Git and ECR | About 30 minutes for a rebuilt cluster (estimate) |
| Terraform state | Versioned S3 bucket | Previous state version | Minutes |
| Application signing keys | Stored on the pod's data volume (PVC in production-style) | Volume snapshot | Not tested |

## What is not protected

- Development: a single-AZ database. An availability zone failure stops the database until it is restored.
- The application signing keys are per application; losing a key invalidates user tokens (users sign in again).
- Container images are retained by the lifecycle policy (30 most recent). Older images must be rebuilt from Git.
- Analytics model artifacts on the data volume are not in S3 yet; they are rebuilt from the synthetic history by the
  training job.

## Recovery procedure (database)

Follow docs/aws/RESTORE.md. Restore to a new instance, verify application records, then switch the secret. Do not restore
over the live instance.

## Recovery procedure (cluster)

1. Recreate the cluster from Terraform (approved plan).
2. Run `platform-addons.sh` and `bootstrap-databases.sh` (the database roles must match the restored instance).
3. Render values and run `helm-deploy.sh`.
4. Run `smoke-test.sh`.

## Testing

Not run. A disaster-recovery drill (restore to a new instance, run the seven applications against it, verify a known record)
must be performed before any production-style use. Record the result in TEST_REPORT.md.
