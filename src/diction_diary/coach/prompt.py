"""Render a ReviewRequest into the coach prompt: review.md, then the session."""

import math
from functools import cache
from importlib import resources
from itertools import pairwise

from diction_diary.analysis.lexicon import load_lexicon
from diction_diary.analysis.phrases import speech_words
from diction_diary.coach.base import ReviewRequest
from diction_diary.coach.schema import ReviewResponse
from diction_diary.models import Finding, TrendDigest, WeekStats, Word

PAUSE_THRESHOLD_S = 1.0


@cache
def _template() -> str:
    return (
        resources.files("diction_diary.coach")
        .joinpath("prompts", "review.md")
        .read_text("utf-8")
    )


@cache
def _lexicon():
    return load_lexicon()


def _num(v: float) -> str:
    """Compact but honest: one decimal from 1 up, two significant figures below.

    6.0 -> "6", 197.30458 -> "197.3", 0.04 -> "0.04", 0.153 -> "0.15", 0.0 -> "0".
    Small ratios (e.g. uncommon_word_ratio) must not collapse to "0".
    """
    if abs(v) >= 1 or math.isnan(v):
        return f"{v:.1f}".removesuffix(".0")
    s = f"{float(f'{v:.2g}'):f}"  # fixed-point, never exponent notation
    return s.rstrip("0").rstrip(".") or "0"


def _section(title: str, body: str) -> str:
    return f"## {title}\n{body.strip()}"


def _transcript(words: list[Word]) -> str:
    speech = speech_words(words, _lexicon())
    # a pause is placed right after the speech word that precedes it, so any
    # non-speech token inside the gap (e.g. [breath]) still shows at its index
    pause_after: dict[int, float] = {}
    for a, b in pairwise(speech):
        gap = b.start - a.end
        if gap > PAUSE_THRESHOLD_S:
            pause_after[a.index] = gap
    parts: list[str] = []
    for w in words:
        parts.append(f"[{w.index}]{w.text}")
        if w.index in pause_after:
            parts.append(f"[⏸{pause_after[w.index]:.1f}s]")
    return " ".join(parts) if parts else "(empty)"


def _finding(f: Finding) -> str:
    line = f'#{f.id} {f.kind} "{f.term}" [{f.start_idx}–{f.end_idx}]'
    return f"{line} ({f.confidence})" if f.confidence else line


def _week(w: WeekStats) -> str:
    means = ", ".join(f"{k} {_num(v)}" for k, v in sorted(w.means.items()))
    return f"{w.week_start.isoformat()} ({w.sessions} sessions): {means}"


def _digest(d: TrendDigest) -> str:
    lines = [f"{d.session_count} sessions in total."]
    if d.first_week and d.last_week:
        lines.append(f"First week {_week(d.first_week)}")
        lines.append(f"Last week {_week(d.last_week)}")
    if d.weeks:
        lines.append("Weekly means, oldest first:")
        lines += [f"- {_week(w)}" for w in d.weeks]
    if d.filler_terms:
        terms = "; ".join(
            f"{t} {'/'.join(map(str, c))}" for t, c in sorted(d.filler_terms.items())
        )
        lines.append(f"Filler counts per week, oldest first: {terms}")
    if d.focus_follow_rate is not None:
        lines.append(f"Focus followed: {d.focus_follow_rate:.0%} of sessions.")
    return "\n".join(lines)


def _recent(recent: list[dict]) -> str:
    lines = []
    for r in recent:
        d = r.get("date")
        day = d.isoformat() if hasattr(d, "isoformat") else str(d or "?")
        lines.append(
            f"- {day} [{r.get('topic_id', '?')}] {r.get('gist') or '(no gist)'}"
            f" | focus: {r.get('focus_title') or '-'}"
            f" | followed: {r.get('focus_followed') or '-'}"
        )
    return "\n".join(lines)


def _previous(p: ReviewResponse) -> str:
    lines = [f"Gist: {p.gist}", "Issues:"]
    for i in p.issues:
        lines.append(f'- {i.title}: "{i.quote}" -> "{i.better_version}"')
    lines.append(f"Focus given: {p.focus_next.title}: {p.focus_next.instruction}")
    r = p.rubric
    lines.append(
        f"Rubric: clarity {r.clarity}, structure {r.structure}, "
        f"concision {r.concision}, vocabulary {r.vocabulary}, "
        f"confidence {r.confidence}, fluency {r.fluency}"
    )
    return "\n".join(lines)


def render_request(req: ReviewRequest) -> str:
    t = req.topic
    topic = f"{t.prompt}\nformat: {t.format} | familiarity: {t.familiarity}"
    if t.primer:
        topic += f"\nprimer: {t.primer}"

    metrics = ", ".join(f"{k} {_num(v)}" for k, v in req.analysis.metrics.items())
    findings = "\n".join(_finding(f) for f in req.analysis.findings) or "(none)"

    sections = [
        _section("Topic", topic),
        _section("Transcript", _transcript(req.transcript.words)),
        _section("Python metrics", metrics or "(none)"),
        _section("Python findings", findings),
        # the notebook has its own Markdown headings, so fence it off
        _section(
            "Coach notebook",
            f"<notebook>\n{req.notebook.strip()}\n</notebook>"
            if req.notebook and req.notebook.strip()
            else "(empty: this is the first notebook)",
        ),
    ]
    if req.digest is None and not req.recent:
        sections.append(_section("History", "No previous sessions."))
    else:
        if req.digest is not None:
            sections.append(_section("Trend digest", _digest(req.digest)))
        if req.recent:
            sections.append(
                _section("Recent sessions, newest first", _recent(req.recent))
            )
    if req.last_focus is not None:
        f = req.last_focus
        focus = f"{f.title}: {f.instruction} (set {f.from_date.isoformat()})"
    else:
        focus = "(none: focus_followed is n/a)"
    sections.append(_section("Yesterday's focus", focus))
    if req.previous_attempt is not None:
        sections.append(_section("PREVIOUS ATTEMPT", _previous(req.previous_attempt)))
    header = (
        f"# This session\nDate: {req.session_date.isoformat()} | attempt: {req.attempt}"
    )
    return "\n\n".join([header, *sections])


def render_prompt(req: ReviewRequest) -> str:
    return f"{_template().rstrip()}\n\n{render_request(req)}\n"
