"""Connections and the tiny SQL migrator (sql/NNN_*.sql applied once, in order)."""

import os
import pathlib

import psycopg

from .settings import settings

SQL_DIR = pathlib.Path(os.environ.get("PROPDATA_SQL_DIR", pathlib.Path(__file__).resolve().parents[2] / "sql"))


def connect(url: str | None = None, **kw) -> psycopg.Connection:
    return psycopg.connect(url or settings.database_url, **kw)


def migrate(url: str | None = None, sql_dir: pathlib.Path = SQL_DIR) -> list[str]:
    applied = []
    with connect(url, autocommit=True) as c:
        c.execute("create table if not exists public.schema_migrations (name text primary key, applied_at timestamptz default now())")
        done = {r[0] for r in c.execute("select name from public.schema_migrations")}
        for f in sorted(sql_dir.glob("[0-9][0-9][0-9]_*.sql")):
            if f.name in done:
                continue
            with c.transaction():
                c.execute(f.read_text(encoding="utf-8"))
                c.execute("insert into public.schema_migrations (name) values (%s)", (f.name,))
            applied.append(f.name)
    return applied
