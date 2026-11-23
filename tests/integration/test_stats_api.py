"""GET /api/stats through the dev-fakes server. Other tests add sessions to the
shared server, so these check the shape, not exact counts."""

import httpx
import pytest

TOP_KEYS = {"range", "today", "overview", "trends", "fillers", "vocabulary",
            "focus", "by_format", "by_domain", "retry_uplift"}  # fmt: skip


@pytest.mark.parametrize("bad", ["1y", "", "ALL", "2w,3m"])
def test_stats_bad_range_400(live_server, bad):
    r = httpx.get(f"{live_server}/api/stats", params={"range": bad})
    assert r.status_code == 400
    assert r.json() == {"error": "bad_query", "field": "range"}


@pytest.mark.parametrize("range_", ["2w", "3m", "all", None])
def test_stats_shape(live_server, range_):
    params = {} if range_ is None else {"range": range_}
    r = httpx.get(f"{live_server}/api/stats", params=params)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == TOP_KEYS
    assert body["range"] == (range_ or "3m")
    assert set(body["overview"]) == {"current_streak", "longest_streak",
                                     "total_sessions", "total_minutes", "calendar"}  # fmt: skip
    assert set(body["trends"]) == {"series", "change"}
    assert "wpm" in body["trends"]["series"]
    assert "rubric_clarity" in body["trends"]["series"]
    assert set(body["fillers"]) == {"terms", "retired", "rising"}
    assert set(body["vocabulary"]) == {"first_time_words", "overused", "suggestions"}
    assert set(body["focus"]) == {"items", "rate"}
    assert isinstance(body["by_format"], list) and isinstance(body["by_domain"], list)
    assert set(body["retry_uplift"]) == {"pairs", "mean_delta"}
