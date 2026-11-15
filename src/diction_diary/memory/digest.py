"""The trend digest: weekly metric means and filler counts the coach may cite."""

from collections import defaultdict
from datetime import date, timedelta
from statistics import fmean

from diction_diary.analysis.lexicon import phrase
from diction_diary.models import SessionStatus, TrendDigest, WeekStats
from diction_diary.store.repo import Repo

DIGEST_METRICS = (
    "wpm",
    "fillers_certain_per_min",
    "llm_fillers_confirmed_per_min",
    "hedges_per_min",
    "mtld",
    "longest_pause_s",
    "rubric_clarity",
    "rubric_structure",
    "rubric_concision",
    "rubric_vocabulary",
    "rubric_confidence",
    "rubric_fluency",
)
MAX_WEEKS = 8
_FOLLOW_SCORE = {"yes": 1.0, "partly": 0.5, "no": 0.0}


def _week_start(d: date) -> date:
    """Monday of d's ISO week."""
    return d - timedelta(days=d.weekday())


def _counts_as_filler(source: str, kind: str, verdict: str | None) -> bool:
    if source == "python":
        return kind == "filler" and verdict == "confirmed"
    return source == "llm" and kind == "filler" and verdict == "added"


def build_digest(repo: Repo, today: date) -> TrendDigest | None:
    """Digest of done sessions dated on or before `today`; None when there are none."""
    sessions = [
        s for s in repo.sessions_with_status([SessionStatus.DONE]) if s.date <= today
    ]
    if not sessions:
        return None
    week_of = {s.id: _week_start(s.date) for s in sessions}

    # values[week][metric] -> one value per session that has the metric
    values: dict[date, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for sid, _, _, name, value, _ in repo.metric_rows(None):
        if sid in week_of and name in DIGEST_METRICS:
            values[week_of[sid]][name].append(value)

    per_week: dict[date, int] = defaultdict(int)
    for s in sessions:
        per_week[week_of[s.id]] += 1
    all_weeks = [
        WeekStats(
            week_start=w,
            sessions=n,
            means={m: fmean(values[w][m]) for m in DIGEST_METRICS if values[w][m]},
        )
        for w, n in sorted(per_week.items())
    ]
    weeks = all_weeks[-MAX_WEEKS:]
    position = {w.week_start: i for i, w in enumerate(weeks)}

    filler_terms: dict[str, list[int]] = {}
    for s in sessions:
        i = position.get(week_of[s.id])
        if i is None:
            continue
        for f in repo.get_findings(s.id):
            term = " ".join(phrase(f.term))
            if term and _counts_as_filler(f.source, f.kind, f.verdict):
                filler_terms.setdefault(term, [0] * len(weeks))[i] += 1

    scores = [
        _FOLLOW_SCORE[v]
        for v in repo.focus_followed_verdicts(today)
        if v in _FOLLOW_SCORE
    ]
    return TrendDigest(
        session_count=len(sessions),
        weeks=weeks,
        first_week=all_weeks[0],
        last_week=all_weeks[-1],
        filler_terms=filler_terms,
        focus_follow_rate=sum(scores) / len(scores) if scores else None,
    )
