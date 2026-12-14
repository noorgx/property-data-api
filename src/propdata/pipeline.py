"""Pipeline steps. Airflow calls these (dags/property_data.py); so does the CLI, so CI can run the same code without Airflow."""

import csv
import datetime as dt
import io
import json
import uuid

import psycopg
from openpyxl import Workbook

from . import ATTRIBUTION, landing, load, sources
from .db import connect

LOADERS = {"ppd": load.load_price_paid, "hpi": load.load_hpi}


def _last_success(conn: psycopg.Connection, source: str, url: str):
    return conn.execute("""select etag, last_modified, sha256 from ops.ingest_runs
                           where source = %s and url = %s and status in ('loaded', 'skipped_unchanged') and sha256 is not null
                           order by id desc limit 1""", (source, url)).fetchone()


def ingest(source: str, url: str, http=None, s3=None) -> dict:
    """Fetch (conditional), land in S3, load. Unchanged content (304 or same sha256) is recorded and skipped."""
    http = http or sources.client()
    with connect() as conn:
        prev = _last_success(conn, source, url)
        run_id = conn.execute("insert into ops.ingest_runs (source, url) values (%s, %s) returning id", (source, url)).fetchone()[0]
        conn.commit()
        try:
            got = sources.fetch(http, url, *(prev[:2] if prev else (None, None)))
            if got.status == "not_modified" or (prev and got.sha256 == prev[2]):
                conn.execute("""update ops.ingest_runs set status = 'skipped_unchanged', etag = %s, last_modified = %s, sha256 = %s,
                                finished_at = now() where id = %s""", (got.etag, got.last_modified, prev[2], run_id))
                conn.commit()
                return {"run_id": run_id, "source": source, "status": "skipped_unchanged"}
            key = landing.land(source, got.body, got.sha256, client=s3)
            counts = LOADERS[source](conn, got.body, run_id)
            conn.execute("""update ops.ingest_runs set status = 'loaded', etag = %(etag)s, last_modified = %(lm)s, sha256 = %(sha)s,
                            bytes = %(bytes)s, landing_key = %(key)s, rows_in = %(rows_in)s, inserted = %(inserted)s,
                            updated = %(updated)s, deleted = %(deleted)s, unchanged = %(unchanged)s, finished_at = now()
                            where id = %(id)s""",
                         {**counts, "etag": got.etag, "lm": got.last_modified, "sha": got.sha256, "bytes": len(got.body),
                          "key": key, "id": run_id})
            conn.commit()
            return {"run_id": run_id, "source": source, "status": "loaded", **counts}
        except Exception as e:
            conn.rollback()
            conn.execute("update ops.ingest_runs set status = 'failed', error = %s, finished_at = now() where id = %s", (str(e)[:2000], run_id))
            conn.commit()
            raise


FEED_COLS = ["transaction_id", "op", "price", "transfer_date", "postcode", "property_type", "new_build", "tenure",
             "paon", "saon", "street", "town", "district", "county"]


def _feed_rows(conn, run_ids: list[int]):
    return conn.execute("""
      select c.transaction_id, c.op, p.price, p.transfer_date, p.postcode, p.property_type, p.new_build, p.tenure,
             p.paon, p.saon, p.street, p.town, p.district, p.county
      from api.change_log c join raw.price_paid p using (transaction_id)
      where c.run_id = any(%s) order by c.id""", (run_ids,)).fetchall()


def publish(run_results: list[dict], day: dt.date | None = None, s3=None) -> dict:
    """After dbt: write the day's feeds, queue webhooks, bump the data version (invalidates API caches)."""
    day = day or dt.date.today()
    loaded = [r["run_id"] for r in run_results if r.get("status") == "loaded"]
    with connect() as conn:
        rows = _feed_rows(conn, loaded) if loaded else []
        keys = []
        if loaded:
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(FEED_COLS)
            w.writerows(rows)
            buf.write(f"# {ATTRIBUTION}\n")
            keys.append(landing.put(f"feeds/{day}/changes.csv", buf.getvalue().encode(), "text/csv", client=s3))
            wb = Workbook(write_only=True)
            ws = wb.create_sheet("changes")
            ws.append(FEED_COLS)
            for r in rows:
                ws.append(list(r))
            wb.create_sheet("licence").append([ATTRIBUTION])
            out = io.BytesIO()
            wb.save(out)
            keys.append(landing.put(f"feeds/{day}/changes.xlsx", out.getvalue(),
                                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", client=s3))
            dm = conn.execute("""select district, month, sales, median_price, mean_price from marts.district_monthly
                                 where month >= date_trunc('month', now()) - interval '24 months' order by district, month""").fetchall()
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(["district", "month", "sales", "median_price", "mean_price"])
            w.writerows(dm)
            keys.append(landing.put(f"feeds/{day}/district_monthly.csv", buf.getvalue().encode(), "text/csv", client=s3))
        queued = queue_webhooks(conn, loaded, keys, day) if loaded else 0
        version = conn.execute("""update ops.data_version set version = version + 1, published_at = now()
                                  returning version""").fetchone()[0]
        conn.commit()
    _announce_version(version)
    return {"changes": len(rows), "feeds": keys, "webhooks_queued": queued, "data_version": version}


def _announce_version(version: int) -> None:
    """Push the new version to Redis so API caches turn over now, not when the API's 15 s copy expires."""
    import redis

    from .settings import settings

    try:
        redis.Redis.from_url(settings.redis_url).set("data_version", version, ex=3600)
    except redis.RedisError:
        pass  # the API falls back to the database within 15 s


def queue_webhooks(conn, run_ids: list[int], feed_keys: list[str], day: dt.date) -> int:
    """Fan out into the outbox. Event ids are derived from (change id) so a re-run of publish queues nothing new."""
    n = conn.execute("""
      insert into api.webhook_deliveries (webhook_id, event_id, event_type, payload)
      select w.id, md5('change:' || c.id)::uuid, 'sale.' || c.op,
             jsonb_build_object('type', 'sale.' || c.op, 'timestamp', now(), 'data',
               jsonb_build_object('transaction_id', c.transaction_id, 'district', c.district, 'price', p.price,
                                  'transfer_date', p.transfer_date, 'postcode', p.postcode))
      from api.change_log c join raw.price_paid p using (transaction_id)
      join api.webhooks w on w.active and ('sale.' || c.op) = any(w.events) and (w.district is null or w.district = c.district)
      join api.api_keys k on k.id = w.key_id and k.revoked_at is null
      where c.run_id = any(%s)
      on conflict (webhook_id, event_id) do nothing""", (run_ids,)).rowcount
    batch_id = uuid.uuid5(uuid.NAMESPACE_URL, f"propdata-batch:{','.join(map(str, sorted(run_ids)))}")
    counts = dict(conn.execute("select op, count(*) from api.change_log where run_id = any(%s) group by op", (run_ids,)).fetchall())
    n += conn.execute("""
      insert into api.webhook_deliveries (webhook_id, event_id, event_type, payload)
      select w.id, %s, 'batch.completed', %s::jsonb
      from api.webhooks w join api.api_keys k on k.id = w.key_id and k.revoked_at is null
      where w.active and 'batch.completed' = any(w.events)
      on conflict (webhook_id, event_id) do nothing""",
      (batch_id, json.dumps({"type": "batch.completed", "timestamp": dt.datetime.now(dt.UTC).isoformat(),
                             "data": {"day": str(day), "changes": counts, "feeds": feed_keys}}))).rowcount
    return n
