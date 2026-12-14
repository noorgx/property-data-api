"""Property data API: keyed access, rate limits and quotas, cached reads keyed by data version, webhooks, feeds."""

import base64
import datetime as dt
import hashlib
import hmac
import json
import pathlib
import secrets
import time
from contextlib import asynccontextmanager
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from .. import ATTRIBUTION, api_keys, landing
from ..settings import settings
from ..webhooks.signing import new_secret
from . import schemas as s
from .limits import PLANS, Limiter

KEY_CACHE_S, VERSION_CACHE_S, RESPONSE_CACHE_S = 60, 15, 3600


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = AsyncConnectionPool(settings.database_url, min_size=2, max_size=20, open=False,
                                         kwargs={"row_factory": dict_row, "autocommit": True})
    await app.state.pool.open(wait=True)
    app.state.redis = aioredis.from_url(settings.redis_url, decode_responses=True)
    app.state.limiter = Limiter(app.state.redis)
    app.state.keys = {}  # prefix -> (expires, row): saves a database read per request
    yield
    await app.state.pool.close()
    await app.state.redis.aclose()


app = FastAPI(title="UK Property Data API", version="1.0.0", lifespan=lifespan,
              description="HM Land Registry Price Paid and UK House Price Index data, cleaned with dbt. " + ATTRIBUTION)


def problem(status: int, title: str, detail: str | None = None, headers: dict | None = None) -> HTTPException:
    return HTTPException(status, detail={"title": title, "detail": detail}, headers=headers)


@app.exception_handler(HTTPException)
async def problem_handler(request: Request, exc: HTTPException):
    d = exc.detail if isinstance(exc.detail, dict) else {"title": str(exc.detail)}
    return JSONResponse(s.Problem(title=d.get("title", ""), status=exc.status_code, detail=d.get("detail")).model_dump(),
                        status_code=exc.status_code, headers=exc.headers, media_type="application/problem+json")


async def db(request: Request):
    async with request.app.state.pool.connection() as conn:
        yield conn


Conn = Annotated[object, Depends(db)]


async def caller(request: Request, response: Response, x_api_key: Annotated[str | None, Header()] = None) -> dict:
    if not x_api_key or not x_api_key.startswith("pd_live_"):
        raise problem(401, "missing or malformed API key", "send X-API-Key: pd_live_...")
    prefix, now = x_api_key[:16], time.time()
    hit = request.app.state.keys.get(prefix)
    if hit and hit[0] > now:
        row = hit[1]
    else:
        async with request.app.state.pool.connection() as conn:
            row = await (await conn.execute("select id, prefix, key_hash, name, plan from api.api_keys where prefix = %s and revoked_at is null",
                                            (prefix,))).fetchone()
        request.app.state.keys[prefix] = (now + KEY_CACHE_S, row)
    if not row or not hmac.compare_digest(row["key_hash"], api_keys.hash_key(x_api_key)):
        raise problem(401, "invalid API key")
    verdict = await request.app.state.limiter.hit(row["id"], row["plan"])
    if not verdict.allowed:
        raise problem(429, verdict.reason, f"plan {row['plan']}", verdict.headers())
    response.headers.update(verdict.headers())
    request.state.verdict = verdict
    return row


Caller = Annotated[dict, Depends(caller)]


async def data_version(request: Request) -> int:
    r = request.app.state.redis
    v = await r.get("data_version")
    if v is None:
        async with request.app.state.pool.connection() as conn:
            v = (await (await conn.execute("select version from ops.data_version")).fetchone())["version"]
        await r.set("data_version", v, ex=VERSION_CACHE_S)
    return int(v)


async def cached(request: Request, response: Response, build) -> Response:
    """Shared cache across keys, keyed by data version + path + sorted query: a new data version invalidates everything.
    Adds a strong ETag; If-None-Match returns 304."""
    version = await data_version(request)
    q = "&".join(f"{k}={v}" for k, v in sorted(request.query_params.multi_items()))
    key = f"cache:v{version}:{request.url.path}?{q}"
    r = request.app.state.redis
    body = await r.get(key)
    response.headers["X-Cache"] = "HIT" if body else "MISS"
    if body is None:
        body = json.dumps(await build(), default=str, separators=(",", ":"))
        await r.set(key, body, ex=RESPONSE_CACHE_S)
    etag = '"' + hashlib.sha256(body.encode()).hexdigest()[:32] + '"'
    headers = {**response.headers, "ETag": etag, "X-Data-Version": str(version), "Cache-Control": "private, max-age=300"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def _cursor(d: dt.date, tid: str) -> str:
    return base64.urlsafe_b64encode(f"{d.isoformat()}|{tid}".encode()).decode()


def _uncursor(c: str) -> tuple[dt.date, str]:
    try:
        d, tid = base64.urlsafe_b64decode(c.encode()).decode().split("|", 1)
        return dt.date.fromisoformat(d), tid
    except Exception as e:
        raise problem(422, "invalid cursor") from e


SALE_COLS = ("transaction_id, price, transfer_date, postcode, outward_code, property_type, new_build, tenure, address, town, "
             "district, county, standard_price_paid")


@app.get("/v1/sales", response_model=s.SalesPage, tags=["sales"], summary="Search sales, newest first (keyset pagination)")
async def list_sales(request: Request, response: Response, who: Caller, conn: Conn,
                     district: str | None = None, postcode: Annotated[str | None, Query(description="full or prefix, e.g. SW1A or SW1A 1AA")] = None,
                     property_type: s.PropertyType | None = None, min_price: int | None = None, max_price: int | None = None,
                     date_from: Annotated[dt.date | None, Query(alias="from")] = None, date_to: Annotated[dt.date | None, Query(alias="to")] = None,
                     limit: Annotated[int, Query(ge=1, le=100)] = 50, cursor: str | None = None):
    async def build():
        where, args = ["not is_deleted"], {}
        for col, val, op in [("district", district and district.upper(), "="), ("property_type", property_type, "="),
                             ("price", min_price, ">="), ("price", max_price, "<="), ("transfer_date", date_from, ">="),
                             ("transfer_date", date_to, "<=")]:
            if val is not None:
                name = f"p{len(args)}"
                where.append(f"{col} {op} %({name})s")
                args[name] = val
        if postcode:
            where.append("postcode like %(pc)s")
            args["pc"] = postcode.upper().strip() + "%"
        if cursor:
            args["cd"], args["ct"] = _uncursor(cursor)
            where.append("(transfer_date, transaction_id) < (%(cd)s, %(ct)s)")
        rows = await (await conn.execute(f"select {SALE_COLS} from marts.fct_sales where {' and '.join(where)} "
                                         f"order by transfer_date desc, transaction_id desc limit {limit + 1}", args)).fetchall()
        nxt = _cursor(rows[limit - 1]["transfer_date"], rows[limit - 1]["transaction_id"]) if len(rows) > limit else None
        return {"data": rows[:limit], "next_cursor": nxt, "attribution": ATTRIBUTION}
    return await cached(request, response, build)


@app.get("/v1/sales/{transaction_id}", response_model=s.Sale, tags=["sales"])
async def get_sale(request: Request, response: Response, transaction_id: str, who: Caller, conn: Conn):
    async def build():
        row = await (await conn.execute(f"select {SALE_COLS} from marts.fct_sales where transaction_id = %s and not is_deleted",
                                        (transaction_id.strip("{}").upper(),))).fetchone()
        if not row:
            raise problem(404, "sale not found")
        return row
    return await cached(request, response, build)


@app.get("/v1/districts/{district}/stats", response_model=s.DistrictStats, tags=["areas"], summary="Monthly sales and prices")
async def district_stats(request: Request, response: Response, district: str, who: Caller, conn: Conn,
                         months: Annotated[int, Query(ge=1, le=120)] = 24):
    async def build():
        rows = await (await conn.execute("""
          select month, sales, median_price, mean_price, detached, semi_detached, terraced, flat from marts.district_monthly
          where district = %s and month > date_trunc('month', current_date) - make_interval(months => %s) order by month""",
          (district.upper(), months))).fetchall()
        if not rows:
            raise problem(404, "district not found", "use the local authority district name, e.g. LEEDS")
        return {"district": district.upper(), "months": rows, "attribution": ATTRIBUTION}
    return await cached(request, response, build)


@app.get("/v1/hpi/{area_code}", response_model=s.HpiSeries, tags=["areas"], summary="UK House Price Index for an area code")
async def hpi(request: Request, response: Response, area_code: str, who: Caller, conn: Conn,
              months: Annotated[int, Query(ge=1, le=600)] = 60):
    async def build():
        rows = await (await conn.execute("""
          select region_name, month, average_price, hpi_index, change_12m_pct, sales_volume from marts.hpi_regions
          where area_code = %s order by month desc limit %s""", (area_code.upper(), months))).fetchall()
        if not rows:
            raise problem(404, "area not found", "ONS area code, e.g. E08000035 (Leeds) or K02000001 (UK)")
        return {"area_code": area_code.upper(), "region_name": rows[0]["region_name"],
                "points": [{k: v for k, v in r.items() if k != "region_name"} for r in reversed(rows)], "attribution": ATTRIBUTION}
    return await cached(request, response, build)


@app.get("/v1/feeds", response_model=list[s.Feed], tags=["feeds"], summary="Daily CSV and Excel files (presigned links)")
async def feeds(who: Caller, days: Annotated[int, Query(ge=1, le=30)] = 7):
    return [{"day": o["Key"].split("/")[1], "name": o["Key"].rsplit("/", 1)[1], "bytes": o["Size"], "url": landing.presign(o["Key"])}
            for o in landing.list_feeds(days)]


@app.get("/v1/usage", response_model=s.Usage, tags=["account"])
async def usage(request: Request, who: Caller):
    v = request.state.verdict
    return {"key_prefix": who["prefix"], "name": who["name"], "plan": who["plan"], "per_minute_limit": PLANS[who["plan"]]["per_minute"],
            "today_used": v.day_used, "today_limit": v.day_limit, "data_version": await data_version(request)}


WEBHOOK_COLS = "id::text, url, events, district, active, created_at"


@app.post("/v1/webhooks", response_model=s.WebhookCreated, status_code=201, tags=["webhooks"])
async def create_webhook(body: s.WebhookIn, who: Caller, conn: Conn):
    n = (await (await conn.execute("select count(*) as n from api.webhooks where key_id = %s and active", (who["id"],))).fetchone())["n"]
    if n >= {"free": 5, "pro": 50}.get(who["plan"], 500):
        raise problem(409, "webhook limit reached for this plan")
    secret = new_secret()
    row = await (await conn.execute(f"insert into api.webhooks (key_id, url, secret, events, district) values (%s, %s, %s, %s, %s) "
                                    f"returning {WEBHOOK_COLS}", (who["id"], str(body.url), secret, body.events,
                                                                  body.district and body.district.upper()))).fetchone()
    return {**row, "secret": secret}


@app.get("/v1/webhooks", response_model=list[s.Webhook], tags=["webhooks"])
async def list_webhooks(who: Caller, conn: Conn):
    return await (await conn.execute(f"select {WEBHOOK_COLS} from api.webhooks where key_id = %s order by created_at", (who["id"],))).fetchall()


@app.delete("/v1/webhooks/{webhook_id}", status_code=204, tags=["webhooks"])
async def delete_webhook(webhook_id: str, who: Caller, conn: Conn):
    r = await conn.execute("update api.webhooks set active = false where id::text = %s and key_id = %s", (webhook_id, who["id"]))
    if r.rowcount == 0:
        raise problem(404, "webhook not found")
    return Response(status_code=204)


@app.get("/v1/webhooks/{webhook_id}/deliveries", response_model=list[s.Delivery], tags=["webhooks"])
async def deliveries(webhook_id: str, who: Caller, conn: Conn, status: str | None = None,
                     limit: Annotated[int, Query(ge=1, le=200)] = 50):
    return await (await conn.execute("""
      select d.id, d.event_id::text, d.event_type, d.status, d.attempts, d.last_status, d.last_error, d.created_at, d.delivered_at
      from api.webhook_deliveries d join api.webhooks w on w.id = d.webhook_id
      where w.id::text = %s and w.key_id = %s and (%s::text is null or d.status = %s)
      order by d.id desc limit %s""", (webhook_id, who["id"], status, status, limit))).fetchall()


@app.post("/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/retry", status_code=202, tags=["webhooks"],
          summary="Send a dead delivery again (same event id, so receivers can deduplicate)")
async def retry_delivery(webhook_id: str, delivery_id: int, who: Caller, conn: Conn):
    r = await conn.execute("""
      update api.webhook_deliveries d set status = 'pending', attempts = 0, next_attempt_at = now()
      from api.webhooks w where w.id = d.webhook_id and w.id::text = %s and w.key_id = %s and d.id = %s and d.status = 'dead'""",
      (webhook_id, who["id"], delivery_id))
    if r.rowcount == 0:
        raise problem(404, "no dead delivery with that id")
    return {"status": "pending"}


@app.post("/admin/keys", response_model=s.KeyCreated, status_code=201, tags=["admin"], include_in_schema=False)
async def admin_create_key(body: s.KeyIn, conn: Conn, authorization: Annotated[str | None, Header()] = None):
    if not authorization or not hmac.compare_digest(authorization, f"Bearer {settings.admin_token}"):
        raise problem(401, "admin token required")
    async with conn.transaction():
        key = "pd_live_" + secrets.token_urlsafe(24)
        await conn.execute("insert into api.api_keys (prefix, key_hash, name, plan) values (%s, %s, %s, %s)",
                           (key[:16], api_keys.hash_key(key), body.name, body.plan))
    return {"key": key, "prefix": key[:16], "plan": body.plan}


@app.get("/healthz", include_in_schema=False)
async def healthz(request: Request, conn: Conn):
    await conn.execute("select 1")
    await request.app.state.redis.ping()
    return {"ok": True}


PORTAL = pathlib.Path(__file__).resolve().parent / "portal"
if PORTAL.exists():
    app.mount("/portal/static", StaticFiles(directory=PORTAL), name="portal")

    @app.get("/portal", include_in_schema=False)
    async def portal():
        return FileResponse(PORTAL / "index.html")
