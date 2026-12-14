"""Write contracts/openapi.json from the FastAPI app; --check fails if the committed file is out of date (CI)."""

import json
import pathlib
import sys

from propdata.api.main import app

OUT = pathlib.Path(__file__).resolve().parent.parent / "contracts" / "openapi.json"
spec = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
if "--check" in sys.argv:
    if not OUT.exists() or OUT.read_text(encoding="utf-8") != spec:
        sys.exit("contracts/openapi.json is out of date: run python scripts/export_openapi.py")
    print("openapi.json is current")
else:
    OUT.write_text(spec, encoding="utf-8")
    print(f"wrote {OUT}")
