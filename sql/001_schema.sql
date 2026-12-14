-- Raw (as published), ops (pipeline bookkeeping), api (product). dbt builds the "marts" schema.
create schema if not exists raw;
create schema if not exists ops;
create schema if not exists api;

-- HM Land Registry Price Paid Data, one row per transaction; deletions are soft so change history stays auditable.
create table raw.price_paid (
  transaction_id text primary key,
  price integer not null,
  transfer_date date not null,
  postcode text,
  property_type char(1) not null,          -- D S T F O
  new_build boolean not null,
  tenure char(1) not null,                 -- F L U
  paon text, saon text, street text, locality text, town text, district text, county text,
  ppd_category char(1) not null,           -- A standard, B additional (repossessions, buy-to-let...)
  is_deleted boolean not null default false,
  loaded_run bigint not null,
  updated_at timestamptz not null default now()
);
create index price_paid_updated on raw.price_paid (updated_at);

-- UK House Price Index (all regions, monthly).
create table raw.hpi (
  month date not null,
  region_name text not null,
  area_code text not null,
  average_price numeric(12,2),
  hpi_index numeric(8,2),
  change_12m_pct numeric(6,2),
  sales_volume integer,
  detached_price numeric(12,2), semi_detached_price numeric(12,2), terraced_price numeric(12,2), flat_price numeric(12,2),
  loaded_run bigint not null,
  primary key (area_code, month)
);

create table ops.ingest_runs (
  id bigserial primary key,
  source text not null,                    -- ppd | hpi
  url text not null,
  etag text, last_modified text, sha256 text, bytes bigint,
  landing_key text,                        -- s3 object of the exact file loaded
  rows_in integer, inserted integer, updated integer, deleted integer, unchanged integer,
  status text not null default 'running',  -- running | loaded | skipped_unchanged | failed
  error text,
  started_at timestamptz not null default now(),
  finished_at timestamptz
);

-- Bumped once per successful publish; API caches are keyed by it, so a new version invalidates every cached answer.
create table ops.data_version (id boolean primary key default true check (id), version bigint not null, published_at timestamptz not null);
insert into ops.data_version values (true, 0, now());

-- Every real change applied by a load: the source of webhooks and the daily change feed.
create table api.change_log (
  id bigserial primary key,
  run_id bigint not null references ops.ingest_runs,
  transaction_id text not null,
  op text not null check (op in ('created', 'updated', 'deleted')),
  district text,
  changed_at timestamptz not null default now()
);
create index change_log_run on api.change_log (run_id);

create table api.api_keys (
  id bigserial primary key,
  prefix text not null unique,             -- first 16 chars, shown in the portal; the rest only as sha256
  key_hash text not null,
  name text not null,
  plan text not null check (plan in ('free', 'pro', 'enterprise')),
  created_at timestamptz not null default now(),
  revoked_at timestamptz
);

create table api.webhooks (
  id uuid primary key default gen_random_uuid(),
  key_id bigint not null references api.api_keys,
  url text not null,
  secret text not null,                    -- whsec_..., Standard Webhooks signing secret
  events text[] not null,                  -- sale.created sale.updated sale.deleted batch.completed
  district text,                           -- optional filter for sale.* events
  active boolean not null default true,
  created_at timestamptz not null default now()
);

-- Outbox: one row per (webhook, event). The worker claims rows with SKIP LOCKED, retries with backoff, parks failures as dead.
create table api.webhook_deliveries (
  id bigserial primary key,
  webhook_id uuid not null references api.webhooks on delete cascade,
  event_id uuid not null,
  event_type text not null,
  payload jsonb not null,
  status text not null default 'pending' check (status in ('pending', 'delivered', 'dead')),
  attempts integer not null default 0,
  next_attempt_at timestamptz not null default now(),
  last_status integer, last_error text,
  created_at timestamptz not null default now(),
  delivered_at timestamptz,
  unique (webhook_id, event_id)
);
create index webhook_deliveries_due on api.webhook_deliveries (next_attempt_at) where status = 'pending';
