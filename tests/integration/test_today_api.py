import httpx

KEYS = {"date", "topic", "last_focus", "streak", "entry", "sessions_today"}


def test_today_and_skip(live_server):
    r = httpx.get(f"{live_server}/api/today")
    assert r.status_code == 200
    today = r.json()
    assert set(today) == KEYS
    assert httpx.get(f"{live_server}/api/today").json()["topic"] == today["topic"]

    s = httpx.post(f"{live_server}/api/today/skip")
    assert s.status_code == 200
    skipped = s.json()
    assert set(skipped) == KEYS
    assert skipped["topic"]["id"] != today["topic"]["id"]
    assert httpx.get(f"{live_server}/api/today").json()["topic"] == skipped["topic"]


def test_bad_host_is_rejected(live_server):
    port = live_server.rsplit(":", 1)[1]
    for host in ("evil.com", f"evil.com:{port}", "127.0.0.1:1"):
        r = httpx.get(f"{live_server}/api/today", headers={"Host": host})
        assert r.status_code == 403 and "error" in r.json()
    assert httpx.get(f"{live_server}/", headers={"Host": "evil.com"}).status_code == 403
    r = httpx.get(f"{live_server}/api/today", headers={"Host": f"localhost:{port}"})
    assert r.status_code == 200


def test_cross_origin_skip_is_rejected(live_server):
    before = httpx.get(f"{live_server}/api/today").json()["topic"]
    r = httpx.post(
        f"{live_server}/api/today/skip", headers={"Origin": "http://evil.com"}
    )
    assert r.status_code == 403 and r.json() == {"error": "bad_origin"}
    assert httpx.get(f"{live_server}/api/today").json()["topic"] == before
    same = httpx.post(f"{live_server}/api/today/skip", headers={"Origin": live_server})
    assert same.status_code == 200


def test_deep_health_answers_at_once(live_server):
    r = httpx.get(f"{live_server}/api/health?deep=1", timeout=5)
    names = [c["name"] for c in r.json()["checks"]]
    assert names == [
        "ffmpeg",
        "claude_installed",
        "claude_login",
        "transcriber_model",
        "data_dir",
    ]
