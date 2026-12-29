# Restore the shared Cloud SQL instance (GCP)

Restore to a new instance. Do not restore over the live instance.

1. Choose the recovery point: an on-demand or automated backup (`gcloud sql backups list --instance=lsk-<env>-pg`) or a
   point in time within the retention window.
2. Clone to a new instance at a point in time:
   ```bash
   gcloud sql instances clone lsk-development-pg lsk-development-pg-restore \
     --point-in-time=2026-12-29T10:00:00Z
   ```
   or restore a backup into a new instance with `gcloud sql backups restore`. Use the same network (private IP).
3. Wait until the instance is `RUNNABLE`. Check that all seven databases and the `<app>_app` roles exist.
4. Verify known records through the restored instance (for example ORD-10245 in the ERP database) before cutover.
5. Cutover: update the `DATABASE_URL` host in the Secret Manager runtime secrets (or change the Terraform `db_host` and apply
   after approval), then redeploy or restart each application. Keep the old instance until verification is complete.
6. Record the recovery in IMPLEMENTATION_STATUS.md.
