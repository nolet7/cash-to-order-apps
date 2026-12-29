# Restore the shared RDS instance (AWS)

Restore to a new instance. Do not restore over the live instance.

1. Choose the recovery point: a manual snapshot (`scripts/aws/db-backup.sh`) or a point in time within the backup window.
2. Restore:
   ```bash
   aws rds restore-db-instance-to-point-in-time --source-db-instance-identifier lsk-development-pg \
     --target-db-instance-identifier lsk-development-pg-restore --use-latest-restorable-time
   ```
   or `aws rds restore-db-instance-from-db-snapshot` for a snapshot. Use the same VPC subnet group and the database
   security group.
3. Wait until available. Check that all seven databases exist and that the roles from `bootstrap-databases.sh` are present.
4. Verify known records through the restored instance (for example ORD-10245 in the ERP database) before cutover.
5. Cutover: update the endpoint in the Secrets Manager runtime secrets (DATABASE_URL host), then `helm upgrade` or restart
   each application. Keep the old instance until verification is complete.
6. Record the recovery in IMPLEMENTATION_STATUS.md.
