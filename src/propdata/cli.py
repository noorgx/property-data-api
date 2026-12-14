"""python -m propdata.cli migrate | run [--ppd-url U] [--hpi-url U] | create-key NAME PLAN"""

import argparse
import json

from . import api_keys, db, landing, pipeline, sources
from .settings import settings


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="propdata")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    r = sub.add_parser("run")
    r.add_argument("--ppd-url", default=settings.ppd_url)
    r.add_argument("--hpi-url", default=None, help="skip discovery and use this file")
    k = sub.add_parser("create-key")
    k.add_argument("name")
    k.add_argument("plan", choices=["free", "pro", "enterprise"])
    a = p.parse_args(argv)
    if a.cmd == "migrate":
        print(json.dumps({"applied": db.migrate()}))
    elif a.cmd == "run":
        import subprocess  # noqa: S404 - dbt is a local CLI

        landing.ensure_bucket()
        with sources.client() as http:
            hpi_url = a.hpi_url or sources.discover_hpi_url(http)
            results = [pipeline.ingest("ppd", a.ppd_url, http), pipeline.ingest("hpi", hpi_url, http)]
        subprocess.run(["dbt", "build", "--project-dir", "transform", "--profiles-dir", "transform"], check=True)  # noqa: S603,S607
        print(json.dumps({"ingest": results, "publish": pipeline.publish(results)}, default=str))
    elif a.cmd == "create-key":
        with db.connect() as c:
            key = api_keys.create(c, a.name, a.plan)
            c.commit()
        print(key)


if __name__ == "__main__":
    main()
