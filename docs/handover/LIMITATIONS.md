# Known limitations, deviations and open work

This list is the honest state of the local build on the date of the last update. Each item says what is missing, what
exists in its place, and what would close it. The requirement-by-requirement status is in `docs/REQUIREMENTS_TRACE.md`.

## Deviations from the mandate (built differently on purpose)

| Area | Mandate | Built | Why | Decision needed |
|---|---|---|---|---|
| Document storage | MinIO | PostgreSQL `bytea` (2 MB attachments in CRM; 5 MB originals in Knowledge) | The MinIO image pull was refused in this environment. | Accept PostgreSQL storage, or provide a reachable MinIO image. |
| Analytics processing | PySpark | Pandas and scikit-learn | PySpark needs a JVM in every analytics image and was not adopted. | Accept pandas, or approve the JVM image. |
| Model tracking | MLflow | In-application model registry (versions, metrics, baselines, `model.trained` and `model.deployed` events) | Not adopted; the registry covers versioning and evaluation. | Accept the in-application registry, or approve MLflow. |
| Product identifiers | `SKU-XXXXX` | Descriptive codes such as `SUGAR-IND-50`, `FG-DEXTROSE-25`. Analytics demand uses `SKU-001` to `SKU-030`, which match no ERP product. | The seed predates the mandate. | Rename the seed codes and map the Analytics demand codes to the ERP products. |
| EDI identifiers | `EDI-XXXXX` | `EDI-<doc type>-<n>` such as `EDI-850-1001` | Same as above. | Accept, or change the generator. |
| EDI compliance | Educational subset | Educational subset of 850, 855, 856, 810, 846 and 997 | As required. Not certified. | None. |

## Full seed profile (mandate section 13): built and measured

`SEED_PROFILE=full` seeds the full volumes. The light profile is the default and is unchanged. Counts below were read
through the live APIs from a full-profile stack (separate compose project, fresh volumes), on the date of the last update:

| Entity | Mandate | Measured | Notes |
|---|---|---|---|
| Customers | 250 | 250 (ERP and CRM) | |
| Customer contacts | 500 | 500 generated, plus the golden contacts (CRM) | The list is paged (default 25, maximum 100). |
| Suppliers | 50 | 50 (ERP) | |
| Products and SKUs | 150 | 150 (ERP) | Descriptive codes, see Deviations. |
| Warehouses | 5 | 5 (WMS) | |
| Warehouse bins | 500 | 500 (WMS) | |
| Sales orders | 5,000 | 5,000 (ERP) | |
| Purchase orders | 1,000 | 1,000 (ERP) | 2,045 purchase order lines. |
| Shipments | 4,000 | 4,000 (TMS) | One shipment per order, as the database requires. |
| Carriers | 20 | 20 (TMS) | |
| Vehicles | 100 | 100 (TMS) | |
| Invoices | 4,000 | 4,000 (ERP) | |
| Payments | 3,000 | 3,000 (ERP) | Each invoice's payments add up to its paid amount. |
| Support cases | 1,500 | 1,541 (CRM) | Includes the golden cases. |
| EDI transactions | 10,000 | 10,000 (EDI) | Generated transactions carry summaries, not raw X12 (see below). |
| Enterprise documents | 100 | 125 (Knowledge) | Includes superseded and expired versions. |
| Historical ML training records | 50,000 | 50,000 shipment rows; 4,000 invoice rows (Analytics) | The training frames are 50,000 rows for delay and complaint models. |

Limits of the full profile:
- Generated EDI transactions have a control number, direction, status and a summary, but no raw X12 text. The raw view is
  empty for them. Golden transactions keep their raw X12.
- Generated cases have an opening event only. Their resolution is recorded on the case.
- The full profile is seeded only into an empty database. An existing light database is not converted.
- Generated order history is the shared synthetic universe. Golden records keep their identifiers.

## Scenarios (section 15): fourteen of sixteen present

Sixteen scenarios are catalogued in `SCENARIOS.md`. Seeded: order fulfilment, delayed shipment, late payment, compensation
requests, expired contract and restricted policy. Created by `scripts/demo_scenarios.py` through the applications' own APIs:
inventory shortage, partial fulfilment, backorder, damaged shipment, incorrect invoice, duplicate purchase order, rejected
compensation and returned goods. Documented: the conflict between the ERP and the WMS for `ORD-10245`. Not yet: missing
shipment information, because the TMS always generates a tracking number.

## Functional limitations

- **Backorders.** `GET /v2/backorders` lists the unshipped remainder of confirmed or partly shipped orders. It does not
  record a stock shortage as the reason. A stock-caused backorder needs a shortage reason, which is not built.
- **Reorder points.** WMS shortages use item reorder points. The seed sets 300 for every item. There is no API to change
  them yet; development changes are made in the database.
- **Audit trail.** Records the method, path, status, actor and correlation ID of each successful write made with a token
  or credential. It does not store before and after values. Sign-ins, successful or failed, are not recorded.
- **Rate limit.** Per process and in memory. A shared limiter is platform work.
- **Quotations and discounts.** A discount above the tier limit is refused. There is no discount approval workflow above
  the limit.
- **Invoices.** Created as pending approval for shipped value and approved by a different person. There is no credit-hold
  automation.
- **Events not emitted yet.** `inventory.shortage_detected` (WMS). TMS exception resolution, rescheduling and driver
  assignment do not emit events. Knowledge permission changes do not emit events.
- **Tracking.** Tracking history is the shipment's event list. Vehicle positions are not modelled. Every tracking response
  is labelled synthetic.
- **Knowledge search.** PostgreSQL keyword search only. No semantic search, by design. Originals are generated PDF and
  DOCX files; previews show extracted text, not rendered pages.
- **Analytics datasets.** CSV and Parquet uploads up to 25 MB. Models are retrained by a manual action, not on a schedule.
- **Customer financial history.** Shows totals and the most recent 50 invoices. No statement export.
- **Webhooks.** One outbound dispatcher per application. Three attempts. No mutual TLS. Destinations are not configured by
  default.
- **Frontend.** Not all lists have every filter a user might want. Pages are functional, not visually polished against a
  design system.

## Verification limitations

- The browser suite runs against the running containers, not in CI. Run it with `npx playwright test --workers=2`. Heavy
  parallel load produced a timing failure once; a single-worker rerun passed.
- The test databases are recreated with `docker compose -f compose.test.yml down -v` before each suite.
- Restart persistence and independent operation were verified in an earlier pass. They must be rerun on the final commit.
- OpenAPI copies in `docs/api-contracts/` are a snapshot. Regenerate them after any route change.

## Documentation limitations

- Per-application READMEs describe how to run and test each application. They are not full user manuals.
- The data dictionary is generated from the live databases by `scripts/data_dictionary.py`. Regenerate it after a
  migration.
- No handover sign-off has been given by the customer.

## Security notes for the receiving engineer

- Every password, signing key and database credential in this repository is for local development. The demo password
  is `dev-only-password`. Replace them before any shared deployment.
- Signing keys are generated per application at first start under each application's data directory.
- The machine credential format is `lsk_<id>.<secret>`. Only a hash of the secret is stored.
