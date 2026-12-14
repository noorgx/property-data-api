# 2. Conditional fetch, S3 landing, MERGE with change log

Date: 2026-12-15. Status: accepted.

## Decision
- Fetch with `If-None-Match` / `If-Modified-Since`; also compare sha256 with the last loaded file. Unchanged: the run
  is recorded as `skipped_unchanged` and the DAG short-circuits (no dbt, no publish, no webhooks).
- Every loaded file is kept in S3 as published (`landing/<source>/<day>/<sha>.csv`): reloads and audits use the
  exact bytes.
- One Postgres 17 `MERGE ... RETURNING merge_action()` per file applies A/C/D records; rows whose content is the same
  are skipped (`IS DISTINCT FROM`), deletions are soft. Each real change lands in `api.change_log`.

## Consequences
- Loading the same file twice changes nothing and sends nothing (tested: run 3 queues 0 webhooks).
- The change log is the single source for webhooks and the daily change feed.
