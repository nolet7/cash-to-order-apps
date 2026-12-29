# Rollback guide: AWS

## One application (Helm)

```bash
scripts/aws/rollback.sh erp            # previous revision
scripts/aws/rollback.sh erp 7          # a specific revision from `helm -n lsk-erp history erp`
scripts/aws/smoke-test.sh rtellus-maint.com   # confirm the host is healthy after rollback
```

Helm keeps five revisions (`revisionHistoryLimit: 5` on the Deployment). A rollback restores the previous image tag and
configuration. It does not reverse database changes.

## Database

Application migrations run at startup. A migration that has already run is not reversed by a Helm rollback. Two options:

1. Restore from the last snapshot to a new instance (docs/aws/RESTORE.md), then point the application's secret at it and
   redeploy. This loses writes made after the snapshot.
2. For a bad migration in one application, use that application's own downgrade procedure (Alembic `downgrade`) after a
   manual snapshot (`scripts/aws/db-backup.sh`).

Always take a snapshot before a release that changes the schema.

## Infrastructure

Terraform rollback is a new reviewed plan that restores the previous configuration. Never roll back by re-applying an old
plan file: plans are single-use and approval is tied to one plan's hash.

## Checklist

- [ ] Identify the bad revision (`helm history`, the Git SHA of the image).
- [ ] Take a manual snapshot if the database changed.
- [ ] Roll back the one application.
- [ ] Run the smoke test for its hostname.
- [ ] Record the incident and the revision in IMPLEMENTATION_STATUS.md.
