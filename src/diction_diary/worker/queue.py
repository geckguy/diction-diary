"""The background worker: one daemon thread, one session at a time."""

import logging
import queue
import threading

from diction_diary.models import SessionStatus

log = logging.getLogger(__name__)

# Left mid-pipeline when the app stopped; picked up again on start.
UNFINISHED = [
    SessionStatus.RECORDED,
    SessionStatus.TRANSCRIBING,
    SessionStatus.ANALYSING,
]


class Worker:
    def __init__(self, pipeline) -> None:
        self.pipeline = pipeline
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._waiting: set[int] = set()  # queued and not yet picked up
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the thread (once), after queueing every unfinished session."""
        with self._lock:
            if self._thread is not None:
                return
            self._thread = threading.Thread(
                target=self._loop, name="session-worker", daemon=True
            )
        for s in self.pipeline.repo.sessions_with_status(UNFINISHED):
            log.info("re-queueing unfinished session %d (%s)", s.id, s.status.value)
            self.enqueue(s.id)
        self._thread.start()

    def enqueue(self, session_id: int) -> None:
        with self._lock:
            if session_id in self._waiting:
                return
            self._waiting.add(session_id)
        self._queue.put(session_id)

    def stop(self, timeout: float | None = 10) -> None:
        self._queue.put(None)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout)

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _loop(self) -> None:
        while True:
            sid = self._queue.get()
            if sid is None:
                return
            with self._lock:
                self._waiting.discard(sid)
            try:
                self.pipeline.process(sid)
            except Exception:  # Pipeline.process should not raise; stay alive
                log.exception("worker: session %d raised", sid)
