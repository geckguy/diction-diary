"""One session through transcription, analysis and the coach (spec §4.6).

`process()` resumes from the session's stored status, so a restart or a retry
picks up where it stopped. Each stage's writes commit together; slow work
(ffmpeg, the model, the coach) runs outside any transaction.
"""

import logging
import tempfile
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from diction_diary.analysis.analyse import analyse
from diction_diary.analysis.lexicon import Lexicon, load_lexicon, normalize_token
from diction_diary.analysis.phrases import speech_words
from diction_diary.coach.base import CoachError, CoachProvider, ReviewRequest
from diction_diary.coach.sanitize import sanitize_review
from diction_diary.coach.schema import ReviewResponse
from diction_diary.config import Config
from diction_diary.memory.digest import build_digest
from diction_diary.memory.notebook import write_notebook_file
from diction_diary.memory.suggestions import update_adoption
from diction_diary.models import (
    RUBRIC_DIMENSIONS,
    AnalysisResult,
    Finding,
    Session,
    SessionStatus,
    Transcript,
)
from diction_diary.store.repo import Repo
from diction_diary.topics.bank import Topic
from diction_diary.transcribe.audio import (
    AudioError,
    probe_duration,
    remux_webm,
    to_wav,
)
from diction_diary.transcribe.base import Transcriber

log = logging.getLogger(__name__)

S = SessionStatus
MIN_SPEECH_WORDS = 5
FINDING_KINDS = frozenset(
    {"filler", "hedge", "repetition", "restart", "overused", "starter", "other"}
)


def real_word_count(transcript: Transcript, lex: Lexicon) -> int:
    """Speech words that are not certain fillers: `[UM] [UH] um` count as none."""
    return sum(
        (normalize_token(w.text),) not in lex.fillers_certain
        for w in speech_words(transcript.words, lex)
    )


def _kind(raw: str) -> str:
    kind = raw.strip().lower()
    return kind if kind in FINDING_KINDS else "other"


def llm_metrics(
    review: ReviewResponse, python: list[Finding], speaking_time_s: float
) -> dict[str, float]:
    """The six rubric scores, plus fillers per minute after the coach's verdicts:
    Python's fillers the coach did not reject, plus fillers the coach added."""
    verdicts = {v.finding_id: v.verdict for v in review.finding_verdicts}
    kept = sum(f.kind == "filler" and verdicts.get(f.id) != "rejected" for f in python)
    added = sum(_kind(a.kind) == "filler" for a in review.added_findings)
    minutes = speaking_time_s / 60
    metrics = {
        f"rubric_{d}": float(getattr(review.rubric, d)) for d in RUBRIC_DIMENSIONS
    }
    metrics["llm_fillers_confirmed_per_min"] = (
        (kept + added) / minutes if minutes > 0 else 0.0
    )
    return metrics


class Pipeline:
    def __init__(
        self,
        repo: Repo,
        transcriber: Transcriber,
        coach: CoachProvider,
        bank_by_id: dict[str, Topic],
        config: Config,
        clock: Callable[[], date],
        lex: Lexicon | None = None,
    ) -> None:
        self.repo = repo
        self.transcriber = transcriber
        self.coach = coach
        self.bank_by_id = bank_by_id
        self.config = config
        self.clock = clock
        self.lex = lex or load_lexicon()  # loaded once, not per session
        # Seconds per stage of the latest process() call: convert_s,
        # transcribe_s, analyse_s, coach_s (only the stages that ran).
        self.timings: dict[str, float] = {}

    def process(self, session_id: int) -> None:
        """Run the session's remaining stages. Never raises: errors become statuses.

        Sessions that are done, failed or coach_pending are left alone; a retry
        resets their status first.
        """
        self.timings = {}
        s = self.repo.get_session(session_id)
        if s is None:
            log.warning("session %d does not exist; nothing to process", session_id)
            return
        try:
            self._run(s)
        except Exception:
            log.exception("session %d failed with an internal error", session_id)
            self.repo.set_status(session_id, S.FAILED, "internal")

    def _run(self, s: Session) -> None:
        runnable = (S.RECORDED, S.TRANSCRIBING, S.ANALYSING)
        if s.status in runnable and self.repo.get_review_json(s.id) is not None:
            # The review and `done` commit together, so a stored review means the
            # session is done, whatever its status says now. Running it again
            # would double the suggestions, notebook versions, topic_log rows
            # and adoption counts, so restore `done` instead.
            log.warning(
                "session %d is %s but already has a review; restoring done",
                s.id,
                s.status.value,
            )
            self.repo.set_status(s.id, S.DONE)
            return
        if s.status in (S.RECORDED, S.TRANSCRIBING):
            stored = self._transcribe(s)
            if stored is None:
                return
        elif s.status == S.ANALYSING:
            transcript = self.repo.get_transcript(s.id)
            if transcript is None or s.duration_s is None:  # never got that far
                stored = self._transcribe(s)
                if stored is None:
                    return
            else:
                stored = (transcript, s.duration_s)
        else:
            log.info("session %d is %s; nothing to do", s.id, s.status.value)
            return
        self._analyse_and_review(s, *stored)

    def _timed(self, name: str, fn, *args):
        t0 = time.perf_counter()
        try:
            return fn(*args)
        finally:
            self.timings[name] = time.perf_counter() - t0

    # Stage 1

    def _transcribe(self, s: Session) -> tuple[Transcript, float] | None:
        """Transcript and duration, stored; None when the session ended failed."""
        self.repo.set_status(s.id, S.TRANSCRIBING)
        audio = Path(s.audio_path)
        try:
            # Waits for a load in progress, or starts one if none ever began.
            self.transcriber.ensure_model()
            with tempfile.TemporaryDirectory() as tmp:
                wav = Path(tmp) / "audio.wav"
                self._timed("convert_s", to_wav, audio, wav)
                self._remux(s.id, audio)
                # Probe the wav, not the upload: Chrome's MediaRecorder WebM
                # has no Duration element, so ffprobe reports N/A for it.
                duration = probe_duration(wav)
                transcript = self._timed(
                    "transcribe_s", self.transcriber.transcribe, wav
                )
        except Exception as e:  # AudioError, TranscriberError, or the model itself
            log.warning("session %d: transcription failed: %s", s.id, e, exc_info=True)
            self.repo.set_status(s.id, S.FAILED, "transcription")
            return None
        no_speech = real_word_count(transcript, self.lex) < MIN_SPEECH_WORDS
        with self.repo.transaction():
            self.repo.save_transcript(s.id, transcript)
            self.repo.set_session_meta(
                s.id, duration_s=duration, transcriber=self.transcriber.name
            )
            if no_speech:
                self.repo.set_status(s.id, S.FAILED, "no_speech")
            else:
                self.repo.set_status(s.id, S.ANALYSING)
        return None if no_speech else (transcript, duration)

    def _remux(self, session_id: int, audio: Path) -> None:
        """Make a webm seekable for playback (Decision 7). The wav is already
        made, so a failure only costs seeking: it is logged, never fatal."""
        try:
            remux_webm(audio)
        except (AudioError, OSError) as e:
            log.warning("session %d: remux for playback failed: %s", session_id, e)

    # Stages 2 and 3

    def _analyse_and_review(
        self, s: Session, transcript: Transcript, duration: float
    ) -> None:
        result = self._timed("analyse_s", analyse, transcript, duration, self.lex)
        with self.repo.transaction():
            self.repo.set_status(s.id, S.ANALYSING)
            ids = self.repo.replace_findings(s.id, "python", result.findings)
            self.repo.replace_metrics(s.id, "python", result.metrics)
        for f, fid in zip(result.findings, ids, strict=True):
            f.id = fid  # ids change on every run, so only this run's are valid

        req = self._request(s, transcript, result)
        try:
            raw = self._timed("coach_s", self.coach.review, req)
        except CoachError as e:
            log.warning("session %d: coach failed: %s", s.id, e)
            self.repo.set_status(s.id, S.COACH_PENDING, f"coach_{e.kind}")
            return
        review = sanitize_review(raw, set(ids), word_count=len(transcript.words))
        self._store_review(s, transcript, result, review)

    def _request(
        self, s: Session, transcript: Transcript, result: AnalysisResult
    ) -> ReviewRequest:
        topic = self.bank_by_id.get(s.topic_id)
        if topic is None:
            raise LookupError(f"topic {s.topic_id!r} is not in the bank")
        return ReviewRequest(
            session_date=s.date,
            attempt=s.attempt,
            topic=topic,
            transcript=transcript,
            analysis=result,
            notebook=self.repo.latest_notebook(),
            digest=build_digest(self.repo, s.date),
            recent=self.repo.recent_review_summaries(5, s.date),
            last_focus=self.repo.last_focus_before(s.date),
            previous_attempt=self._previous_attempt(s),
        )

    def _previous_attempt(self, s: Session) -> ReviewResponse | None:
        if s.attempt <= 1 or s.parent_session_id is None:
            return None
        raw = self.repo.get_review_json(s.parent_session_id)
        if raw is None:
            return None
        try:
            return ReviewResponse.model_validate_json(raw)
        except ValidationError:
            log.warning("session %d: parent review unreadable; ignored", s.id)
            return None

    def _store_review(
        self,
        s: Session,
        transcript: Transcript,
        result: AnalysisResult,
        review: ReviewResponse,
    ) -> None:
        """Everything the review produces, in one transaction ending in `done`.

        update_adoption counts, and suggestions and notebook versions are plain
        inserts, so all of it must happen exactly once: here, and only here.
        """
        added = [
            Finding(
                kind=_kind(a.kind),
                term=a.term,
                start_idx=a.start_idx,
                end_idx=a.end_idx,
                source="llm",
                verdict="added",
                note=a.note,
            )
            for a in review.added_findings
        ]
        speaking = result.metrics["speaking_time_s"]
        with self.repo.transaction():
            for v in review.finding_verdicts:  # sanitised: only this run's ids
                self.repo.set_verdict(v.finding_id, v.verdict, v.note)
            self.repo.replace_findings(s.id, "llm", added)
            self.repo.replace_metrics(
                s.id, "llm", llm_metrics(review, result.findings, speaking)
            )
            self.repo.save_review(
                s.id,
                review.model_dump_json(),
                review.focus_next.title,
                review.focus_next.instruction,
                review.focus_followed,
            )
            self.repo.save_suggestions(
                s.id, [(x.original, x.suggested) for x in review.suggestions]
            )
            self.repo.save_notebook_version(s.id, review.notebook)
            update_adoption(self.repo, s.id, transcript)
            self.repo.log_topic(s.date, s.topic_id, "done")
            self.repo.set_session_meta(
                s.id, provider=self.coach.name, model=self.coach.model
            )
            self.repo.set_status(s.id, S.DONE)
        # `done` is committed: nothing after this line may change the status.
        try:
            write_notebook_file(self.config.data_dir, review.notebook)
        except Exception:  # the database holds every version; the file is a mirror
            log.exception("session %d: could not write notebook.md", s.id)
