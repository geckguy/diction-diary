"""GET/PUT /api/settings and the JSON 404s under /api, on a live --dev-fakes server.

The server is shared by the whole test session: never assume default settings.
"""

import httpx
import pytest


def test_put_then_get(live_server):
    url = f"{live_server}/api/settings"
    before = httpx.get(url).json()["settings"]["prep_seconds"]
    try:
        r = httpx.put(url, json={"prep_seconds": 120})
        assert r.status_code == 200
        assert r.json()["settings"]["prep_seconds"] == 120
        got = httpx.get(url).json()
        assert got["settings"]["prep_seconds"] == 120 and got == r.json()
    finally:  # the live server is shared by the whole test session
        restored = httpx.put(url, json={"prep_seconds": before})
        assert restored.status_code == 200


def test_put_bad_json(live_server):
    r = httpx.put(
        f"{live_server}/api/settings",
        content=b"{nope",
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 400 and r.json() == {"error": "bad_json"}


def test_put_invalid_field(live_server):
    before = httpx.get(f"{live_server}/api/settings").json()
    r = httpx.put(
        f"{live_server}/api/settings", json={"effort": "low", "max_record_seconds": 5}
    )
    assert r.status_code == 400
    assert r.json() == {"error": "invalid_setting", "field": "max_record_seconds"}
    assert httpx.get(f"{live_server}/api/settings").json() == before


def test_put_unknown_field(live_server):
    r = httpx.put(f"{live_server}/api/settings", json={"color": 1})
    assert r.status_code == 400
    assert r.json() == {"error": "unknown_setting", "field": "color"}


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE"])
def test_unknown_api_json_404(live_server, method):
    r = httpx.request(method, f"{live_server}/api/nope")
    assert r.status_code == 404 and r.json() == {"error": "not_found"}


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_unknown_nested_api_json_404(live_server, method):
    r = httpx.request(method, f"{live_server}/api/sessions/1/nope")
    assert r.status_code == 404 and r.json() == {"error": "not_found"}


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("path", ["/api", "/api/"])
def test_bare_api_json_404(live_server, path, method):
    r = httpx.request(method, f"{live_server}{path}")
    assert r.status_code == 404 and r.json() == {"error": "not_found"}


def test_html_has_charset(live_server):
    assert "charset=utf-8" in httpx.get(f"{live_server}/").headers["content-type"]


def test_js_has_charset(live_server):
    r = httpx.get(f"{live_server}/_app/app.js")
    assert "charset=utf-8" in r.headers["content-type"]
