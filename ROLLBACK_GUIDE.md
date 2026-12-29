# Rollback guide: GCP

## One application (Helm)

```bash
scripts/gcp/rollback.sh erp            # previous revision
scripts/gcp/rollback.sh erp 7          # a specific revision from `helm -n lsk-erp history erp`
scripts/gcp/smoke-test.sh tech-reliant.com   # confirm the host is healthy after rollback
```

Helm keeps five revisions (`revisionHistoryLimit: 5`). A rollback restores the previous image tag and configuration. It does
not reverse database changes.

## Database

Application migrations run at startup. A migration that has already run is not reversed by a Helm rollback. Two options:

1. Restore to a new Cloud SQL instance from a backup or to a point in time (docs/gcp/RESTORE.md), point the application's
   secret at it, and redeploy. Writes made after the recovery point are lost.
2. For a bad migration in one application, use that application's own downgrade procedure (Alembic `downgrade`) after a
   labelled backup (`scripts/gcp/db-backup.sh`).

Take a backup before any release that changes the schema.

## Infrastructure

Terraform rollback is a new reviewed plan that restores the previous configuration. Never roll back by re-applying an old plan
file: plans are single-use and approval is tied to one plan's hash.

## Checklist

- [ ] Identify the bad revision (`helm history`, the Git SHA of the image).
- [ ] Take a labelled backup if the database changed.
- [ ] Roll back the one application.
- [ ] Run the smoke test for its hostname.
- [ ] Record the incident and the revision in IMPLEMENTATION_STATUS.md.
