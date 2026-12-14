import httpx
import pytest
import respx

from propdata import sources

API = "https://www.gov.uk/api"
PAGE = "/government/statistical-data-sets/uk-house-price-index-data-downloads-september-2026"


@respx.mock
def test_discovers_newest_full_file_from_newest_page():
    respx.get(f"{API}/search.json").respond(json={"results": [
        {"title": "UK House Price Index: data downloads August 2026", "link": "/old", "public_timestamp": "2026-10-15T09:30:00Z"},
        {"title": "UK House Price Index: data downloads September 2026", "link": PAGE, "public_timestamp": "2026-11-18T09:30:00Z"},
        {"title": "Something else", "link": "/x", "public_timestamp": "2026-12-01T00:00:00Z"}]})
    respx.get(f"{API}/content{PAGE}").respond(text='{"details":{"body":"<a href=\\"https://publicdata.landregistry.gov.uk/market-trend-data/'
                                                  'house-price-index-data/UK-HPI-full-file-2026-09.csv\\">full</a>'
                                                  ' <a href=\\"https://publicdata.landregistry.gov.uk/x/Indices-2026-09.csv\\">i</a>"}}')
    with httpx.Client() as c:
        url = sources.discover_hpi_url(c, API)
    assert url.endswith("UK-HPI-full-file-2026-09.csv")


@respx.mock
def test_no_page_is_an_error_not_a_silent_skip():
    respx.get(f"{API}/search.json").respond(json={"results": []})
    with httpx.Client() as c, pytest.raises(LookupError):
        sources.discover_hpi_url(c, API)


@respx.mock
def test_conditional_get_returns_not_modified_without_body():
    route = respx.get("https://x.test/f.csv").respond(304)
    with httpx.Client() as c:
        got = sources.fetch(c, "https://x.test/f.csv", etag='"abc"')
    assert got.status == "not_modified" and got.body == b""
    assert route.calls[0].request.headers["if-none-match"] == '"abc"'


@respx.mock
def test_download_keeps_etag_and_hash():
    respx.get("https://x.test/f.csv").respond(200, content=b"a,b\n", headers={"etag": '"v2"'})
    with httpx.Client() as c:
        got = sources.fetch(c, "https://x.test/f.csv")
    assert got.status == "downloaded" and got.etag == '"v2"' and len(got.sha256) == 64
