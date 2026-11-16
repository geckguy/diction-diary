"""Upload to review through the dev-fakes server (fake transcriber and coach).

Robyn drops each multipart part's own Content-Type, so the server reads the
audio type from the `content_type` form field, falling back to the filename.
The type in the httpx file tuple below is never seen by the server.
"""

import subprocess
import time

import httpx
import pytest


@pytest.fixture(scope="module")
def webm_tone(tmp_path_factory):
    path = tmp_path_factory.mktemp("tone") / "tone.webm"
    subprocess.run(
        ["ffmpeg", "-f", "lavfi", "-i", "sine=f=440:d=2", "-c:a", "libopus",
         str(path), "-y"],
        check=True,
        capture_output=True,
    )  # fmt: skip
    return path.read_bytes()


def today_topic_id(base):
    return httpx.get(f"{base}/api/today").json()["topic"]["id"]


def poll_until(fetch, done, timeout):
    deadline = time.monotonic() + timeout
    while True:
        body = fetch()
        if done(body) or time.monotonic() > deadline:
            return body
        time.sleep(0.1)


def upload(base, data, *, filename="a.webm", **form):
    form.setdefault("topic_id", today_topic_id(base))
    return httpx.post(
        f"{base}/api/sessions",
        files={"audio": (filename, data, "application/octet-stream")},
        data=form,
    )


def finished(base, sid, timeout=30):
    return poll_until(
        lambda: httpx.get(f"{base}/api/sessions/{sid}").json(),
        lambda b: b["status"] in ("done", "failed", "coach_pending"),
        timeout,
    )


@pytest.fixture(scope="module")
def done_sid(live_server, webm_tone):
    sid = upload(live_server, webm_tone, content_type="audio/webm").json()["id"]
    assert finished(live_server, sid)["status"] == "done"
    return sid


def test_upload_to_done(live_server, webm_tone):
    r = upload(live_server, webm_tone, content_type="audio/webm")
    assert r.status_code == 201
    sid = r.json()["id"]
    body = finished(live_server, sid)
    assert body["status"] == "done", body
    assert body["review"]["gist"] and body["transcript"]["words"]
    assert body["metrics"]["python"]["wpm"] > 0
    assert "rubric_clarity" in body["metrics"]["llm"]
    assert body["topic"]["id"] and body["attempt"] == 1
    assert body["duration_s"] == pytest.approx(2.0, abs=0.2)


def test_audio_round_trips(live_server, webm_tone, done_sid):
    r = httpx.get(f"{live_server}/api/sessions/{done_sid}/audio")
    assert r.status_code == 200 and r.content == webm_tone
    assert r.headers["content-type"] == "audio/webm"


def test_notebook_after_review(live_server, done_sid):
    r = httpx.get(f"{live_server}/api/notebook").json()
    assert r["content"] and done_sid in [v["session_id"] for v in r["versions"]]


def test_retry_conflict(live_server, done_sid):
    r = httpx.post(f"{live_server}/api/sessions/{done_sid}/retry")
    assert r.status_code == 409 and r.json() == {"error": "cannot_retry"}


def test_try_again_links_to_parent(live_server, webm_tone, done_sid):
    r = upload(live_server, webm_tone, parent_session_id=str(done_sid), topic_id="")
    assert r.status_code == 201
    body = finished(live_server, r.json()["id"])
    assert (body["attempt"], body["parent_session_id"]) == (2, done_sid)
    assert body["status"] == "done"


def test_bad_topic_400(live_server, webm_tone):
    r = upload(live_server, webm_tone, topic_id="no-such-topic")
    assert r.status_code == 400 and r.json() == {"error": "bad_topic"}


def test_unsupported_type_415(live_server):
    r = upload(live_server, b"hello", filename="notes.txt", content_type="text/plain")
    assert r.status_code == 415 and r.json() == {"error": "unsupported_type"}


def test_content_type_with_codecs_accepted(live_server, webm_tone):
    # browsers name a FormData blob "blob": only the content_type field tells
    r = upload(
        live_server, webm_tone, filename="blob", content_type="audio/webm;codecs=opus"
    )
    assert r.status_code == 201
    assert finished(live_server, r.json()["id"])["status"] == "done"


def test_too_large_413(live_server):
    r = upload(live_server, b"x" * (25 * 1024 * 1024 + 1), content_type="audio/webm")
    assert r.status_code == 413 and r.json() == {"error": "too_large"}


def test_unknown_session_404(live_server):
    assert httpx.get(f"{live_server}/api/sessions/999999").status_code == 404
    assert httpx.get(f"{live_server}/api/sessions/abc").status_code == 404
    assert httpx.post(f"{live_server}/api/sessions/999999/retry").status_code == 404


def test_cross_origin_upload_rejected(live_server, webm_tone):
    r = httpx.post(
        f"{live_server}/api/sessions",
        files={"audio": ("a.webm", webm_tone)},
        data={"topic_id": today_topic_id(live_server)},
        headers={"Origin": "http://evil.com"},
    )
    assert r.status_code == 403 and r.json() == {"error": "bad_origin"}


def test_two_quick_uploads_both_finish(live_server, webm_tone):
    ids = [upload(live_server, webm_tone).json()["id"] for _ in range(2)]
    assert [finished(live_server, i)["status"] for i in ids] == ["done", "done"]


def test_live_browser_webm_upload_to_done(live_server, live_webm):
    """A header-less MediaRecorder-style WebM (no Duration element) gets reviewed."""
    r = upload(live_server, live_webm.read_bytes(), content_type="audio/webm")
    assert r.status_code == 201
    body = finished(live_server, r.json()["id"])
    assert body["status"] == "done", body
    assert body["duration_s"] == pytest.approx(2.0, abs=0.2)
