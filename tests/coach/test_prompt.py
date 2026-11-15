import copy
from datetime import date

from diction_diary.coach.base import ReviewRequest
from diction_diary.coach.fake import fake_review
from diction_diary.coach.prompt import render_prompt
from diction_diary.models import (
    AnalysisResult,
    Finding,
    Focus,
    TrendDigest,
    WeekStats,
)
from diction_diary.topics.bank import Topic
from diction_diary.transcribe.fake import fake_transcript

TOPIC = Topic(
    id="t1",
    prompt="Describe a trip you remember.",
    domain="travel",
    format="describe",
    familiarity="known",
    primer=None,
)


def _with_gap(transcript, after: int, gap: float):
    """Widen the gap after word `after` to `gap` seconds by shifting later words."""
    t = copy.deepcopy(transcript)
    nxt = t.words[after + 1]
    delta = gap - (nxt.start - t.words[after].end)
    for w in t.words[after + 1 :]:
        w.start = round(w.start + delta, 3)
        w.end = round(w.end + delta, 3)
    return t


def _digest():
    w1 = WeekStats(date(2026, 10, 5), 4, {"wpm": 150.0, "fillers_certain_per_min": 6.0})
    w2 = WeekStats(date(2026, 11, 9), 5, {"wpm": 140.0, "fillers_certain_per_min": 3.5})
    return TrendDigest(
        session_count=9,
        weeks=[w1, w2],
        first_week=w1,
        last_week=w2,
        filler_terms={"um": [5, 3], "like": [4, 4]},
        focus_follow_rate=0.6,
    )


def section(p: str, title: str) -> str:
    """The body of one rendered `## title` section (the template has none)."""
    return p.split(f"\n## {title}\n", 1)[1].split("\n\n", 1)[0]


def req_with(
    *,
    gap_after_word_2: float | None = None,
    findings: list[tuple[int, str, str]] | None = None,
    notebook: str | None = None,
    digest: TrendDigest | None = None,
    recent: list[dict] | None = None,
    last_focus: Focus | None = None,
    previous_attempt=None,
    transcript=None,
    topic: Topic = TOPIC,
) -> ReviewRequest:
    t = transcript or fake_transcript()
    if gap_after_word_2 is not None:
        t = _with_gap(t, 2, gap_after_word_2)
    fs = [
        Finding(kind, term, 3, 3, "python", "candidate", id=fid)
        for fid, kind, term in (findings or [])
    ]
    return ReviewRequest(
        topic=topic,
        transcript=t,
        analysis=AnalysisResult(
            metrics={"wpm": 197.30458, "word_count": 61.0}, findings=fs
        ),
        notebook=notebook,
        digest=digest,
        recent=recent or [],
        last_focus=last_focus,
        previous_attempt=previous_attempt,
    )


def test_prompt_contents():
    p = render_prompt(
        req_with(
            gap_after_word_2=1.8, findings=[(17, "filler", "like")], notebook="NB-MARK"
        )
    )
    assert "expect false positives and misses" in p
    assert "[⏸1.8s]" in section(p, "Transcript")
    assert "#17" in section(p, "Python findings")
    assert "<notebook>\nNB-MARK\n</notebook>" in section(p, "Coach notebook")
    assert "[0]" in section(p, "Transcript")  # word indices inline


def test_prompt_verbatim_framing_rubric_and_sections():
    p = render_prompt(req_with())
    assert (
        "automated first pass — rule-based heuristics; expect false positives and "
        "misses; use as evidence, not as truth." in p
    )
    for row in (
        "| clarity | listener often lost | main point clear, some muddled stretches | every point lands first time |",
        "| structure | no discernible shape | has a point but wanders | clear opening, logical progression, deliberate close |",
        "| concision | heavy padding and repetition | some padding | every sentence earns its place |",
        "| vocabulary | vague, generic, repetitive | adequate, a few precise choices | precise, varied, vivid without showing off |",
        "| confidence | constant hedging, trails off | some hedging | committed claims; hedges only when warranted |",
        "| fluency | frequent fillers, restarts, long hesitations | occasional | smooth; pauses used deliberately |",
    ):
        assert row in p
    for section in ("Habits (first seen)", "Wins", "Current focus", "Tried & results"):
        assert section in p


def test_pause_marker_placement_and_threshold():
    tr = section(render_prompt(req_with(gap_after_word_2=1.8)), "Transcript")
    assert "[2]I [⏸1.8s] [3]think" in tr
    assert tr.count("[⏸") == 1
    # a gap of exactly 1.0 s is not a pause
    tr = section(render_prompt(req_with(gap_after_word_2=1.0)), "Transcript")
    assert "[⏸" not in tr


def test_breath_does_not_hide_pause():
    # [28]day. [29][breath] [30]I — widen the gap from 28 to 30 to 2.4 s
    t = fake_transcript()
    delta = 2.4 - (t.words[30].start - t.words[28].end)
    for w in t.words[30:]:
        w.start, w.end = round(w.start + delta, 3), round(w.end + delta, 3)
    tr = section(render_prompt(req_with(transcript=t)), "Transcript")
    assert tr.count("[⏸") == 1
    assert "[28]day. [⏸2.4s] [29][breath] [30]I" in tr


def test_finding_rendering():
    p = render_prompt(
        req_with(findings=[(17, "filler", "like"), (18, "hedge", "i think")])
    )
    assert '#17 filler "like" [3–3] (candidate)' in p
    req = req_with()
    req.analysis.findings = [Finding("hedge", "i think", 2, 3, "python", None, id=4)]
    p = render_prompt(req)
    assert '#4 hedge "i think" [2–3]' in p
    assert "None" not in p.split("#4", 1)[1].splitlines()[0]


def test_metrics_rounded():
    p = render_prompt(req_with())
    assert "wpm 197.3" in p
    assert "197.30458" not in p


def test_topic_and_primer():
    t = Topic("t2", "Explain tides.", "science", "explain", "new", "PRIMER-MARK")
    p = render_prompt(req_with(topic=t))
    assert (
        "Explain tides." in p and "explain" in p and "new" in p and "PRIMER-MARK" in p
    )


def test_prompt_first_session():
    p = render_prompt(req_with(digest=None, recent=[]))
    assert "No previous sessions" in p


def test_prompt_history_rendered():
    recent = [
        {
            "date": date(2026, 11, 14),
            "topic_id": "x",
            "gist": "GIST-MARK",
            "focus_title": "FOCUS-T",
            "focus_followed": "partly",
        }
    ]
    focus = Focus("Pause instead of um", "LAST-FOCUS-MARK", date(2026, 11, 14))
    p = render_prompt(req_with(digest=_digest(), recent=recent, last_focus=focus))
    assert "No previous sessions" not in p
    assert "GIST-MARK" in p and "FOCUS-T" in p and "partly" in p
    assert "LAST-FOCUS-MARK" in p
    assert "9 sessions" in p and "60%" in p and "um" in p


def test_prompt_retry_includes_previous():
    p = render_prompt(req_with(previous_attempt=fake_review()))
    assert "## PREVIOUS ATTEMPT" in p
    assert fake_review().focus_next.title in p
    assert fake_review().notebook not in p
    assert "## PREVIOUS ATTEMPT" not in render_prompt(req_with())
