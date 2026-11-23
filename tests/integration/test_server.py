import httpx

BINARY = bytes(range(256))  # the fixture writes this as _app/blob.png


def test_health_endpoint(live_server):
    r = httpx.get(f"{live_server}/api/health")
    assert r.status_code == 200
    assert {c["name"] for c in r.json()["checks"]} >= {"ffmpeg", "data_dir"}


def test_dev_fakes_report_model_ready(live_server):
    checks = httpx.get(f"{live_server}/api/health").json()["checks"]
    model = next(c for c in checks if c["name"] == "transcriber_model")
    assert model["ok"] and model["detail"] == "ready"


def test_multipart_upload_reaches_handler(live_server):
    r = httpx.post(
        f"{live_server}/api/_debug/upload-size",
        files={"audio": ("a.webm", b"x" * 300_000, "audio/webm")},
        data={"topic_id": "t0001"},
    )
    assert r.json() == {"bytes": 300_000, "topic_id": "t0001"}


def test_background_thread_runs(live_server):
    assert httpx.get(f"{live_server}/api/_debug/worker-alive").json() == {"alive": True}


def test_spa_index_and_deep_link_fallback(live_server):
    # the fixture's web_dir is a tmp stub; the test never reads or writes the repo's web/build
    assert "DD-INDEX" in httpx.get(f"{live_server}/").text
    assert "DD-INDEX" in httpx.get(f"{live_server}/stats").text
    assert httpx.get(f"{live_server}/api/nope").status_code == 404


def test_static_asset_served_with_type(live_server):
    r = httpx.get(f"{live_server}/_app/app.js")
    assert r.status_code == 200 and "DD-ASSET" in r.text
    assert "javascript" in r.headers["content-type"]
    assert "text/html" in httpx.get(f"{live_server}/").headers["content-type"]


def test_unknown_api_is_json_404(live_server):
    r = httpx.get(f"{live_server}/api/nope/deeper")
    assert r.status_code == 404 and r.json() == {"error": "not_found"}


def test_binary_asset_round_trips(live_server):
    r = httpx.get(f"{live_server}/_app/blob.png")
    assert r.status_code == 200 and r.content == BINARY
    assert r.headers["content-type"] == "image/png"


def test_no_model_load_route_under_dev_fakes(live_server):
    # the fake transcriber is always ready: nothing to reload
    r = httpx.post(f"{live_server}/api/model/load")
    assert r.status_code == 404 and r.json() == {"error": "not_found"}
