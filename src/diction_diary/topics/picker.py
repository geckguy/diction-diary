"""Deterministic daily topic picker.

Weight = balance x weakness x avoidance, drawn with an RNG seeded by the
day and the history length (so a same-day skip yields a fresh draw).
"""

import random
from dataclasses import dataclass
from datetime import date

from diction_diary.models import TopicLogEntry
from diction_diary.topics.bank import DOMAINS, FAMILIARITIES, FORMATS, Topic

RECENT_WINDOW = 30
MIN_SCORED = 3
MIN_AVOIDANCE_ENTRIES = 3
AVOIDANCE_FLOOR = 0.5
WEAKNESS_CAP = 2.0
FALLBACK_SIZE = 100

_ATTRS: tuple[tuple[str, int], ...] = (
    ("domain", len(DOMAINS)),
    ("format", len(FORMATS)),
    ("familiarity", len(FAMILIARITIES)),
)


@dataclass(frozen=True)
class FormatScore:
    mean: float
    n: int


def balance_factor(t: Topic, recent: list[Topic]) -> float:
    if not recent:
        return 1.0
    factor = 1.0
    for attr, n_values in _ATTRS:
        value = getattr(t, attr)
        observed = sum(1 for r in recent if getattr(r, attr) == value)
        expected = len(recent) / n_values
        factor *= 1 / (0.5 + observed / expected)
    return factor


def weakness_factor(fmt: str, scores: dict[str, FormatScore]) -> float:
    own = scores.get(fmt)
    if own is None or own.n < MIN_SCORED:
        return 1.0
    qualifying = [s for s in scores.values() if s.n >= MIN_SCORED]
    total_n = sum(s.n for s in qualifying)
    overall_mean = sum(s.mean * s.n for s in qualifying) / total_n
    return min(max(1 + (overall_mean - own.mean), 1.0), WEAKNESS_CAP)


def avoidance_factor(
    domain: str, history: list[TopicLogEntry], bank_by_id: dict[str, Topic]
) -> float:
    shown = skipped = 0
    for e in history:
        t = bank_by_id.get(e.topic_id)
        if t is None or t.domain != domain:
            continue
        if e.action == "shown":
            shown += 1
        elif e.action == "skipped":
            skipped += 1
    if shown + skipped < MIN_AVOIDANCE_ENTRIES:
        return 1.0
    return max(AVOIDANCE_FLOOR, 1 - skipped / (shown + skipped))


def _least_recently_shown(
    bank: list[Topic], ordered: list[TopicLogEntry]
) -> list[Topic]:
    """Never-shown topics first (bank order), then oldest last-shown first."""
    last_shown = {e.topic_id: e.at for e in ordered if e.action == "shown"}

    def key(item: tuple[int, Topic]) -> tuple:
        i, t = item
        at = last_shown.get(t.id)
        return (False, i) if at is None else (True, at, i)

    return [t for _, t in sorted(enumerate(bank), key=key)[:FALLBACK_SIZE]]


def pick_topic(
    bank: list[Topic],
    history: list[TopicLogEntry],
    scores: dict[str, FormatScore],
    day: date,
) -> Topic:
    if not bank:
        raise ValueError("topic bank is empty")
    ordered = sorted(history, key=lambda e: e.at)
    bank_by_id = {t.id: t for t in bank}

    shown_topics = [
        bank_by_id[e.topic_id]
        for e in ordered
        if e.action == "shown" and e.topic_id in bank_by_id
    ]
    recent = shown_topics[-RECENT_WINDOW:]

    used = {e.topic_id for e in ordered}
    candidates = [t for t in bank if t.id not in used]
    if not candidates:
        candidates = _least_recently_shown(bank, ordered)

    weakness = {f: weakness_factor(f, scores) for f in {t.format for t in candidates}}
    avoidance = {
        d: avoidance_factor(d, ordered, bank_by_id)
        for d in {t.domain for t in candidates}
    }
    weights = [
        balance_factor(t, recent) * weakness[t.format] * avoidance[t.domain]
        for t in candidates
    ]
    rng = random.Random(f"{day.isoformat()}#{len(history)}")
    return rng.choices(candidates, weights=weights, k=1)[0]
