"""End to end on the compose stack (profiles: airflow, ci). Runs the real DAG three times against recorded sources:
month 1, month 2 (5,000 repeats, 5,000 new, 200 corrections, 100 withdrawals), month 2 again (nothing new)."""

import io
import os
import subprocess
import time

import httpx
import psycopg
import pytest
from openpyxl import load_workbook

pytestmark = pytest.mark.integration

API = os.environ.get("API", "http://localhost:8000")
RECEIVER = os.environ.get("RECEIVER", "http://localhost:9100")
DB = os.environ.get("TEST_DATABASE_URL", "postgresql://propdata:propdata@localhost:5432/propdata")
ADMIN = {"Authorization": f"Bearer {os.environ.get('ADMIN_TOKEN', 'admin-local-only')}"}
PPD = "http://fixtures/ppd/{v}/pp-monthly-update-new-version.csv"


def run_dag(version: str) -> None:
    cmd = ["docker", "compose", "--profile", "airflow", "--profile", "ci", "exec", "-T", "-e", f"PPD_URL={PPD.format(v=version)}",
           "airflow", "airflow", "dags", "test", "property_data"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=900)  # noqa: S603
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]


def q(sql, *args):
    with psycopg.connect(DB) as c:
        return c.execute(sql, args).fetchall()


def key(name, plan):
    r = httpx.post(f"{API}/admin/keys", json={"name": name, "plan": plan}, headers=ADMIN)
    assert r.status_code == 201, r.text
    return r.json()["key"]


@pytest.fixture(scope="module")
def setup():
    pro, free = key("ci-pro", "pro"), key("ci-free", "free")
    h = {"X-API-Key": pro}
    hooks = {}
    for name, mode, events, district in [("a", "ok", ["sale.created", "batch.completed"], "LEEDS"),
                                         ("b", "flaky", ["batch.completed"], None), ("c", "down", ["batch.completed"], None)]:
        r = httpx.post(f"{API}/v1/webhooks", headers=h, json={"url": f"http://receiver:9100/{mode}/{name}", "events": events,
                                                               "district": district})
        assert r.status_code == 201, r.text
        httpx.put(f"{RECEIVER}/secrets/{name}", content=r.json()["secret"])
        hooks[name] = r.json()["id"]
    run_dag("v1")
    return {"pro": h, "free": {"X-API-Key": free}, "hooks": hooks}


def test_month1_loaded_all_rows_and_dbt_built(setup):
    run = q("select rows_in, inserted, updated, deleted, status, landing_key from ops.ingest_runs where source = 'ppd' order by id")[-1]
    assert run[0] == 10_000 and run[1] == 10_000 and run[4] == "loaded" and run[5].startswith("landing/ppd/")
    assert q("select count(*) from marts.fct_sales")[0][0] == 10_000
    assert q("select count(*) from marts.hpi_regions where area_code = 'K02000001'")[0][0] > 200


def test_sales_paging_filters_and_validation(setup):
    h = setup["pro"]
    p1 = httpx.get(f"{API}/v1/sales", params={"limit": 100}, headers=h).json()
    p2 = httpx.get(f"{API}/v1/sales", params={"limit": 100, "cursor": p1["next_cursor"]}, headers=h).json()
    ids1, ids2 = {s["transaction_id"] for s in p1["data"]}, {s["transaction_id"] for s in p2["data"]}
    assert len(ids1) == 100 and len(ids2) == 100 and not ids1 & ids2
    assert p1["data"][-1]["transfer_date"] >= p2["data"][0]["transfer_date"]
    leeds = httpx.get(f"{API}/v1/sales", params={"district": "leeds", "property_type": "flat"}, headers=h).json()["data"]
    assert all(s["district"] == "LEEDS" and s["property_type"] == "flat" for s in leeds)
    assert httpx.get(f"{API}/v1/sales", params={"limit": 500}, headers=h).status_code == 422
    one = httpx.get(f"{API}/v1/sales/{p1['data'][0]['transaction_id']}", headers=h)
    assert one.status_code == 200 and "Land Registry" in httpx.get(f"{API}/v1/sales", headers=h).json()["attribution"]


def test_cache_etag_and_auth(setup):
    h = setup["pro"]
    url = f"{API}/v1/districts/LEEDS/stats"
    a, b = httpx.get(url, headers=h, params={"months": 120}), httpx.get(url, headers=h, params={"months": 120})
    assert a.status_code == 200 and b.headers["x-cache"] == "HIT" and a.headers["etag"] == b.headers["etag"]
    assert httpx.get(url, headers={**h, "If-None-Match": a.headers["etag"]}, params={"months": 120}).status_code == 304
    assert httpx.get(url).status_code == 401
    assert httpx.get(url, headers={"X-API-Key": "pd_live_not-a-real-key-000000"}).status_code == 401
    assert httpx.get(f"{API}/v1/hpi/E08000035", headers=h).json()["region_name"] == "Leeds"


def test_free_plan_gets_429_after_60_a_minute(setup):
    # The limit counts per UTC minute: start well inside a minute so all 65 requests land in the same one.
    if time.time() % 60 > 50:
        time.sleep(61 - time.time() % 60)
    codes = [httpx.get(f"{API}/v1/usage", headers=setup["free"]).status_code for _ in range(65)]
    assert codes[:55].count(200) == 55 and 429 in codes
    r = httpx.get(f"{API}/v1/usage", headers=setup["free"])
    assert r.status_code == 429 and int(r.headers["retry-after"]) <= 60 and r.headers["content-type"] == "application/problem+json"


def test_month2_applies_changes_and_invalidates_cache(setup):
    h = setup["pro"]
    before = httpx.get(f"{API}/v1/usage", headers=h).json()["data_version"]
    stats_url = f"{API}/v1/districts/LEEDS/stats"
    httpx.get(stats_url, headers=h)
    run_dag("v2")
    run = q("select rows_in, inserted, updated, deleted, unchanged from ops.ingest_runs where source = 'ppd' order by id")[-1]
    assert run == (10_300, 5_000, 200, 100, 5_000)
    assert q("select count(*) from marts.fct_sales where not is_deleted")[0][0] == 15_000 - 100
    assert httpx.get(f"{API}/v1/usage", headers=h).json()["data_version"] == before + 1
    assert httpx.get(stats_url, headers=h).headers["x-cache"] == "MISS"


def test_month2_again_is_skipped_and_queues_nothing(setup):
    n = q("select count(*) from api.webhook_deliveries")[0][0]
    run_dag("v2")
    assert q("select status from ops.ingest_runs where source = 'ppd' order by id desc limit 1")[0][0] == "skipped_unchanged"
    assert q("select count(*) from api.webhook_deliveries")[0][0] == n


def test_feeds_are_downloadable(setup):
    feeds = httpx.get(f"{API}/v1/feeds", headers=setup["pro"]).json()
    names = {f["name"] for f in feeds}
    assert {"changes.csv", "changes.xlsx", "district_monthly.csv"} <= names
    xlsx = next(f for f in feeds if f["name"] == "changes.xlsx")
    wb = load_workbook(io.BytesIO(httpx.get(xlsx["url"]).content), read_only=True)
    assert next(wb["changes"].iter_rows(values_only=True))[0] == "transaction_id"


def test_webhooks_signed_retried_and_dead_lettered(setup):
    hooks, h = setup["hooks"], setup["pro"]
    leeds_new = q("""select count(*) from api.change_log where op = 'created' and district = 'LEEDS'""")[0][0]
    deadline = time.time() + 120
    while time.time() < deadline:
        st = dict(q("select status, count(*) from api.webhook_deliveries where status <> 'pending' group by status"))
        pending = q("select count(*) from api.webhook_deliveries where status = 'pending'")[0][0]
        if pending == 0:
            break
        time.sleep(2)
    got = httpx.get(f"{RECEIVER}/received").json()
    a = [x for x in got if x["name"] == "a"]
    assert len([x for x in a if x["event"]["type"] == "sale.created"]) == leeds_new > 0
    assert all(x["event"]["data"]["district"] == "LEEDS" for x in a if x["event"]["type"] == "sale.created")
    b = [x for x in got if x["name"] == "b"]
    assert len(b) == 2 and all(x["attempts"] == 3 for x in b)                     # failed twice, then delivered
    dead = httpx.get(f"{API}/v1/webhooks/{hooks['c']}/deliveries", params={"status": "dead"}, headers=h).json()
    assert len(dead) == 2 and all(d["attempts"] == 6 and d["last_status"] == 503 for d in dead)
    r = httpx.post(f"{API}/v1/webhooks/{hooks['c']}/deliveries/{dead[0]['id']}/retry", headers=h)
    assert r.status_code == 202
    assert st.get("delivered", 0) > 0
