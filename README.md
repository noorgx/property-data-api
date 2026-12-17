# UK Property Data API

Showcase project (not client work). UK property sales sold as a data product. Data comes from HM Land Registry Price Paid Data and the UK House Price Index (open government data), collected by an Airflow pipeline and cleaned with dbt.

- **REST API:** keyed, with plans, rate limits and quotas.
- **Webhooks:** signed, with retries and replay.
- **Files:** daily CSV and Excel.
- **Pipeline:** Airflow 3.4 and dbt 1.12 on Postgres 17.
- **Stack:** FastAPI, Redis 8, S3 (MinIO locally), Terraform (AWS ECS, RDS, ElastiCache).

![Developer portal](docs/portal.png)

## Results

| What | Number |
|---|---|
| Real data loaded | **1,085,447 sales** (Nov 2026 monthly update + full 2025 file) and 152,730 HPI rows; 1,004,363-row file loaded in 72 s; whole DAG incl. dbt build and tests 164 s |
| Unchanged source | second run: HPI `skipped_unchanged` (ETag / sha256), DAG short-circuits, 0 webhooks |
| Change handling (CI, recorded files) | month 2 = 5,000 new, 200 corrections, 100 withdrawals, 5,000 repeats: applied as **5,000 / 200 / 100 / 5,000 unchanged**, exactly |
| API load (k6, 1.09M rows, 2 API processes) | 150 req/s: p95 3.9 ms, 0 errors; cache-miss queries p95 4.3 ms. 1,200 req/s: 0 errors, cache-miss p95 4.6 ms |
| Webhooks | signatures match the Standard Webhooks spec vector; flaky receiver delivered on attempt 3; dead endpoint parked after 6 attempts and replayable |
| Rate limits | free key: 60 per minute, then 429 with `Retry-After` and problem+json |
| Tests | 12 unit, 8 end-to-end (3 real Airflow DAG runs), 17 dbt data tests (all passing on the 1.09M-row build), OpenAPI contract check, Terraform validate, weekly live-source check |

Local stack with the real 1.09M-row load.

## What testing found

Not recorded for this project beyond the numbers above.

## How it works

```
Airflow (daily 06:00)
  discover  GOV.UK search + content API -> newest UK-HPI-full-file-YYYY-MM.csv
  fetch     If-None-Match / If-Modified-Since, sha256 vs last load  -> unchanged: stop here
  land      S3 landing/<source>/<day>/<sha>.csv (exact bytes kept)
  load      COPY -> MERGE ... RETURNING merge_action(): A/C/D records, identical rows skipped, changes -> change_log
  dbt build staging views, incremental fct_sales, district_monthly, hpi_regions + tests (fail = no publish)
  publish   feeds/<day>/changes.csv|.xlsx, district_monthly.csv; webhook outbox; data_version + 1
```

- **API** ([ADR 4](docs/adr/0004-api-keys-limits-cache.md)): `X-API-Key` (sha256 stored, shown once). Plans free
  60/min 1k/day, pro 600/min 100k/day, enterprise 60k/min. One Redis Lua call counts minute and day. Reads cached
  under the data version, so a publish invalidates everything at once; ETag + 304; keyset pagination; RFC 9457 errors.
- **Webhooks** ([ADR 5](docs/adr/0005-webhooks-outbox.md)): outbox table, workers claim with `SKIP LOCKED`, Standard
  Webhooks HMAC signatures, backoff 10 s x 2^n with jitter, dead after 6, replay endpoint. `sale.*` events can be
  filtered by district; `batch.completed` once per publish.
- **Contracts**: [contracts/openapi.json](contracts/openapi.json) (generated from the DTOs, CI fails if stale),
  [contracts/asyncapi.yaml](contracts/asyncapi.yaml) for webhooks.

| Endpoint | |
|---|---|
| `GET /v1/sales` | filters: district, postcode prefix, property_type, min/max price, from/to; `cursor` |
| `GET /v1/sales/{id}` | one sale |
| `GET /v1/districts/{district}/stats` | monthly sales, median and mean price, mix by type |
| `GET /v1/hpi/{area_code}` | House Price Index series |
| `GET /v1/feeds` | daily files, presigned links |
| `POST/GET/DELETE /v1/webhooks`, `GET .../deliveries`, `POST .../retry` | subscriptions and delivery log |
| `GET /v1/usage`, `/portal` | usage and the developer portal (Tabler) |

## Screenshots

<!-- gallery:screenshots:start -->
5 screenshots from local runs (showcase, not client data).

<table>
<tr><td width="50%" valign="top"><a href="docs/screenshots/01-portal-dashboard.png"><img src="docs/screenshots/01-portal-dashboard.png" alt="Developer portal: plan, usage against quota, rate limit, data version, daily files"></a><br><sub>Developer portal: plan, usage against quota, rate limit, data version, daily files</sub></td><td width="50%" valign="top"><a href="docs/screenshots/02-api-docs.png"><img src="docs/screenshots/02-api-docs.png" alt="API (OpenAPI 3.1): sales, areas, feeds, usage, webhooks"></a><br><sub>API (OpenAPI 3.1): sales, areas, feeds, usage, webhooks</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/03-airflow-runs.png"><img src="docs/screenshots/03-airflow-runs.png" alt="Airflow: last runs, 0 failed; slowest task is the PPD load"></a><br><sub>Airflow: last runs, 0 failed; slowest task is the PPD load</sub></td><td width="50%" valign="top"><a href="docs/screenshots/04-airflow-dag.png"><img src="docs/screenshots/04-airflow-dag.png" alt="DAG: discover, ingest PPD + HPI, short-circuit when nothing changed, dbt build, publish"></a><br><sub>DAG: discover, ingest PPD + HPI, short-circuit when nothing changed, dbt build, publish</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/05-api-response.png"><img src="docs/screenshots/05-api-response.png" alt="Response: real Land Registry sales, keyset cursor, licence attribution"></a><br><sub>Response: real Land Registry sales, keyset cursor, licence attribution</sub></td></tr>
</table>
<!-- gallery:screenshots:end -->

## Architecture

<!-- gallery:architecture:start -->
Nine draw.io diagrams; source in `docs/diagrams/architecture.drawio`. Click for full size.

<table>
<tr><td width="33%" valign="top"><a href="docs/diagrams/1-context.png"><img src="docs/diagrams/1-context.png" alt="1. System context"></a><br><sub>1. System context</sub></td><td width="33%" valign="top"><a href="docs/diagrams/2-containers.png"><img src="docs/diagrams/2-containers.png" alt="2. Containers"></a><br><sub>2. Containers</sub></td><td width="33%" valign="top"><a href="docs/diagrams/3-deployment.png"><img src="docs/diagrams/3-deployment.png" alt="3. Deployment"></a><br><sub>3. Deployment</sub></td></tr>
<tr><td width="33%" valign="top"><a href="docs/diagrams/4-data-flow.png"><img src="docs/diagrams/4-data-flow.png" alt="4. Data flow"></a><br><sub>4. Data flow</sub></td><td width="33%" valign="top"><a href="docs/diagrams/5-sequence.png"><img src="docs/diagrams/5-sequence.png" alt="5. Sequence"></a><br><sub>5. Sequence</sub></td><td width="33%" valign="top"><a href="docs/diagrams/6-use-cases.png"><img src="docs/diagrams/6-use-cases.png" alt="6. Use cases"></a><br><sub>6. Use cases</sub></td></tr>
<tr><td width="33%" valign="top"><a href="docs/diagrams/7-modules.png"><img src="docs/diagrams/7-modules.png" alt="7. Modules"></a><br><sub>7. Modules</sub></td><td width="33%" valign="top"><a href="docs/diagrams/8-data-model.png"><img src="docs/diagrams/8-data-model.png" alt="8. ERD"></a><br><sub>8. ERD</sub></td><td width="33%" valign="top"><a href="docs/diagrams/9-state-machines.png"><img src="docs/diagrams/9-state-machines.png" alt="9. State machine"></a><br><sub>9. State machine</sub></td></tr>
</table>
<!-- gallery:architecture:end -->

## Run it

```bash
docker compose --profile airflow up -d --build          # Postgres, Redis, MinIO, API :8000, 2 workers, Airflow :8080
docker compose exec airflow airflow dags test property_data   # live sources (~40 s for the monthly file)
curl -X POST localhost:8000/admin/keys -H "Authorization: Bearer admin-local-only" -H "content-type: application/json" \
     -d '{"name":"me","plan":"pro"}'
curl localhost:8000/v1/districts/LEEDS/stats -H "X-API-Key: pd_live_..."
```

Tests: `pytest tests/unit`; end-to-end with recorded sources: `docker compose --profile airflow --profile ci up -d`
with `GOVUK_API=http://fixtures/api PPD_URL=http://fixtures/ppd/v1/pp-monthly-update-new-version.csv
WEBHOOK_BASE_DELAY_S=0.2`, then `pytest -m integration tests/integration`. Load: `loadtest/api.js` (k6).

## Cloud version

Terraform for AWS (ECS, RDS, ElastiCache); validates. Cost (AWS eu-west-2, list prices, estimate):

| Item | Monthly |
|---|---|
| RDS Postgres db.t4g.medium Multi-AZ, 50 GB | ~$140 |
| ElastiCache Valkey cache.t4g.small x2 | ~$50 |
| Fargate ARM: API 2 x 0.5 vCPU, workers 2 x 0.25, Airflow 1 vCPU / 4 GB | ~$75 |
| ALB + NAT gateway | ~$55 |
| S3, CloudWatch, ECR | ~$10 |
| **Total** | **~$330** |

## Decisions

<!-- gallery:decisions:start -->
- [1. Open government data, not portal scraping](docs/adr/0001-open-government-data-sources.md)
- [2. Conditional fetch, S3 landing, MERGE with change log](docs/adr/0002-idempotent-incremental-load.md)
- [3. dbt for cleaning and marts; incremental fact table](docs/adr/0003-dbt-marts.md)
- [4. API keys, rate limits, quotas and a version-keyed cache](docs/adr/0004-api-keys-limits-cache.md)
- [5. Webhooks: outbox table, Standard Webhooks signatures, retries and dead letters](docs/adr/0005-webhooks-outbox.md)
- [6. Hosting: ECS Fargate, RDS, ElastiCache; Airflow as one task](docs/adr/0006-hosting.md)
<!-- gallery:decisions:end -->

## Limits

- Not deployed; the cost above is an estimate.
- Data licence: Contains HM Land Registry data © Crown copyright and database right 2026. Licensed under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
