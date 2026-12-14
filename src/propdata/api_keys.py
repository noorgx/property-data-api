"""API keys: "pd_live_" + 32 random chars. Stored as sha256 with a 16-char prefix for lookup; the key is shown once."""

import hashlib
import secrets


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create(conn, name: str, plan: str) -> str:
    key = "pd_live_" + secrets.token_urlsafe(24)
    conn.execute("insert into api.api_keys (prefix, key_hash, name, plan) values (%s, %s, %s, %s)", (key[:16], hash_key(key), name, plan))
    return key
