# 5. Webhooks: outbox table, Standard Webhooks signatures, retries and dead letters

Date: 2026-12-15. Status: accepted.

## Decision
- Publish fans changes out into `api.webhook_deliveries` (unique per webhook and event; event ids derived from the
  change id, so re-publishing queues nothing). Events: `sale.created/updated/deleted` (optional district filter) and
  `batch.completed`.
- Workers claim rows with `FOR UPDATE SKIP LOCKED` (2 replicas locally, scale out freely), POST with Standard Webhooks
  headers (HMAC-SHA256 over `id.timestamp.body`), retry with exponential backoff and jitter, and mark a delivery
  `dead` after 6 attempts. Dead deliveries are listed and replayable through the API with the same event id.
- Contract: `contracts/asyncapi.yaml`.

## Consequences
- No broker to run: Postgres is already there and the volume is one batch a day. Moving to SQS later only changes the worker.
