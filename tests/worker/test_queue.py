import threading
import time

from diction_diary.models import SessionStatus
from diction_diary.worker.queue import Worker

S = SessionStatus


def wait_for(pred, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.02)
    return False


def test_worker_recovers_unfinished(repo, pipe, make_session):
    left = [make_session() for _ in range(3)]
    repo.set_status(left[0], S.TRANSCRIBING)
    repo.set_status(left[2], S.COACH_PENDING, "coach_exit")  # waits for a retry
    w = Worker(pipe)
    w.start()
    try:
        assert wait_for(lambda: repo.get_session(left[1]).status == S.DONE)
        assert wait_for(lambda: repo.get_session(left[0]).status == S.DONE)
        assert repo.get_session(left[2]).status == S.COACH_PENDING
    finally:
        w.stop()
    assert not w.is_alive()


def test_worker_recovers_analysing(repo, make_pipe, make_session):
    from diction_diary.coach.base import CoachError
    from diction_diary.coach.fake import FakeCoachProvider

    sid = make_session()
    make_pipe(coach=FakeCoachProvider([CoachError("exit")])).process(sid)
    repo.set_status(sid, S.ANALYSING)
    w = Worker(make_pipe())
    w.start()
    try:
        assert wait_for(lambda: repo.get_session(sid).status == S.DONE)
    finally:
        w.stop()


class SlowPipe:
    """Records overlap: process() must never run twice at once."""

    def __init__(self, repo):
        self.repo = repo
        self.active = 0
        self.max_active = 0
        self.done: list[int] = []
        self.lock = threading.Lock()

    def process(self, sid):
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        time.sleep(0.05)
        with self.lock:
            self.active -= 1
            self.done.append(sid)


def test_worker_runs_one_at_a_time_in_order(repo):
    p = SlowPipe(repo)
    w = Worker(p)
    w.start()
    try:
        for i in (1, 2, 3, 4):
            w.enqueue(i)
        assert wait_for(lambda: len(p.done) == 4)
    finally:
        w.stop()
    assert p.done == [1, 2, 3, 4] and p.max_active == 1


def test_worker_skips_duplicate_enqueues(repo):
    p = SlowPipe(repo)
    w = Worker(p)
    w.enqueue(7)
    w.enqueue(7)
    w.start()
    try:
        assert wait_for(lambda: p.done == [7])
        time.sleep(0.1)
        w.enqueue(7)  # once picked up, it may be queued again (a retry)
        assert wait_for(lambda: p.done == [7, 7])
    finally:
        w.stop()


def test_worker_survives_a_crashing_pipeline(repo):
    class Crash(SlowPipe):
        def process(self, sid):
            if sid == 1:
                raise RuntimeError("bug")
            super().process(sid)

    p = Crash(repo)
    w = Worker(p)
    w.start()
    try:
        w.enqueue(1)
        w.enqueue(2)
        assert wait_for(lambda: p.done == [2])
        assert w.is_alive()
    finally:
        w.stop()
