"""The day's topic, yesterday's focus, the streak, the entry and today's sessions.

"Today" is whatever the injected clock says: a local date, never UTC.
"""

import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from diction_diary.models import RUBRIC_DIMENSIONS, Focus, Session
from diction_diary.store.repo import Repo
from diction_diary.topics.bank import Topic
from diction_diary.topics.picker import FormatScore, pick_topic

RUBRIC_METRICS = frozenset(f"rubric_{d}" for d in RUBRIC_DIMENSIONS)


@dataclass(frozen=True)
class Streak:
    current: int
    longest: int


@dataclass
class TodayView:
    date: date
    topic: Topic
    last_focus: Focus | None
    streak: Streak
    # The diary's day number: days with a finished session before today, plus one.
    # It holds across today's takes.
    entry: int
    sessions_today: list[Session]


def compute_streak(dates: list[date], today: date) -> Streak:
    """`current` counts consecutive days ending today, or ending yesterday when
    today has no session yet. `longest` is the longest run in all of history."""
    days = sorted(set(dates))
    longest = run = 0
    prev: date | None = None
    for d in days:
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        longest = max(longest, run)
        prev = d

    present = set(days)
    end = today if today in present else today - timedelta(days=1)
    current = 0
    while end in present:
        current += 1
        end -= timedelta(days=1)
    return Streak(current, longest)


def format_scores(repo: Repo, bank_by_id: dict[str, Topic]) -> dict[str, FormatScore]:
    """Per topic format: the mean over done sessions of each session's mean rubric
    score. Sessions without rubric metrics, or whose topic left the bank, are skipped."""
    per_session: dict[int, list[float]] = defaultdict(list)
    topic_of: dict[int, str] = {}
    for sid, _day, topic_id, name, value, _source in repo.metric_rows(None):
        if name in RUBRIC_METRICS:
            per_session[sid].append(value)
            topic_of[sid] = topic_id

    by_format: dict[str, list[float]] = defaultdict(list)
    for sid, values in per_session.items():
        topic = bank_by_id.get(topic_of[sid])
        if topic is not None:
            by_format[topic.format].append(sum(values) / len(values))
    return {
        fmt: FormatScore(sum(means) / len(means), len(means))
        for fmt, means in by_format.items()
    }


class TodayService:
    def __init__(self, repo: Repo, bank: list[Topic], clock: Callable[[], date]):
        self.repo = repo
        self.bank = bank
        self.clock = clock
        self._by_id = {t.id: t for t in bank}
        # Picking reads the log and then writes to it. Robyn runs sync handlers one
        # at a time with one worker; the lock guards against the background worker
        # and a future switch to more workers.
        self._lock = threading.Lock()

    def topic(self, id: str) -> Topic | None:
        return self._by_id.get(id)

    def get_today(self) -> TodayView:
        with self._lock:
            today = self.clock()
            return self._view(today, self._current(today))

    def skip(self) -> TodayView:
        with self._lock:
            today = self.clock()
            current = self._current(today)
            self.repo.log_topic(today, current.id, "skipped")
            return self._view(today, self._pick_and_log(today))

    # Callers hold self._lock.

    def _current(self, today: date) -> Topic:
        """The most recent topic shown today, picking and logging one if there is
        none (or if its id is no longer in the bank)."""
        shown = [
            e for e in self.repo.topic_log() if e.action == "shown" and e.date == today
        ]
        if shown:
            topic = self._by_id.get(shown[-1].topic_id)
            if topic is not None:
                return topic
        return self._pick_and_log(today)

    def _pick_and_log(self, today: date) -> Topic:
        scores = format_scores(self.repo, self._by_id)
        topic = pick_topic(self.bank, self.repo.topic_log(), scores, today)
        self.repo.log_topic(today, topic.id, "shown")
        return topic

    def _view(self, today: date, topic: Topic) -> TodayView:
        completed = self.repo.completed_dates()
        return TodayView(
            date=today,
            topic=topic,
            last_focus=self.repo.last_focus_before(today),
            streak=compute_streak(completed, today),
            entry=len({d for d in completed if d < today}) + 1,
            sessions_today=self.repo.sessions_on(today),
        )
