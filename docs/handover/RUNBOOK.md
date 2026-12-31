# Operations runbook

For the engineer who runs the local deployment. Commands are for a shell in the repository root on the machine that runs
Docker. Container names follow the compose project `cash-to-order-apps`.

## Start, stop and status

```bash
docker compose up -d --build              # build and start all seven applications and their databases
docker compose up -d --build erp          # rebuild and restart one application
docker compose stop                       # stop everything, keep data volumes
docker compose ps                         # status of each container
for p in 8101 8102 8103 8104 8105 8106 8107; do curl -s -o /dev/null -w "$p %{http_code}\n" http://localhost:$p/readyz; done
```

An application is ready when `/readyz` returns 200. `/healthz` says only that the process is alive. An application that is
not ready reports the database as the dependency that failed.

## Logs

```bash
docker compose logs -f erp                # one application
docker compose logs --since 1h wms        # recent entries
```

Logs are structured. Search by `correlation_id` to follow one request across the application's own records.

## Backup

Each application has its own database. Back up each one separately. Nothing is shared.

```bash
mkdir -p backups
for pair in erp:erp_app wms:wms_app tms:tms_app crm:crm_app knowledge:knowledge_app analytics:analytics_app edi:edi_app; do
  db=${pair%%:*}; user=${pair##*:}
  docker exec cash-to-order-apps-$db-db-1 pg_dump -U $user -d $db -F c > backups/$db-$(date +%Y%m%d).dump
done
```

Also back up the signing keys and the analytics data lake. Both live in each application's data volume. The data
lake holds Parquet layers and trained model files.

```bash
docker run --rm -v cash-to-order-apps_analytics-data:/data -v "$PWD/backups:/backup" alpine tar czf /backup/analytics-lake-$(date +%Y%m%d).tgz -C /data .
```

The volume name follows the compose project. Check `docker volume ls` if it differs.

## Restore

Restore one database at a time. Stop the application first so it does not write during the restore.

```bash
docker compose stop erp
docker exec -i cash-to-order-apps-erp-db-1 pg_restore -U erp_app -d erp --clean --if-exists < backups/erp-20261229.dump
docker compose start erp
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8101/readyz
```

After a restore, check the application's records through its API, for example `GET /v2/sales-orders/ORD-10245` for ERP, and
check `/v2/audit-events` to see the restored history.

Restore is verified for the restart-persistence case only. A full disaster-recovery drill has not been run.

## Database migrations

Migrations run at application start, in order, from each application's `migrations/versions` folder. To apply a new
migration to a running deployment, rebuild and restart that application. A failed migration stops the application from
becoming ready; read its log before retrying.

## Signing keys and token invalidation

- Each application signs its tokens with its own key, stored in its data volume.
- Deleting the key file and restarting the application issues a new key. Every existing user token then fails verification,
  and users sign in again. Machine credentials are unaffected because they are checked against the database.
- To revoke a machine credential, use `POST /v2/api-credentials/{id}/revoke`. It takes effect at once.

## Rate limits

- Default 1,200 requests per minute per caller. Change it with `RATE_LIMIT_PER_MINUTE` in the application's environment,
  then restart the application.
- A caller that sees `429` should wait the number of seconds in `Retry-After`.
- Health and metrics endpoints are not limited, so monitoring is not affected.

## Webhooks

- An application delivers outbound events only to subscriptions an administrator created. Disable a subscription with
  `POST /v2/webhooks/{id}/disable` to stop delivery at once.
- Check the delivery history at `GET /v2/webhooks/deliveries` when a receiver reports missing events.
- Retries are bounded (three attempts). After that, the delivery is recorded as failed. Re-create the event by correcting the
  receiver and re-running the business action only if the action is idempotent.

## Resetting a development database

This removes all records in one application. Use it only on a development machine.

```bash
docker compose stop erp
docker volume rm cash-to-order-apps_erp-data cash-to-order-apps_erp-pgdata 2>/dev/null
docker compose up -d erp
```

The volume names follow the compose project. Check `docker volume ls` first. The application re-runs its migrations and seed
on start.

## Full seed profile

Run the full profile in its own compose project, so that an existing deployment's volumes are not touched. The two stacks
use the same host ports, so stop the running one first.

```bash
docker compose stop                                              # keep the light stack's data
COMPOSE_PROJECT_NAME=lskfull SEED_PROFILE=full docker compose up -d --build
# ... check /readyz on 8101 to 8107 and the counts in LIMITATIONS.md ...
COMPOSE_PROJECT_NAME=lskfull docker compose stop
docker compose up -d                                             # restore the light stack
```

The full profile seeds only an empty database, so the separate project is the only safe route for an existing deployment.

## Test databases

```bash
docker compose -f compose.test.yml down -v                     # recreate every test database
docker compose -f compose.test.yml run --build --rm erp-tests  # run one application's suite
```

Run the suite after `down -v` whenever a migration changed. Test databases are in memory (tmpfs), so their data does not
survive `down`.

## Browser tests

```bash
cd $TMP/pw && npm install @playwright/test@1.52.0 && npx playwright install chromium
cp <repo>/e2e/*.ts . && npx playwright test --workers=2
```

Use two workers. Seven projects at full parallelism can make page loads time out on a small machine.

## Data dictionary

```bash
python scripts/data_dictionary.py     # rewrites docs/handover/DATA_DICTIONARY.md from the live databases
```

## Escalation for a customer deployment

This runbook covers the local build. A customer deployment needs a platform owner, a monitoring service and a change
process. Those are reserved for the external engineer and the platform work described in the mandate.

## Leftover volume

`cash-to-order-apps_kafka-data` is left over from the Kafka stack that the independent-applications change removed. Nothing
uses it. Confirm it is empty (`docker run --rm -v cash-to-order-apps_kafka-data:/d alpine ls -la /d`), then remove it with
`docker volume rm cash-to-order-apps_kafka-data`.
