"""Find and fetch the published files.

- Price Paid: one fixed URL, re-published monthly. Conditional GET (ETag / Last-Modified) so an unchanged file is not
  downloaded or loaded again.
- UK HPI: a new file name every month. Discovered through the GOV.UK search and content APIs: newest
  "UK House Price Index: data downloads <month>" page, then the "UK-HPI-full-file-YYYY-MM.csv" link on it.
"""

import hashlib
import re
from dataclasses import dataclass

import httpx

from .settings import settings

UA = {"User-Agent": "propdata-pipeline/1.0 (open data client)"}
HPI_FILE = re.compile(r"https?://[^\"'\s]+/UK-HPI-full-file-(\d{4})-(\d{2})\.csv")


@dataclass
class Fetched:
    url: str
    status: str                 # downloaded | not_modified
    body: bytes = b""
    etag: str | None = None
    last_modified: str | None = None

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.body).hexdigest()


def discover_hpi_url(client: httpx.Client, api: str | None = None) -> str:
    api = api or settings.govuk_api
    r = client.get(f"{api}/search.json", params={
        # Relevance order (ordering by date returns unrelated newer data sets); newest matching page chosen below.
        "q": '"UK House Price Index" data downloads', "filter_format": "statistical_data_set",
        "fields": "link,title,public_timestamp", "count": 20})
    r.raise_for_status()
    pages = [x for x in r.json()["results"] if x["title"].startswith("UK House Price Index: data downloads")]
    if not pages:
        raise LookupError("no UK HPI data downloads page found")
    for page in sorted(pages, key=lambda x: x["public_timestamp"], reverse=True):
        c = client.get(f"{api}/content{page['link']}")
        c.raise_for_status()
        found = sorted({m.group(0) for m in HPI_FILE.finditer(c.text)})
        if found:
            return found[-1]                       # newest YYYY-MM on the newest page
    raise LookupError("no UK-HPI-full-file link on the newest pages")


def fetch(client: httpx.Client, url: str, etag: str | None = None, last_modified: str | None = None) -> Fetched:
    headers = dict(UA)
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    r = client.get(url, headers=headers, follow_redirects=True)
    if r.status_code == 304:
        return Fetched(url, "not_modified", etag=etag, last_modified=last_modified)
    r.raise_for_status()
    return Fetched(url, "downloaded", r.content, r.headers.get("etag"), r.headers.get("last-modified"))


def client(timeout: float = 120) -> httpx.Client:
    return httpx.Client(timeout=timeout, headers=UA, follow_redirects=True)
