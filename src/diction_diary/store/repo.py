"""Repository: every SQL statement the app runs (outside migrations) lives here."""

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime

from diction_diary.models import (
    Finding,
    Focus,
    Session,
    SessionStatus,
    TopicLogEntry,
    Transcript,
    Word,
)

_META_FIELDS = {"duration_s", "transcriber", "provider", "model", "audio_path"}


def _now() -> str:
    return datetime.now().astimezone().isoformat()


def _session(row: sqlite3.Row) -> Session:
    return Session(
        id=row["id"],
        date=date.fromisoformat(row["date"]),
        topic_id=row["topic_id"],
        attempt=row["attempt"],
        parent_session_id=row["parent_session_id"],
        audio_path=row["audio_path"],
        duration_s=row["duration_s"],
        status=SessionStatus(row["status"]),
        error=row["error"],
        transcriber=row["transcriber"],
        provider=row["provider"],
        model=row["model"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _gist(response_json: str) -> str:
    """The review's gist, or "" when the stored response is unparseable or has none."""
    try:
        data = json.loads(response_json)
    except ValueError:
        return ""
    gist = data.get("gist") if isinstance(data, dict) else None
    return gist if isinstance(gist, str) else ""


def _finding(r: sqlite3.Row) -> Finding:
    return Finding(
        kind=r["kind"],
        term=r["term"],
        start_idx=r["start_idx"],
        end_idx=r["end_idx"],
        source=r["source"],
        confidence=r["confidence"],
        verdict=r["verdict"],
        note=r["note"],
        id=r["id"],
    )


def _done_since(since: date | None, alias: str = "") -> tuple[str, list]:
    """A WHERE clause for done sessions dated on or after `since` (any when None)."""
    where = f" WHERE {alias}status = ?"
    params: list = [SessionStatus.DONE.value]
    if since is not None:
        where += f" AND {alias}date >= ?"
        params.append(since.isoformat())
    return where, params


class Repo:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        # Re-entrant so a transaction() can call the other methods; held for the
        # whole transaction, so other threads never see or join it half done.
        self._lock = threading.RLock()
        self._tx_depth = 0

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Run several writes as one: all commit at the end, or none on error.

        Nests (only the outermost block commits). Never hold one across slow
        work such as transcription or the coach: every other caller waits.
        """
        with self._lock:
            if self._tx_depth:
                self._tx_depth += 1
                try:
                    yield
                finally:
                    self._tx_depth -= 1
                return
            self._tx_depth = 1
            try:
                with self.conn:
                    yield
            finally:
                self._tx_depth = 0

    @contextmanager
    def _write(self) -> Iterator[None]:
        """One write: its own commit, or part of the enclosing transaction()."""
        with self._lock:
            if self._tx_depth:
                yield
            else:
                with self.conn:
                    yield

    # Topics

    def log_topic(self, d: date, topic_id: str, action: str) -> None:
        with self._write():
            self.conn.execute(
                "INSERT INTO topic_log (date, topic_id, action, at) VALUES (?, ?, ?, ?)",
                (d.isoformat(), topic_id, action, _now()),
            )

    def topic_log(self) -> list[TopicLogEntry]:
        """All entries ascending by `at`. `at` is stamped at insert, so id order is `at`
        order, and unlike comparing offset-bearing ISO text it survives DST changes."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT date, topic_id, action, at FROM topic_log ORDER BY id"
            ).fetchall()
        return [
            TopicLogEntry(
                date.fromisoformat(r["date"]),
                r["topic_id"],
                r["action"],
                datetime.fromisoformat(r["at"]),
            )
            for r in rows
        ]

    # Sessions

    def create_session(
        self,
        d: date,
        topic_id: str,
        attempt: int,
        parent_session_id: int | None,
        audio_path: str,
    ) -> int:
        with self._write():
            cur = self.conn.execute(
                "INSERT INTO sessions (date, topic_id, attempt, parent_session_id, audio_path,"
                " status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    d.isoformat(),
                    topic_id,
                    attempt,
                    parent_session_id,
                    audio_path,
                    SessionStatus.RECORDED.value,
                    _now(),
                ),
            )
            return cur.lastrowid

    def get_session(self, id: int) -> Session | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (id,)
            ).fetchone()
        return _session(row) if row else None

    def set_status(
        self, id: int, status: SessionStatus, error: str | None = None
    ) -> None:
        with self._write():
            self.conn.execute(
                "UPDATE sessions SET status = ?, error = ? WHERE id = ?",
                (SessionStatus(status).value, error, id),
            )

    def set_session_meta(self, id: int, **fields) -> None:
        unknown = set(fields) - _META_FIELDS
        if unknown:
            raise ValueError(f"not a session meta field: {sorted(unknown)}")
        if not fields:
            return
        # Column names come only from the _META_FIELDS whitelist checked above.
        assignments = ", ".join(f"{name} = ?" for name in fields)
        with self._write():
            self.conn.execute(
                f"UPDATE sessions SET {assignments} WHERE id = ?",
                (*fields.values(), id),
            )

    def sessions_with_status(self, statuses: list[SessionStatus]) -> list[Session]:
        if not statuses:
            return []
        marks = ", ".join("?" for _ in statuses)
        with self._lock:
            rows = self.conn.execute(
                f"SELECT * FROM sessions WHERE status IN ({marks}) ORDER BY id",
                [SessionStatus(s).value for s in statuses],
            ).fetchall()
        return [_session(r) for r in rows]

    def sessions_on(self, d: date) -> list[Session]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM sessions WHERE date = ? ORDER BY id", (d.isoformat(),)
            ).fetchall()
        return [_session(r) for r in rows]

    @staticmethod
    def _session_filter(
        since: date | None, until: date | None, status: SessionStatus | None
    ) -> tuple[str, list]:
        clauses, params = [], []
        if since is not None:
            clauses.append("date >= ?")
            params.append(since.isoformat())
        if until is not None:
            clauses.append("date <= ?")
            params.append(until.isoformat())
        if status is not None:
            clauses.append("status = ?")
            params.append(SessionStatus(status).value)
        return (" WHERE " + " AND ".join(clauses) if clauses else ""), params

    def list_sessions(
        self,
        since: date | None = None,
        until: date | None = None,
        status: SessionStatus | None = None,
    ) -> list[tuple[Session, dict[str, dict[str, float]]]]:
        """Sessions dated in [since, until] (either end open when None), with the
        given status, each with its metrics as {source: {name: value}}. By id."""
        where, params = self._session_filter(since, until, status)
        with self._lock:
            rows = self.conn.execute(
                f"SELECT * FROM sessions{where} ORDER BY id", params
            ).fetchall()
            metric_rows = self.conn.execute(
                "SELECT session_id, name, value, source FROM metrics"
                f" WHERE session_id IN (SELECT id FROM sessions{where})",
                params,
            ).fetchall()
        metrics: dict[int, dict[str, dict[str, float]]] = {}
        for r in metric_rows:
            by_source = metrics.setdefault(r["session_id"], {})
            by_source.setdefault(r["source"], {})[r["name"]] = r["value"]
        return [(_session(r), metrics.get(r["id"], {})) for r in rows]

    def has_sessions(self) -> bool:
        """True when any session exists, whatever its status."""
        with self._lock:
            row = self.conn.execute("SELECT 1 FROM sessions LIMIT 1").fetchone()
        return row is not None

    def completed_dates(self) -> list[date]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT DISTINCT date FROM sessions WHERE status = ? ORDER BY date",
                (SessionStatus.DONE.value,),
            ).fetchall()
        return [date.fromisoformat(r["date"]) for r in rows]

    # Transcripts

    def save_transcript(self, session_id: int, t: Transcript) -> None:
        words_json = json.dumps([asdict(w) for w in t.words])
        with self._write():
            self.conn.execute(
                "INSERT OR REPLACE INTO transcripts (session_id, text, words_json, language)"
                " VALUES (?, ?, ?, ?)",
                (session_id, t.text, words_json, t.language),
            )

    def get_transcript(self, session_id: int) -> Transcript | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT text, words_json, language FROM transcripts WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        words = [Word(**w) for w in json.loads(row["words_json"])]
        return Transcript(row["text"], words, row["language"])

    def done_transcript_words(self) -> list[tuple[int, date, list[Word]]]:
        """(session id, date, words) of every done session, by (date, id). One query."""
        where, params = _done_since(None, "s.")
        with self._lock:
            rows = self.conn.execute(
                "SELECT s.id, s.date, t.words_json FROM transcripts t"
                f" JOIN sessions s ON s.id = t.session_id{where} ORDER BY s.date, s.id",
                params,
            ).fetchall()
        return [
            (r[0], date.fromisoformat(r[1]), [Word(**w) for w in json.loads(r[2])])
            for r in rows
        ]

    # Findings

    def replace_findings(
        self, session_id: int, source: str, findings: list[Finding]
    ) -> list[int]:
        with self._write():
            self.conn.execute(
                "DELETE FROM findings WHERE session_id = ? AND source = ?",
                (session_id, source),
            )
            ids = []
            for f in findings:
                cur = self.conn.execute(
                    "INSERT INTO findings (session_id, source, kind, term, start_idx, end_idx,"
                    " confidence, verdict, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        session_id,
                        source,
                        f.kind,
                        f.term,
                        f.start_idx,
                        f.end_idx,
                        f.confidence,
                        f.verdict,
                        f.note,
                    ),
                )
                ids.append(cur.lastrowid)
            return ids

    def get_findings(self, session_id: int) -> list[Finding]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM findings WHERE session_id = ? ORDER BY id", (session_id,)
            ).fetchall()
        return [_finding(r) for r in rows]

    def done_findings(self, since: date | None) -> dict[int, list[Finding]]:
        """Findings of done sessions dated on or after `since` (all when None), by
        session id, each list in id order. One query."""
        where, params = _done_since(since)
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM findings"
                f" WHERE session_id IN (SELECT id FROM sessions{where}) ORDER BY id",
                params,
            ).fetchall()
        out: dict[int, list[Finding]] = {}
        for r in rows:
            out.setdefault(r["session_id"], []).append(_finding(r))
        return out

    def set_verdict(self, finding_id: int, verdict: str, note: str | None) -> None:
        with self._write():
            self.conn.execute(
                "UPDATE findings SET verdict = ?, note = ? WHERE id = ?",
                (verdict, note, finding_id),
            )

    # Metrics

    def replace_metrics(
        self, session_id: int, source: str, metrics: dict[str, float]
    ) -> None:
        with self._write():
            self.conn.execute(
                "DELETE FROM metrics WHERE session_id = ? AND source = ?",
                (session_id, source),
            )
            self.conn.executemany(
                "INSERT INTO metrics (session_id, name, value, source) VALUES (?, ?, ?, ?)",
                [
                    (session_id, name, float(value), source)
                    for name, value in metrics.items()
                ],
            )

    def get_metrics(self, session_id: int) -> dict[str, float]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT name, value FROM metrics WHERE session_id = ?", (session_id,)
            ).fetchall()
        return {r["name"]: r["value"] for r in rows}

    def metrics_by_source(self, session_id: int) -> dict[str, dict[str, float]]:
        """{source: {name: value}} for one session, e.g. {"python": {...}}."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT name, value, source FROM metrics WHERE session_id = ?"
                " ORDER BY source, name",
                (session_id,),
            ).fetchall()
        out: dict[str, dict[str, float]] = {}
        for r in rows:
            out.setdefault(r["source"], {})[r["name"]] = r["value"]
        return out

    def metric_rows(
        self, since: date | None
    ) -> list[tuple[int, date, str, str, float, str]]:
        """Metrics of done sessions dated on or after `since` (all when None)."""
        sql = (
            "SELECT s.id, s.date, s.topic_id, m.name, m.value, m.source"
            " FROM metrics m JOIN sessions s ON s.id = m.session_id WHERE s.status = ?"
        )
        params: list = [SessionStatus.DONE.value]
        if since is not None:
            sql += " AND s.date >= ?"
            params.append(since.isoformat())
        sql += " ORDER BY s.date, s.id, m.source, m.name"
        with self._lock:
            rows = self.conn.execute(sql, params).fetchall()
        return [(r[0], date.fromisoformat(r[1]), r[2], r[3], r[4], r[5]) for r in rows]

    # Reviews

    def save_review(
        self,
        session_id: int,
        response_json: str,
        focus_title: str,
        focus_instruction: str,
        focus_followed: str,
    ) -> None:
        with self._write():
            self.conn.execute(
                "INSERT OR REPLACE INTO reviews (session_id, response_json, focus_next_title,"
                " focus_next_instruction, focus_followed, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    session_id,
                    response_json,
                    focus_title,
                    focus_instruction,
                    focus_followed,
                    _now(),
                ),
            )

    def get_review_json(self, session_id: int) -> str | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT response_json FROM reviews WHERE session_id = ?", (session_id,)
            ).fetchone()
        return row["response_json"] if row else None

    def last_focus_before(self, d: date) -> Focus | None:
        """Focus set by the latest review whose session date is strictly before `d`."""
        with self._lock:
            row = self.conn.execute(
                "SELECT r.focus_next_title, r.focus_next_instruction, s.date"
                " FROM reviews r JOIN sessions s ON s.id = r.session_id"
                " WHERE s.date < ? ORDER BY s.date DESC, s.id DESC LIMIT 1",
                (d.isoformat(),),
            ).fetchone()
        if row is None:
            return None
        return Focus(row[0], row[1], date.fromisoformat(row[2]))

    def recent_review_summaries(self, n: int, before: date) -> list[dict]:
        """The n latest reviews with session date strictly before `before`, newest first.

        `gist` is read from the stored response_json; "" when absent.
        """
        with self._lock:
            rows = self.conn.execute(
                "SELECT s.date, s.topic_id, r.response_json, r.focus_next_title, r.focus_followed"
                " FROM reviews r JOIN sessions s ON s.id = r.session_id"
                " WHERE s.date < ? ORDER BY s.date DESC, s.id DESC LIMIT ?",
                (before.isoformat(), n),
            ).fetchall()
        return [
            {
                "date": date.fromisoformat(r[0]),
                "topic_id": r[1],
                "gist": _gist(r[2]),
                "focus_title": r[3],
                "focus_followed": r[4],
            }
            for r in rows
        ]

    def focus_followed_verdicts(self, until: date) -> list[str]:
        """focus_followed of every review of a done session dated on or before `until`."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT r.focus_followed FROM reviews r JOIN sessions s ON s.id = r.session_id"
                " WHERE s.status = ? AND s.date <= ? ORDER BY s.date, s.id",
                (SessionStatus.DONE.value, until.isoformat()),
            ).fetchall()
        return [r[0] for r in rows]

    def done_reviews(self) -> list[tuple[int, date, str, str, str]]:
        """(session id, date, focus title, focus instruction, focus_followed) of the
        review of every done session, by (date, id)."""
        where, params = _done_since(None, "s.")
        with self._lock:
            rows = self.conn.execute(
                "SELECT s.id, s.date, r.focus_next_title, r.focus_next_instruction,"
                " r.focus_followed FROM reviews r JOIN sessions s ON s.id = r.session_id"
                f"{where} ORDER BY s.date, s.id",
                params,
            ).fetchall()
        return [(r[0], date.fromisoformat(r[1]), r[2], r[3], r[4]) for r in rows]

    # Suggestions

    def save_suggestions(self, session_id: int, pairs: list[tuple[str, str]]) -> None:
        with self._write():
            self.conn.executemany(
                "INSERT INTO suggestions (session_id, original, suggested) VALUES (?, ?, ?)",
                [(session_id, original, suggested) for original, suggested in pairs],
            )

    def open_suggestions(self, before_session_id: int) -> list[tuple[int, str]]:
        """Suggestions made in sessions earlier than `before_session_id`, adopted or not."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT id, suggested FROM suggestions WHERE session_id < ? ORDER BY id",
                (before_session_id,),
            ).fetchall()
        return [(r[0], r[1]) for r in rows]

    def done_suggestions(self, since: date | None) -> list[dict]:
        """Suggestions made in done sessions dated on or after `since` (all when
        None), newest first: by session (date, id), then suggestion id, descending.
        `first_adopted_on` is the adopting session's date, or None."""
        where, params = _done_since(since, "s.")
        with self._lock:
            rows = self.conn.execute(
                "SELECT x.original, x.suggested, s.date, x.adopted_count, a.date"
                " FROM suggestions x JOIN sessions s ON s.id = x.session_id"
                " LEFT JOIN sessions a ON a.id = x.first_adopted_session_id"
                f"{where} ORDER BY s.date DESC, s.id DESC, x.id DESC",
                params,
            ).fetchall()
        return [
            {
                "original": r[0],
                "suggested": r[1],
                "suggested_on": date.fromisoformat(r[2]),
                "adopted_count": r[3],
                "first_adopted_on": date.fromisoformat(r[4]) if r[4] else None,
            }
            for r in rows
        ]

    def record_adoption(self, suggestion_id: int, session_id: int) -> None:
        with self._write():
            self.conn.execute(
                "UPDATE suggestions SET adopted_count = adopted_count + 1,"
                " first_adopted_session_id = COALESCE(first_adopted_session_id, ?)"
                " WHERE id = ?",
                (session_id, suggestion_id),
            )

    # Notebook

    def save_notebook_version(self, session_id: int | None, content: str) -> int:
        with self._write():
            cur = self.conn.execute(
                "INSERT INTO notebook_versions (session_id, content, created_at) VALUES (?, ?, ?)",
                (session_id, content, _now()),
            )
            return cur.lastrowid

    def latest_notebook(self) -> str | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT content FROM notebook_versions ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return row["content"] if row else None

    def notebook_versions(self) -> list[tuple[int, int | None, datetime]]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT id, session_id, created_at FROM notebook_versions ORDER BY id"
            ).fetchall()
        return [(r[0], r[1], datetime.fromisoformat(r[2])) for r in rows]

    def notebook_version(self, id: int) -> tuple[int, int | None, datetime, str] | None:
        """(id, session_id, created_at, content) of one version, or None."""
        with self._lock:
            row = self.conn.execute(
                "SELECT id, session_id, created_at, content FROM notebook_versions"
                " WHERE id = ?",
                (id,),
            ).fetchone()
        if row is None:
            return None
        return (row[0], row[1], datetime.fromisoformat(row[2]), row[3])

    # Settings

    def get_settings(self) -> dict[str, object]:
        with self._lock:
            rows = self.conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: json.loads(r["value"]) for r in rows}

    def put_settings(self, values: dict[str, object]) -> None:
        """Store every value in one commit, replacing any stored under the same key."""
        with self._write():
            self.conn.executemany(
                "INSERT INTO settings (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                [(k, json.dumps(v)) for k, v in values.items()],
            )
