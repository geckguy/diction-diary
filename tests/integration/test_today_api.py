import httpx

KEYS = {"date", "topic", "last_focus", "streak", "sessions_today"}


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
