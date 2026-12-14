# 4. API keys, rate limits, quotas and a version-keyed cache

Date: 2026-12-15. Status: accepted.

## Decision
- Keys `pd_live_...`: sha256 stored, 16-char prefix for lookup, constant-time compare, shown once. Key rows are
  cached in-process for 60 s to save a database read per request.
- Plans: free 60/min and 1,000/day, pro 600/min and 100,000/day, enterprise 60,000/min. One Redis Lua call counts
  the minute and the day atomically. 429 responses carry `Retry-After`; every response carries `X-RateLimit-*` and
  `X-Quota-*`. Errors use RFC 9457 problem details.
- Reads are cached in Redis for 1 h under `cache:v<data version>:<path>?<sorted query>`. The pipeline bumps the data
  version and pushes it to Redis on publish, so every cached answer is invalidated at once; strong ETags allow 304s.
- Keyset pagination (`transfer_date, transaction_id`), no OFFSET.

## Consequences
- Cache hits never serve old data after a publish; between publishes the data cannot change.
