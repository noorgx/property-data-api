"""Test webhook receiver: verifies Standard Webhooks signatures; /ok/* accepts, /flaky/* fails twice then accepts,
/down/* always fails. GET /received lists what was accepted (event ids, deduplicated)."""

import base64
import hashlib
import hmac
import json
import time
from collections import Counter

from fastapi import FastAPI, Request, Response

app = FastAPI()
SECRETS: dict[str, str] = {}
received: dict[str, dict] = {}
attempts: Counter = Counter()


def valid(secret: str, h, body: bytes) -> bool:
    ts = int(h["webhook-timestamp"])
    if abs(time.time() - ts) > 300:
        return False
    mac = hmac.new(base64.b64decode(secret.removeprefix("whsec_")), f"{h['webhook-id']}.{ts}.".encode() + body, hashlib.sha256)
    expected = base64.b64encode(mac.digest()).decode()
    return any(hmac.compare_digest(expected, s.split(",", 1)[1]) for s in h["webhook-signature"].split())


@app.put("/secrets/{name}")
async def set_secret(name: str, request: Request):
    SECRETS[name] = (await request.body()).decode()
    return {"ok": True}


@app.post("/{mode}/{name}")
async def hook(mode: str, name: str, request: Request):
    body = await request.body()
    if not valid(SECRETS.get(name, ""), request.headers, body):
        return Response(status_code=401)
    eid = request.headers["webhook-id"]
    key = f"{name}:{eid}"          # the same event id goes to every subscriber
    attempts[key] += 1
    if mode == "down" or (mode == "flaky" and attempts[key] <= 2):
        return Response(status_code=503)
    received.setdefault(key, {"name": name, "event": json.loads(body), "attempts": attempts[key]})
    return {"ok": True}


@app.get("/received")
async def get_received():
    return list(received.values())
