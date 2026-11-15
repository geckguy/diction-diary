CREATE TABLE topic_log (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    topic_id TEXT NOT NULL,
    action TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX idx_topic_log_date ON topic_log(date);

CREATE TABLE sessions (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    topic_id TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    parent_session_id INTEGER REFERENCES sessions(id),
    audio_path TEXT NOT NULL,
    duration_s REAL,
    status TEXT NOT NULL,
    error TEXT,
    transcriber TEXT,
    provider TEXT,
    model TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_sessions_date ON sessions(date);

CREATE TABLE transcripts (
    session_id INTEGER PRIMARY KEY REFERENCES sessions(id),
    text TEXT NOT NULL,
    words_json TEXT NOT NULL,
    language TEXT NOT NULL
);

CREATE TABLE findings (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    source TEXT NOT NULL,
    kind TEXT NOT NULL,
    term TEXT NOT NULL,
    start_idx INTEGER NOT NULL,
    end_idx INTEGER NOT NULL,
    confidence TEXT,
    verdict TEXT,
    note TEXT
);
CREATE INDEX idx_findings_session ON findings(session_id);

CREATE TABLE metrics (
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    name TEXT NOT NULL,
    value REAL NOT NULL,
    source TEXT NOT NULL,
    PRIMARY KEY (session_id, source, name)
);
CREATE INDEX idx_metrics_session ON metrics(session_id);

CREATE TABLE reviews (
    session_id INTEGER PRIMARY KEY REFERENCES sessions(id),
    response_json TEXT NOT NULL,
    focus_next_title TEXT NOT NULL,
    focus_next_instruction TEXT NOT NULL,
    focus_followed TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE suggestions (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    original TEXT NOT NULL,
    suggested TEXT NOT NULL,
    adopted_count INTEGER NOT NULL DEFAULT 0,
    first_adopted_session_id INTEGER REFERENCES sessions(id)
);

CREATE TABLE notebook_versions (
    id INTEGER PRIMARY KEY,
    session_id INTEGER REFERENCES sessions(id),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
