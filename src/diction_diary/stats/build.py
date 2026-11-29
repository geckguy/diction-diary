"""Every stats-page dataset in one payload (spec §7), from a fixed set of queries.

All values are JSON-ready: ISO date strings, plain lists and dicts, and `None`
where a rate has nothing to divide by, never NaN.
"""

from collections import defaultdict
from datetime import date, timedelta
from functools import cache
from statistics import fmean
from typing import Literal

from wordfreq import zipf_frequency

from diction_diary.analysis.lexicon import load_lexicon, normalize_token, phrase
from diction_diary.analysis.phrases import speech_words
from diction_diary.memory.digest import FOLLOW_SCORE
from diction_diary.models import (
    RUBRIC_DIMENSIONS,
    Finding,
    Session,
    SessionStatus,
    counts_as_usage,
)
from diction_diary.store.repo import Repo
from diction_diary.topics.bank import Topic
from diction_diary.topics.today import compute_streak

type Range = Literal["2w", "3m", "all"]
RANGES: tuple[str, ...] = ("2w", "3m", "all")
# Days back from today that still count; `date >= today - n`.
_RANGE_DAYS = {"2w": 13, "3m": 90}

RUBRIC_METRICS = tuple(f"rubric_{d}" for d in RUBRIC_DIMENSIONS)
LLM_METRICS = frozenset({"llm_fillers_confirmed_per_min", *RUBRIC_METRICS})
TREND_METRICS = (
    "fillers_candidate_per_min",
    "llm_fillers_confirmed_per_min",
    "wpm",
    "pauses_gt_1s",
    "hedges_per_min",
    "mtld",
    *RUBRIC_METRICS,
)
MEAN_WINDOW = 7
CHANGE_MIN_POINTS = 6
CHANGE_WINDOW = 5
TURNOVER_MIN_SESSIONS = 10
TURNOVER_WINDOW = 5
TURNOVER_MIN_COUNT = 3
FIRST_WORDS_LIMIT = 30
FIRST_WORD_MIN_LETTERS = 4
FIRST_WORD_MAX_ZIPF = 4.0
OVERUSED_MIN_SESSIONS = 3
USAGE_KINDS = ("filler", "hedge")

type Metrics = dict[str, dict[str, float]]


def range_start(today: date, range_: Range) -> date | None:
    """The earliest date in range, or None for all of history."""
    if range_ not in RANGES:
        raise ValueError(f"unknown range {range_!r}")
    days = _RANGE_DAYS.get(range_)
    return None if days is None else today - timedelta(days=days)


@cache
def _lexicon():
    return load_lexicon()


@cache
def _is_rare_word(word: str) -> bool:
    return (
        word.isalpha()
        and len(word) >= FIRST_WORD_MIN_LETTERS
        and zipf_frequency(word, "en") < FIRST_WORD_MAX_ZIPF
    )


def _term(f: Finding) -> str:
    return " ".join(phrase(f.term))


def _metric(metrics: Metrics, name: str) -> float | None:
    source = "llm" if name in LLM_METRICS else "python"
    return metrics.get(source, {}).get(name)


def _rubric(metrics: Metrics) -> dict[str, float]:
    llm = metrics.get("llm", {})
    return {d: llm[f"rubric_{d}"] for d in RUBRIC_DIMENSIONS if f"rubric_{d}" in llm}


def _ref(s: Session) -> dict:
    return {"session_id": s.id, "date": s.date.isoformat()}


def build_stats(
    repo: Repo, bank_by_id: dict[str, Topic], today: date, range_: Range
) -> dict:
    since = range_start(today, range_)
    # All done sessions (retry parents and first uses can predate the range),
    # in session order.
    rows = repo.list_sessions(status=SessionStatus.DONE)
    rows.sort(key=lambda r: (r[0].date, r[0].id))
    metrics_of = {s.id: m for s, m in rows}
    done = {s.id: s for s, _ in rows}
    in_range = [s for s, _ in rows if since is None or s.date >= since]
    findings_of = repo.done_findings(since)

    return {
        "range": range_,
        "today": today.isoformat(),
        "overview": _overview(repo, in_range, today),
        "trends": _trends(in_range, metrics_of),
        "fillers": _fillers(findings_of, in_range, metrics_of),
        "vocabulary": _vocabulary(repo, since, findings_of),
        "focus": _focus(repo, since),
        "by_format": _by_key(in_range, metrics_of, bank_by_id, "format"),
        "by_domain": _by_key(in_range, metrics_of, bank_by_id, "domain"),
        "retry_uplift": _retry_uplift(in_range, done, metrics_of),
    }


def _overview(repo: Repo, sessions: list[Session], today: date) -> dict:
    streak = compute_streak(repo.completed_dates(), today)
    per_day: dict[date, int] = defaultdict(int)
    for s in sessions:
        per_day[s.date] += 1
    seconds = sum(s.duration_s or 0.0 for s in sessions)
    return {
        "current_streak": streak.current,
        "longest_streak": streak.longest,
        "total_sessions": len(sessions),
        "total_minutes": round(seconds / 60, 1),
        "calendar": [
            {"date": d.isoformat(), "count": n} for d, n in sorted(per_day.items())
        ],
    }


def _trends(sessions: list[Session], metrics_of: dict[int, Metrics]) -> dict:
    series: dict[str, list[dict]] = {}
    change: dict[str, dict] = {}
    for name in TREND_METRICS:
        points: list[dict] = []
        values: list[float] = []
        for s in sessions:
            value = _metric(metrics_of[s.id], name)
            if value is None:
                continue
            values.append(value)
            points.append(
                {**_ref(s), "value": value, "mean7": fmean(values[-MEAN_WINDOW:])}
            )
        series[name] = points
        if len(values) >= CHANGE_MIN_POINTS:
            change[name] = {
                "first": fmean(values[:CHANGE_WINDOW]),
                "last": fmean(values[-CHANGE_WINDOW:]),
                "n": len(values),
            }
    return {"series": series, "change": change}


def _fillers(
    findings_of: dict[int, list[Finding]],
    sessions: list[Session],
    metrics_of: dict[int, Metrics],
) -> dict:
    """Per-term counts of fillers and hedges for every session in range."""
    # Keyed by (kind, term): a filler and a hedge can share a term.
    keys: set[tuple[str, str]] = set()
    counts: list[dict[tuple[str, str], int]] = []
    for s in sessions:
        c: dict[tuple[str, str], int] = defaultdict(int)
        for f in findings_of.get(s.id, []):
            term = _term(f)
            if term and f.kind in USAGE_KINDS and counts_as_usage(f):
                keys.add((f.kind, term))
                c[f.kind, term] += 1
        counts.append(c)

    totals = {k: sum(c.get(k, 0) for c in counts) for k in keys}
    terms = []
    for key in sorted(keys, key=lambda k: (-totals[k], k[1], k[0])):
        kind, term = key
        points = []
        for s, c in zip(sessions, counts, strict=True):
            speaking = metrics_of[s.id].get("python", {}).get("speaking_time_s")
            n = c.get(key, 0)
            points.append(
                {
                    **_ref(s),
                    "count": n,
                    "per_min": n / (speaking / 60)
                    if speaking and speaking > 0
                    else None,
                }
            )
        terms.append({"term": term, "kind": kind, "points": points})

    retired: list[dict] = []
    rising: list[dict] = []
    if len(sessions) >= TURNOVER_MIN_SESSIONS:
        for key in keys:
            kind, term = key
            before = sum(c.get(key, 0) for c in counts[:TURNOVER_WINDOW])
            after = sum(c.get(key, 0) for c in counts[-TURNOVER_WINDOW:])
            entry = {"term": term, "kind": kind, "before": before, "after": after}
            if before >= TURNOVER_MIN_COUNT and after == 0:
                retired.append(entry)
            elif before == 0 and after >= TURNOVER_MIN_COUNT:
                rising.append(entry)
        retired.sort(key=lambda e: (-e["before"], e["term"], e["kind"]))
        rising.sort(key=lambda e: (-e["after"], e["term"], e["kind"]))
    return {"terms": terms, "retired": retired, "rising": rising}


def _vocabulary(
    repo: Repo, since: date | None, findings_of: dict[int, list[Finding]]
) -> dict:
    # First use of each rare word across all done history, in session order.
    lex = _lexicon()
    first: dict[str, tuple[date, int, int]] = {}
    for sid, d, words in repo.done_transcript_words():
        for w in speech_words(words, lex):
            token = normalize_token(w.text)
            if token not in first and _is_rare_word(token):
                first[token] = (d, sid, w.index)
    fresh = sorted(
        (
            (d, sid, i, word)
            for word, (d, sid, i) in first.items()
            if since is None or d >= since
        ),
        reverse=True,
    )
    first_time_words = [
        {"word": word, "date": d.isoformat(), "session_id": sid}
        for d, sid, _, word in fresh[:FIRST_WORDS_LIMIT]
    ]

    used_in: dict[str, set[int]] = defaultdict(set)
    for sid, findings in findings_of.items():
        for f in findings:
            term = _term(f)
            if term and f.kind == "overused" and counts_as_usage(f):
                used_in[term].add(sid)
    overused = sorted(
        (
            {"term": t, "sessions": len(ids)}
            for t, ids in used_in.items()
            if len(ids) >= OVERUSED_MIN_SESSIONS
        ),
        key=lambda e: (-e["sessions"], e["term"]),
    )

    suggestions = [
        {
            **x,
            "suggested_on": x["suggested_on"].isoformat(),
            "first_adopted_on": x["first_adopted_on"].isoformat()
            if x["first_adopted_on"]
            else None,
        }
        for x in repo.done_suggestions(since)
    ]
    return {
        "first_time_words": first_time_words,
        "overused": overused,
        "suggestions": suggestions,
    }


def _focus(repo: Repo, since: date | None) -> dict:
    """Each review's focus, judged by the next review's `focus_followed`."""
    reviews = repo.done_reviews()
    items = []
    for i, (sid, d, title, instruction, _) in enumerate(reviews):
        if since is not None and d < since:
            continue
        verdict = reviews[i + 1][4] if i + 1 < len(reviews) else None
        items.append(
            {
                "date": d.isoformat(),
                "session_id": sid,
                "title": title,
                "instruction": instruction,
                "verdict": verdict,
            }
        )
    scores = [FOLLOW_SCORE[i["verdict"]] for i in items if i["verdict"] in FOLLOW_SCORE]
    return {"items": items, "rate": fmean(scores) if scores else None}


def _by_key(
    sessions: list[Session],
    metrics_of: dict[int, Metrics],
    bank_by_id: dict[str, Topic],
    attr: str,
) -> list[dict]:
    """Mean of each rubric dimension per topic format or domain. Sessions without
    rubric metrics, or whose topic left the bank, are skipped."""
    scores: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    count: dict[str, int] = defaultdict(int)
    for s in sessions:
        rubric = _rubric(metrics_of[s.id])
        topic = bank_by_id.get(s.topic_id)
        if not rubric or topic is None:
            continue
        key = getattr(topic, attr)
        count[key] += 1
        for d, v in rubric.items():
            scores[key][d].append(v)
    return [
        {
            "key": key,
            "sessions": count[key],
            "rubric": {
                d: fmean(scores[key][d]) for d in RUBRIC_DIMENSIONS if scores[key][d]
            },
        }
        for key in sorted(count)
    ]


def _retry_uplift(
    sessions: list[Session], done: dict[int, Session], metrics_of: dict[int, Metrics]
) -> dict:
    """Mean of (retry's rubric mean − its done parent's rubric mean)."""
    deltas = []
    for s in sessions:
        if s.attempt < 2 or s.parent_session_id not in done:
            continue
        child = _rubric(metrics_of[s.id])
        parent = _rubric(metrics_of[s.parent_session_id])
        if child and parent:
            deltas.append(fmean(child.values()) - fmean(parent.values()))
    return {"pairs": len(deltas), "mean_delta": fmean(deltas) if deltas else None}
