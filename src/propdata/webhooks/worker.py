"""Delivers the outbox. Several workers can run: rows are claimed with FOR UPDATE SKIP LOCKED.

2xx: delivered. Anything else (or a timeout): retry after base * 2^attempts (+ jitter); after max attempts: dead (DLQ),
visible in the portal and replayable through the API.
"""

import json
import logging
import random
import time

import httpx

from ..db import connect
from ..settings import settings
from .signing import headers

log = logging.getLogger("propdata.webhooks")

CLAIM = """
select d.id, d.event_id, d.payload, d.attempts, w.url, w.secret
from api.webhook_deliveries d join api.webhooks w on w.id = d.webhook_id
where d.status = 'pending' and d.next_attempt_at <= now()
order by d.next_attempt_at
limit %s
for update of d skip locked
"""


def backoff(attempts: int, base: float | None = None) -> float:
    base = settings.webhook_base_delay if base is None else base
    return base * 2 ** attempts * random.uniform(0.8, 1.2)


def deliver_batch(http: httpx.Client, batch: int = 50) -> dict:
    out = {"delivered": 0, "retry": 0, "dead": 0}
    with connect() as conn:
        rows = conn.execute(CLAIM, (batch,)).fetchall()
        for did, event_id, payload, attempts, url, secret in rows:
            body = json.dumps(payload, separators=(",", ":")).encode()
            status, err = None, None
            try:
                r = http.post(url, content=body, headers=headers(secret, str(event_id), body))
                status = r.status_code
                ok = 200 <= status < 300
            except httpx.HTTPError as e:
                ok, err = False, f"{type(e).__name__}: {e}"[:500]
            if ok:
                conn.execute("update api.webhook_deliveries set status = 'delivered', attempts = attempts + 1, last_status = %s, "
                             "last_error = null, delivered_at = now() where id = %s", (status, did))
                out["delivered"] += 1
            elif attempts + 1 >= settings.webhook_max_attempts:
                conn.execute("update api.webhook_deliveries set status = 'dead', attempts = attempts + 1, last_status = %s, "
                             "last_error = %s where id = %s", (status, err, did))
                out["dead"] += 1
            else:
                conn.execute("update api.webhook_deliveries set attempts = attempts + 1, last_status = %s, last_error = %s, "
                             "next_attempt_at = now() + make_interval(secs => %s) where id = %s",
                             (status, err, backoff(attempts), did))
                out["retry"] += 1
        conn.commit()
    return out


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    with httpx.Client(timeout=5) as http:
        while True:
            r = deliver_batch(http)
            if any(r.values()):
                log.info("webhooks %s", r)
            else:
                time.sleep(1)


if __name__ == "__main__":
    main()
