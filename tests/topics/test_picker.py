import random
from collections import Counter
from datetime import date, datetime, time, timedelta

import pytest
from synthetic import synthetic_bank

from diction_diary.models import TopicLogEntry
from diction_diary.topics import picker
from diction_diary.topics.bank import DOMAINS, FORMATS, Topic
from diction_diary.topics.picker import (
    FormatScore,
    avoidance_factor,
    balance_factor,
    pick_topic,
    weakness_factor,
)

B = synthetic_bank()
D = date(2026, 11, 15)


def _at(day: date, hour: int = 9) -> datetime:
    return datetime.combine(day, time(hour)).astimezone()


def shown(topic: Topic, day: date) -> TopicLogEntry:
    return TopicLogEntry(date=day, topic_id=topic.id, action="shown", at=_at(day))


def skip(day: date, topic: Topic | None = None) -> TopicLogEntry:
    topic = topic or B[0]
    return TopicLogEntry(date=day, topic_id=topic.id, action="skipped", at=_at(day, 10))


# Ten days of shown history spread across the bank.
H = [shown(B[i * 37], D - timedelta(days=10 - i)) for i in range(10)]

by_id = {t.id: t for t in B}
_sports = [t for t in B if t.domain == "sports"]
H_skips = [skip(D - timedelta(days=5 - i), _sports[i]) for i in range(5)]


def test_deterministic():
    assert pick_topic(B, H, {}, D) == pick_topic(B, H, {}, D)


def test_seed_includes_history_length(monkeypatch):
    # so a skip on the same day yields a fresh draw
    seeds = []
    real = random.Random
    monkeypatch.setattr(picker.random, "Random", lambda s: seeds.append(s) or real(s))
    pick_topic(B, H, {}, D)
    pick_topic(B, H + [skip(D)], {}, D)
    assert seeds == [f"{D.isoformat()}#{len(H)}", f"{D.isoformat()}#{len(H) + 1}"]


def test_never_repeats():
    assert pick_topic(B, H, {}, D).id not in {e.topic_id for e in H}


def test_exhausted_bank_falls_back_to_least_recent():
    H_all = [shown(t, D - timedelta(days=i)) for i, t in enumerate(B)]
    assert pick_topic(B, H_all, {}, D).id in {t.id for t in B[-100:]}


def _simulate_60_days(start: date) -> tuple[Counter, Counter, float]:
    history: list[TopicLogEntry] = []
    picks: list[Topic] = []
    for i in range(60):
        day = start + timedelta(days=i)
        t = pick_topic(B, history, {}, day)
        history.append(shown(t, day))
        picks.append(t)
    doms = Counter(dict.fromkeys(DOMAINS, 0))
    doms.update(t.domain for t in picks)
    fmts = Counter(dict.fromkeys(FORMATS, 0))
    fmts.update(t.format for t in picks)
    new = sum(t.familiarity == "new" for t in picks) / len(picks)
    return doms, fmts, new


def test_60_day_balance():
    # simulate 60 days of shown-only history
    doms, fmts, new = _simulate_60_days(date(2026, 1, 1))
    assert set(doms) == set(DOMAINS) and set(fmts) == set(FORMATS)
    assert max(doms.values()) <= 9 and min(fmts.values()) >= 4 and 0.25 <= new <= 0.60


def test_weakness_factor_values():
    s = {"story": FormatScore(2.0, 5), "explain": FormatScore(4.0, 5)}
    assert weakness_factor("story", s) == pytest.approx(2.0)  # overall 3.0, gap 1.0
    assert weakness_factor("explain", s) == 1.0
    assert weakness_factor("compare", s) == 1.0  # n < 3 (absent)
    assert weakness_factor("story", {"story": FormatScore(2.0, 2)}) == 1.0  # n < 3
    assert weakness_factor("story", {}) == 1.0


def test_weakness_factor_is_capped_and_weighted():
    s = {"story": FormatScore(1.0, 3), "explain": FormatScore(5.0, 9)}
    # overall = (3 + 45) / 12 = 4.0; gap 3.0 → capped at 2.0
    assert weakness_factor("story", s) == 2.0
    s = {"story": FormatScore(3.0, 3), "explain": FormatScore(3.5, 3)}
    # overall 3.25; gap 0.25 → 1.25
    assert weakness_factor("story", s) == pytest.approx(1.25)


def test_avoidance_floor():
    # domain skipped 5/5 times
    assert avoidance_factor("sports", H_skips, by_id) == 0.5


def test_avoidance_needs_three_entries_and_is_gentle():
    assert avoidance_factor("sports", H_skips[:2], by_id) == 1.0
    mixed = [shown(_sports[5], D), shown(_sports[6], D), shown(_sports[7], D)]
    mixed.append(skip(D, _sports[8]))
    assert avoidance_factor("sports", mixed, by_id) == pytest.approx(0.75)
    assert avoidance_factor("food", H_skips, by_id) == 1.0


def test_balance_factor():
    assert balance_factor(B[0], []) == 1.0
    t = B[0]
    recent = [t] * 4
    # each attr observed 4 of 4: domain 1/(0.5 + 4/(4/15)) etc.
    expected = 1.0
    for n_values in (len(DOMAINS), len(FORMATS), 2):
        expected /= 0.5 + 4 / (4 / n_values)
    assert balance_factor(t, recent) == pytest.approx(expected)
    other = next(
        x
        for x in B
        if x.domain != t.domain
        and x.format != t.format
        and x.familiarity != t.familiarity
    )
    assert balance_factor(other, recent) == pytest.approx(2.0**3)


def test_weakness_shifts_distribution():
    # over 300 seeded days: story picks with weak story ≥ 1.3× baseline
    weak = {f: FormatScore(4.0, 5) for f in FORMATS}
    weak["story"] = FormatScore(2.0, 5)
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(300)]
    base = sum(pick_topic(B, H, {}, d).format == "story" for d in days)
    boosted = sum(pick_topic(B, H, weak, d).format == "story" for d in days)
    assert base > 0
    assert boosted >= 1.3 * base
