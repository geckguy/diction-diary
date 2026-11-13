# Diction Diary — Plan 1: Core (M0–M6) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Diction Diary core, covering the transcription spike, Robyn backend, topic bank and picker, transcription pipeline, deterministic analyser, Claude coach with memory, a skeleton Svelte frontend and the chosen visual design system. When it's done, a real recording goes in and a stored, structured coaching review comes out.

**Architecture:** A single-process Robyn server (Python, uv) exposes a JSON API and serves a SvelteKit SPA. An in-process worker thread runs each session through ffmpeg → `Transcriber` → `analyse()` → `CoachProvider` → memory, persisting everything to SQLite in `data/`. Transcriber and coach are swappable protocols. Tests use fakes, and live tests are opt-in.

**Tech Stack:** Python ≥3.12 (pinned to 3.13, the version M0 measured on), uv, Robyn, Pydantic v2, wordfreq, sqlite3 (stdlib), ffmpeg, CrisperWhisper 2.0 turbo via `crisperwhisper[transformers]` on PyTorch/MPS (the M0 decision; not MLX), Claude Code CLI (`claude -p`), pytest, ruff, httpx. Frontend: SvelteKit (Svelte 5, adapter-static), TypeScript, Vite, Tailwind CSS v4, Vitest, pnpm.

**Spec:** `docs/superpowers/specs/2026-11-09-diction-diary-design.md`. Executors read the spec section each task cites.

**Plan 2 (later):** the core screens (Today, Prep, Record, Processing, Feedback, Try again), `GET /api/sessions` (list), `GET/PUT /api/settings`, the stats API and page, the Playwright end-to-end test, the README and publishing. It is written after Task 16, once the design direction is chosen and this API exists.

## Global Constraints

- Python `>=3.12`; the primary platform is macOS on Apple Silicon.
- The Python package is `diction_diary` under `src/`, with tests under `tests/` and the frontend under `web/`.
- The server binds `127.0.0.1:8765` by default, and Robyn runs as **one process, one worker**.
- `data/` is gitignored. **User recordings are never committed.** Audio fixtures are synthetic (macOS `say` or ffmpeg `lavfi`).
- All "today" logic uses an injected `clock: Callable[[], date]` that returns the **local** date. Never use `datetime.utcnow()` or UTC dates for day boundaries.
- Session statuses are exactly: `recorded`, `transcribing`, `analysing`, `done`, `coach_pending`, `failed`.
- Formats are exactly: `opinion`, `story`, `explain`, `describe`, `argue`, `compare`, `hypothetical`.
- Domains are exactly: `philosophy`, `sports`, `technology`, `science`, `history`, `food`, `travel`, `arts_culture`, `music`, `business_economics`, `psychology`, `nature_environment`, `everyday_life`, `society`, `language`.
- Rubric dimensions are exactly: `clarity`, `structure`, `concision`, `vocabulary`, `confidence`, `fluency` (integers 1–5).
- Python metric names are exactly: `duration_s`, `speaking_time_s`, `word_count`, `wpm`, `pauses_gt_1s`, `pauses_gt_2s`, `longest_pause_s`, `time_to_first_word_s`, `fillers_certain_per_min`, `fillers_candidate_per_min`, `hedges_per_min`, `repetition_count`, `unique_words`, `mtld`, `uncommon_word_ratio`, `avg_sentence_words`.
- LLM metric names are exactly: `rubric_clarity`, `rubric_structure`, `rubric_concision`, `rubric_vocabulary`, `rubric_confidence`, `rubric_fluency`, `llm_fillers_confirmed_per_min`.
- **Transcript token conventions** (measured in M0, `spikes/transcription/RESULTS.md`). The transcriber writes fillers as the bracketed tokens `[UM]` and `[UH]`, non-speech events as `[breath]` and `[laughter]`, and cut-off words with a trailing hyphen (`th-`). It also writes sentence punctuation and capitals. Adapters pass these through unchanged. `[UM]`/`[UH]` normalise to the fillers `um`/`uh`. Every other fully bracketed token is **non-speech**: it stays in the stored transcript, but it is not a word, and the analyser treats it as silence.
- Finding spans (`start_idx`, `end_idx`) are always `Word.index` values into the stored transcript, never positions in a filtered list.
- Commit messages carry no attribution or co-author trailer lines. Nothing is pushed to GitHub without the user's explicit OK.
- `ruff check` and `ruff format --check` pass at the end of every task.

## Review Focus

1. **Silent or near-empty recording** (0–4 speech words transcribed; `[breath]` and other non-speech tokens don't count). `analyse()` returns zeros with no division errors, and the pipeline marks the session `failed` with `error="no_speech"` without calling the coach. This is pinned in Task 11 and Task 15.
2. **Real transcript punctuation, casing and bracketed tokens:** `"Um,"`, `"LIKE."`, curly apostrophes (`I’d like`), and the transcriber's own `[UM]`, `[UH]`, `[breath]`. Lexicon matching normalises these so that both flagging and exclusions still work, and a `[breath]` is never counted as a word or allowed to hide a pause. This is pinned in Tasks 10 and 11.
3. **Coach output that references things that don't exist:** finding ids that aren't in the request, or word spans past the end of the transcript. Bad entries are dropped or their spans nulled, and the review is still stored. This is pinned in Task 12.
4. **Topic bank exhausted** (every topic already shown). The picker falls back to the least-recently-shown topics instead of raising. This is pinned in Task 7.
5. **The local day boundary.** A session uploaded at 23:59 local belongs to that local date, and `/api/today` switches topic at local midnight, not UTC. This is pinned in Task 8.

## How this plan is executed (orchestration rules)

- **The main agent is the orchestrator only.** It dispatches each task to a fresh **implementer subagent** with: the task text, the Global Constraints, the Review Focus, and the cited spec sections. The orchestrator writes no product code.
- **After each task, a fresh reviewer subagent** checks (a) spec and plan compliance and (b) code quality, and runs the task's verification commands itself. Findings go back to an implementer, and the task loops until the reviewer approves. Only then is it checked off.
- **At the end of each milestone** (M0, M1, M2, M3, M4, M6; M5 = Task 16), run `superpowers:requesting-code-review` over the milestone's diff, then a manual run in the browser pane or CLI. Report to the user.
- **Parallel lanes.** These may run concurrently because they touch disjoint files:
  - **Lane A:** Tasks 2 → 3 → 4 → 6a → 7 → 8 → 9 → 12 → 13 → 14 → 15
  - **Lane B:** Task 6b (topic bank content) after Task 6a
  - **Lane C:** Tasks 10 → 11 (analyser) after Task 3
  - **Lane D:** Task 5 → Task 16 (frontend) after Task 4
- **Each parallel lane works in its own git worktree and branch** (`superpowers:using-git-worktrees`), cut from Lane A's tip at the lane's start. Disjoint files are not enough on their own: the lanes would still share one working tree, so Lane A's end-of-task `uv run pytest -v` and `ruff check .` would pick up another lane's half-written tests, and two agents would be committing through one index. Lanes merge back into Lane A's branch at these points, each after its own reviewer has approved:
  - **Lane B before Task 8** (the today API serves the real `topics.json`),
  - **Lane C before Task 14** (which consumes `normalize_token`),
  - **Lane D** at any milestone boundary.
- **Human gates:** Task 1 (the user records samples and confirms the transcriber choice; **done**) and Task 16 (the user picks the design direction).
- **Things only the user can do, to ask for before the task that needs them:**
  - **Before Task 5:** `pnpm` is not installed on the user's Mac (`node` v23 is). Ask the user to install it (`brew install pnpm` or `corepack enable pnpm`). Do not install global tools for them.
  - **Before Task 13:** the terminal `claude` CLI must be logged in. This is a separate login from the desktop app. A `claude -p` call made while this plan was reviewed (2026-11-13) returned `is_error: true` with "OAuth session expired and could not be refreshed". That call ran inside a sandboxed shell, which may be the cause, so the check in the user's own terminal is what counts. Ask the user to run `claude` once in a terminal and confirm `claude -p "hi"` answers.

## File Structure

```
pyproject.toml                    uv project, deps, ruff/pytest config, script entry
config.example.toml               documented defaults (copied to config.toml by `make setup`)
Makefile                          setup / dev / build / test / lint
spikes/transcription/             M0 throwaway: eval script + RESULTS.md (no audio committed)
src/diction_diary/
  __main__.py                     CLI: `serve` (default) [--dev-fakes], `process <audio>`
  config.py                       Config dataclass + load_config()
  models.py                       shared dataclasses/enums (Word, Transcript, Finding, …)
  app.py                          AppDeps + build_app() -> Robyn
  health.py                       check_health() -> HealthReport
  api/routes.py                   Robyn glue: request parsing → handlers → Response
  api/handlers.py                 pure handler functions (dict in, dict out)
  api/serialize.py                dataclass → JSON-safe dict helpers
  store/db.py                     connect(), migrate()
  store/migrations/001_init.sql
  store/repo.py                   Repo: all SQL lives here
  topics/topics.json              ~700 curated topics
  topics/bank.py                  Topic, DOMAINS, FORMATS, load_bank()
  topics/picker.py                pick_topic() + factor functions
  topics/today.py                 TodayService
  transcribe/base.py              Transcriber protocol
  transcribe/audio.py             to_wav(), probe_duration()
  transcribe/crisper_turbo.py     real adapter: CrisperWhisper 2.0 turbo (the Task 1 decision)
  transcribe/fake.py              FakeTranscriber
  analysis/lexicon.toml           filler/hedge/starter/stopword/exclusion lists
  analysis/lexicon.py             Lexicon, load_lexicon(), normalize_token()
  analysis/phrases.py             find_fillers_and_hedges()
  analysis/timing.py              timing_metrics()
  analysis/repetition.py          find_repetition()
  analysis/vocabulary.py          vocabulary_metrics(), mtld()
  analysis/structure.py           split_sentences(), structure_findings()
  analysis/analyse.py             analyse() -> AnalysisResult
  coach/schema.py                 Pydantic ReviewResponse + review_json_schema()
  coach/base.py                   CoachProvider protocol, CoachError, ReviewRequest
  coach/prompts/review.md         system/coaching prompt incl. rubric anchors
  coach/prompt.py                 render_prompt()
  coach/sanitize.py               sanitize_review()
  coach/claude_code.py            ClaudeCodeProvider
  coach/fake.py                   FakeCoachProvider
  memory/digest.py                TrendDigest, build_digest()
  memory/notebook.py              save_notebook()
  memory/suggestions.py           stem(), update_adoption()
  worker/pipeline.py              Pipeline.process()
  worker/queue.py                 Worker thread
tests/                            mirrors src/ layout; tests/integration/ for live server
tests/fixtures/transcripts/*.json hand-labelled analyser fixtures
tests/fixtures/audio/*.wav        synthetic audio only
web/                              SvelteKit app (Task 5), design system (Task 16)
docs/design-system.md             chosen direction, codified (Task 16)
```

---

## M0 — Transcription spike

### Task 1: Validate verbatim transcription on the user's voice

**Files:**
- Create: `spikes/transcription/eval.py`, `spikes/transcription/README.md`, `spikes/transcription/RESULTS.md`
- Audio lives in `spikes/transcription/samples/`. Add it to `.gitignore`; it is never committed.

**Interfaces:**
- Produces: a decision recorded in `RESULTS.md`, covering the chosen candidate, its install command, its load and transcribe calls, the format of its word-timestamp output, and the measured speed. Task 9 implements exactly that candidate.

This is throwaway code. It is not held to TDD and does not ship.

> **Status: done (2026-11-10), on branch `m0-transcription-spike`.** The user confirmed **candidate D, CrisperWhisper 2.0 turbo** (`nyralabs/CrisperWhisper2.0_turbo` via `crisperwhisper[transformers]` 2.0.4 on MPS). D was not one of the three candidates listed below; it was added during the spike, along with a wider variant sweep. Two samples were recorded instead of 3–4. What the rest of this plan takes from `RESULTS.md`:
> - **Latency is the cost of D.** RTF 0.20, so a 2-minute recording takes about 25 s to transcribe, leaving about 60 s for the coach inside the 90 s target. The model must be loaded at startup, not on the first recording (Task 9), and the end-to-end time is checked in Task 15.
> - **The token conventions** now in Global Constraints (Tasks 10 and 11 handle them).
> - **`transformers` must be pinned to 4.57.6** (Task 9).
> - **The fallback** is candidate B, then C.

- [x] **Step 1: Ask the user (via the orchestrator) to record 3–4 samples of 60–90 s each,** speaking naturally on any topic. Then have them hand-count "um/uh/er/hmm" in each. Recording command:
  `ffmpeg -f avfoundation -i ":0" -t 90 -ac 1 spikes/transcription/samples/s1.wav`. QuickTime works too.
- [x] **Step 2: Write `eval.py`** to run each candidate on each sample. For each, it prints the transcript, the certain-filler count found, the word count, whether the word timestamps are strictly non-decreasing with `end >= start`, and the real-time factor (processing seconds / audio seconds). The candidates are:
  - **A:** `nyrahealth/CrisperWhisper` via Hugging Face transformers on MPS. Follow its model card for word timestamps.
  - **B:** the CrisperWhisper MLX conversion (`amal-david/CrisperWhisper2.0_small-MLX`), following its card.
  - **C:** `mlx-whisper` with `mlx-community/whisper-large-v3-turbo`, `word_timestamps=True`, and `initial_prompt="Umm, let me think, like, hmm... uh, so, you know, I mean—"`.
- [x] **Step 3: Run it.** Command: `uv run --with <candidate deps> python spikes/transcription/eval.py spikes/transcription/samples/*.wav`. The expected output is one results table per candidate.
- [x] **Step 4: Write `RESULTS.md`.** Include a table of filler recall vs. the hand counts, timestamp sanity, RTF and model size. Pick the candidate with the best filler recall that also has RTF ≤ 0.5 and sane timestamps. Recall ≥ 80% is the bar. If none reaches it, record that, pick the best, and flag it to the user.
- [x] **Step 5: Human gate.** The orchestrator shows the user the table and the recommendation. The user confirms the choice.
- [x] **Step 6: Commit** `spikes/transcription/{eval.py,README.md,RESULTS.md}` and `.gitignore` with the message `spike: evaluate verbatim transcribers`.

---

## M1 — Skeleton

### Task 2: Python project, config and shared models

**Files:**
- Create: `pyproject.toml`, `.python-version` (containing `3.13`), `config.example.toml`, `src/diction_diary/__init__.py`, `src/diction_diary/config.py`, `src/diction_diary/models.py`
- Test: `tests/test_config.py`, `tests/test_models.py`
- Modify: `.gitignore` (add `config.toml`, `web/build/`, `.pytest_cache/`, `.ruff_cache/`)

**Interfaces:**
- Produces: `Config` (frozen dataclass) and `load_config(path: Path | None) -> Config`. `ConfigError(Exception)`.
- Produces in `models.py`:
  - `SessionStatus(StrEnum)`: the six statuses from Global Constraints
  - `Word(index: int, text: str, start: float, end: float, confidence: float | None)`
  - `Transcript(text: str, words: list[Word], language: str)`
  - `Finding(kind: str, term: str, start_idx: int, end_idx: int, source: str, confidence: str | None = None, verdict: str | None = None, note: str | None = None, id: int | None = None)`
    - `kind ∈ {filler, hedge, repetition, restart, overused, starter, other}`
    - `source ∈ {python, llm}`
    - `confidence ∈ {high, candidate, None}`
    - `verdict ∈ {confirmed, rejected, added, None}`
    - `end_idx` is inclusive.
  - `AnalysisResult(metrics: dict[str, float], findings: list[Finding])`
  - `Session(id, date: date, topic_id: str, attempt: int, parent_session_id: int | None, audio_path: str, duration_s: float | None, status: SessionStatus, error: str | None, transcriber: str | None, provider: str | None, model: str | None, created_at: datetime)`
  - `TopicLogEntry(date: date, topic_id: str, action: str, at: datetime)`, with `action ∈ {shown, skipped, done}`
  - `Focus(title: str, instruction: str, from_date: date)`
  - `ModelStatus(state: Literal["missing","downloading","loading","ready","error"], progress: float | None = None)`. It lives here, not in `transcribe/`, because the health check (Task 4) reports it before any transcriber exists (Task 9).

- [ ] **Step 1: Write the failing tests.**

```python
def test_defaults_when_no_file():
    c = load_config(None)
    assert (c.host, c.port) == ("127.0.0.1", 8765)
    assert (c.data_dir, c.web_dir) == (Path("data"), Path("web/build"))
    assert (c.transcriber, c.provider, c.model) == ("crisper_turbo", "claude_code", "opus")
    assert (c.prep_seconds, c.min_record_seconds, c.target_record_seconds,
            c.max_record_seconds, c.short_warning_seconds, c.coach_timeout_seconds) == (300, 60, 120, 180, 20, 180)

def test_file_overrides(tmp_path):
    p = tmp_path / "config.toml"; p.write_text('port = 9000\nmodel = "sonnet"\n')
    c = load_config(p)
    assert c.port == 9000 and c.model == "sonnet" and c.host == "127.0.0.1"

def test_unknown_key_rejected(tmp_path):
    p = tmp_path / "config.toml"; p.write_text('colour = "red"\n')
    with pytest.raises(ConfigError, match="colour"):
        load_config(p)

def test_session_status_values():
    assert [s.value for s in SessionStatus] == ["recorded","transcribing","analysing","done","coach_pending","failed"]
```

- [ ] **Step 2: Run** `uv run pytest tests/test_config.py tests/test_models.py -v`. Expected: it fails at import.
- [ ] **Step 3: Implement.** In `pyproject.toml`: the script entry is `diction-diary = "diction_diary.__main__:main"`, the deps are `robyn`, `pydantic>=2`, `wordfreq`, and the dev deps are `pytest`, `ruff`, `httpx`. Register the pytest marker `live` (deselected by default via `addopts = "-m 'not live'"`). `load_config` uses `tomllib`. `config.example.toml` lists every key with its default and a one-line comment. `.python-version` pins 3.13 because that is what the M0 spike ran the speech model on; without it uv picks the newest Python on the machine, and the pinned `transformers` (Task 9) has only been proven on 3.13. `web_dir` is the built SPA that Task 4 serves; it is a config key so that tests can point the server at a stub directory.
- [ ] **Step 4: Run** `uv run pytest -v && uv run ruff check . && uv run ruff format --check .`. Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: project skeleton, config and shared models`.

### Task 3: SQLite store, migrations and repository

**Files:**
- Create: `src/diction_diary/store/db.py`, `src/diction_diary/store/migrations/001_init.sql`, `src/diction_diary/store/repo.py`
- Test: `tests/store/test_db.py`, `tests/store/test_repo.py`

**Interfaces:**
- Consumes: `models.py` (Task 2).
- Produces:
  - `connect(path: Path) -> sqlite3.Connection`: WAL mode, `foreign_keys=ON`, `row_factory=sqlite3.Row`, `check_same_thread=False`.
  - `migrate(conn) -> int`: applies numbered `.sql` files not yet in a `schema_migrations` table, returns the version reached.
  - `Repo(conn)`, with all methods guarded by one `threading.Lock`:
    - **Topics:** `log_topic(d: date, topic_id: str, action: str) -> None`, `topic_log() -> list[TopicLogEntry]` (ascending by `at`)
    - **Sessions:** `create_session(d: date, topic_id: str, attempt: int, parent_session_id: int | None, audio_path: str) -> int`, `get_session(id) -> Session | None`, `set_status(id, status: SessionStatus, error: str | None = None) -> None`, `set_session_meta(id, **fields) -> None` (only `duration_s`, `transcriber`, `provider`, `model`, `audio_path`), `sessions_with_status(statuses: list[SessionStatus]) -> list[Session]`, `sessions_on(d: date) -> list[Session]`, `completed_dates() -> list[date]` (distinct dates with a `done` session, ascending)
    - **Transcripts:** `save_transcript(session_id, t: Transcript)`, `get_transcript(session_id) -> Transcript | None`
    - **Findings:** `replace_findings(session_id, source: str, findings: list[Finding]) -> list[int]` (deletes that session+source first), `get_findings(session_id) -> list[Finding]`, `set_verdict(finding_id: int, verdict: str, note: str | None) -> None`
    - **Metrics:** `replace_metrics(session_id, source: str, metrics: dict[str, float])`, `get_metrics(session_id) -> dict[str, float]`, `metric_rows(since: date | None) -> list[tuple[int, date, str, str, float, str]]` (session_id, date, topic_id, name, value, source), done sessions only
    - **Reviews:** `save_review(session_id, response_json: str, focus_title: str, focus_instruction: str, focus_followed: str)`, `get_review_json(session_id) -> str | None`, `last_focus_before(d: date) -> Focus | None`, `recent_review_summaries(n: int, before: date) -> list[dict]` (keys: `date`, `topic_id`, `gist`, `focus_title`, `focus_followed`)
    - **Suggestions:** `save_suggestions(session_id, pairs: list[tuple[str, str]])`, `open_suggestions(before_session_id: int) -> list[tuple[int, str]]` (id, suggested), `record_adoption(suggestion_id, session_id)` (increments `adopted_count`, sets `first_adopted_session_id` if null)
    - **Notebook:** `save_notebook_version(session_id: int | None, content: str) -> int`, `latest_notebook() -> str | None`, `notebook_versions() -> list[tuple[int, int | None, datetime]]`

- [ ] **Step 1: Write the failing tests.**

```python
def test_migrate_from_empty_creates_all_tables(tmp_path):
    conn = connect(tmp_path / "d.db")
    assert migrate(conn) == 1
    names = {r[0] for r in conn.execute("select name from sqlite_master where type='table'")}
    assert {"topic_log","sessions","transcripts","findings","metrics","reviews",
            "suggestions","notebook_versions","schema_migrations"} <= names

def test_migrate_is_idempotent(tmp_path):
    conn = connect(tmp_path / "d.db"); migrate(conn)
    assert migrate(conn) == 1

def test_transcript_round_trip(repo):
    sid = repo.create_session(date(2026,11,9), "t0001", 1, None, "a.webm")
    t = Transcript("um hi", [Word(0,"um",0.0,0.2,0.9), Word(1,"hi",0.5,0.7,None)], "en")
    repo.save_transcript(sid, t)
    assert repo.get_transcript(sid) == t

def test_replace_findings_only_touches_that_source(repo):
    sid = repo.create_session(date(2026,11,9), "t0001", 1, None, "a.webm")
    repo.replace_findings(sid, "python", [Finding("filler","um",0,0,"python","high")])
    repo.replace_findings(sid, "llm", [Finding("filler","like",3,3,"llm",verdict="added")])
    repo.replace_findings(sid, "python", [])
    assert [f.term for f in repo.get_findings(sid)] == ["like"]

def test_last_focus_before_picks_latest_earlier_review(repo): ...
    # two reviews on 11-07 and 11-08; last_focus_before(11-09) -> the 11-08 focus with from_date 11-08;
    # last_focus_before(11-08) -> the 11-07 focus

def test_record_adoption_sets_first_once(repo): ...
    # record twice from sessions 5 then 6 -> adopted_count 2, first_adopted_session_id 5

def test_completed_dates_only_done(repo): ...
    # sessions done on 11-07, failed on 11-08, done twice on 11-09 -> [11-07, 11-09]
```

The `repo` fixture lives in `tests/conftest.py` and uses a migrated tmp database. Fill in the three `...` tests with exactly the assertions in their comments.

- [ ] **Step 2: Run** `uv run pytest tests/store -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** The schema follows spec §6, and `words_json` and `response_json` are TEXT columns. Indexes: `metrics(session_id)`, `findings(session_id)`, `sessions(date)`, `topic_log(date)`.
- [ ] **Step 4: Run** `uv run pytest tests/store -v`. Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: sqlite store with migrations and repository`.

### Task 4: Robyn app, health check, SPA serving and dev-fakes mode

This task also retires the main Robyn risk (spec §14) by proving that multipart upload, a background thread, static serving and the SPA fallback all work.

**Files:**
- Create: `src/diction_diary/__main__.py`, `src/diction_diary/app.py`, `src/diction_diary/health.py`, `src/diction_diary/api/routes.py`, `src/diction_diary/api/handlers.py`, `src/diction_diary/api/serialize.py`
- Test: `tests/test_health.py`, `tests/integration/conftest.py`, `tests/integration/test_server.py`

**Interfaces:**
- Consumes: `Config`, `connect`, `migrate`, `Repo`.
- Produces:
  - `HealthCheck(name: str, ok: bool, detail: str, fix: str | None)`, `HealthReport(ok: bool, checks: list[HealthCheck])`
  - `check_health(config: Config, transcriber_status: Callable[[], ModelStatus], *, which=shutil.which, run=subprocess.run, deep: bool = False) -> HealthReport`. The check names are exactly `ffmpeg`, `claude_installed`, `claude_login` (only when `deep`), `transcriber_model`, `data_dir`.
    - `transcriber_model` is ok when the state is `ready` or `loading`. Loading takes about half a minute at every start and must not block recording, because the worker simply waits for it. Its `detail` is the state, with the percentage while downloading (`downloading 42%`). `missing`, `downloading` and `error` are not ok.
    - Until Task 9 adds a real transcriber, `serve` without `--dev-fakes` passes `lambda: ModelStatus("missing")`, so the M1 health panel honestly shows one failing check. `--dev-fakes` passes `ready`.
  - `AppDeps` dataclass (config, repo, clock, plus fields later tasks add with defaults of `None`), and `build_app(deps: AppDeps) -> Robyn`.
  - `api/serialize.py`: `to_json(obj) -> Any`. It converts dataclasses, dates (ISO), enums (value) and Paths.
  - CLI: `diction-diary [serve] [--config PATH] [--dev-fakes]`. `--dev-fakes` wires the fake transcriber and coach (Tasks 9 and 12; until those exist, it registers only the debug routes) and registers `/api/_debug/*` routes. Those routes are **never** registered without the flag.

- [ ] **Step 1: Write failing unit tests for `check_health`** using fake `which`/`run`:

```python
READY = ModelStatus("ready")

def test_missing_ffmpeg_gives_fix(tmp_path):
    r = check_health(cfg(tmp_path), lambda: READY, which=lambda n: None if n == "ffmpeg" else f"/bin/{n}")
    ff = next(c for c in r.checks if c.name == "ffmpeg")
    assert not ff.ok and "brew install ffmpeg" in ff.fix and r.ok is False

def test_claude_login_only_checked_when_deep(tmp_path):
    r = check_health(cfg(tmp_path), lambda: READY, which=lambda n: f"/bin/{n}")
    assert "claude_login" not in [c.name for c in r.checks]

def test_claude_login_failure_fix_text(tmp_path):
    run = lambda *a, **k: CompletedProcess(a, 1, stdout='{"is_error": true}', stderr="")
    r = check_health(cfg(tmp_path), lambda: READY, which=lambda n: f"/bin/{n}", run=run, deep=True)
    login = next(c for c in r.checks if c.name == "claude_login")
    assert not login.ok and "Run `claude` once in a terminal to log in" in login.fix

def test_transcriber_model_states(tmp_path):
    def check(status):
        r = check_health(cfg(tmp_path), lambda: status, which=lambda n: f"/bin/{n}")
        return next(c for c in r.checks if c.name == "transcriber_model")
    assert check(ModelStatus("loading")).ok and check(ModelStatus("ready")).ok
    dl = check(ModelStatus("downloading", 0.42))
    assert not dl.ok and "42%" in dl.detail
    assert not check(ModelStatus("missing")).ok
```

The deep login probe runs `claude -p "Reply with the single word OK." --model haiku --output-format json` with a 30 s timeout. It is ok when the exit code is 0 and the parsed JSON has no `is_error: true`.

- [ ] **Step 2: Write failing integration tests.** In `tests/integration/conftest.py`, the `live_server` fixture writes a tmp `config.toml` (tmp data dir, a free port, and `web_dir` pointing at a tmp directory holding a stub `index.html` that contains `DD-INDEX`), starts `uv run diction-diary serve --config … --dev-fakes` as a subprocess, waits for `/api/health` to respond (with a 20 s cap), yields the base URL, then terminates the subprocess.

```python
def test_health_endpoint(live_server):
    r = httpx.get(f"{live_server}/api/health")
    assert r.status_code == 200 and {c["name"] for c in r.json()["checks"]} >= {"ffmpeg","data_dir"}

def test_multipart_upload_reaches_handler(live_server):
    r = httpx.post(f"{live_server}/api/_debug/upload-size",
                   files={"audio": ("a.webm", b"x" * 300_000, "audio/webm")}, data={"topic_id": "t0001"})
    assert r.json() == {"bytes": 300_000, "topic_id": "t0001"}

def test_background_thread_runs(live_server):
    assert httpx.get(f"{live_server}/api/_debug/worker-alive").json() == {"alive": True}

def test_spa_index_and_deep_link_fallback(live_server):
    # the fixture's web_dir is a tmp stub; the test never reads or writes the repo's web/build
    assert "DD-INDEX" in httpx.get(f"{live_server}/").text
    assert "DD-INDEX" in httpx.get(f"{live_server}/stats").text
    assert httpx.get(f"{live_server}/api/nope").status_code == 404
```

- [ ] **Step 3: Run** `uv run pytest tests/test_health.py tests/integration -v`. Expected: FAIL.
- [ ] **Step 4: Implement.** Check the current Robyn docs for: the request API (files, form data, path and query params), `startup_handler`, static directory serving, and how to force a single process and worker. A catch-all GET for non-`/api` paths returns `index.html` from `config.web_dir`. The background thread is started from the startup handler. `/api/health?deep=1` triggers the deep check. Handlers stay pure in `handlers.py`, and `routes.py` only adapts the Robyn request and response. **If any of these four capabilities can't be made to work in Robyn,** stop and report to the orchestrator. It escalates to the user with FastAPI as the fallback (spec §14).
- [ ] **Step 5: Run** `uv run pytest -v`. Expected: PASS.
- [ ] **Step 6: Commit** with the message `feat: robyn app with health, spa serving and dev-fakes mode`.

### Task 5: SvelteKit skeleton, health panel and Makefile

**Files:**
- Create: `web/` (SvelteKit + TypeScript via `pnpm create svelte`/`sv create`, adapter-static with `fallback: "index.html"`, `ssr = false`, `prerender = false`), `web/vite.config.ts` (proxy `/api` → `http://127.0.0.1:8765`), Tailwind v4, Vitest + `@testing-library/svelte` + `@testing-library/jest-dom` (the tests below use `toBeInTheDocument`), Prettier
- **Prerequisite:** `pnpm --version` must work. It did not on the user's Mac when this plan was reviewed; see the orchestration rules. Scaffold non-interactively (check `sv create --help` for the template, types, add-on and install flags), because an implementer subagent cannot answer prompts.
- Create: `web/src/lib/api.ts`, `web/src/lib/components/HealthPanel.svelte`, `web/src/routes/+page.svelte`, `Makefile`
- Test: `web/src/lib/api.test.ts`, `web/src/lib/components/HealthPanel.test.ts`

**Interfaces:**
- Consumes: `GET /api/health` → `{ok: boolean, checks: {name, ok, detail, fix}[]}`.
- Produces:
  - `api.ts`: `type HealthReport`, `getHealth(deep?: boolean): Promise<HealthReport>`, `class ApiError(status, message)`. Plan 2 extends this file with the remaining endpoints.
  - `Makefile` targets: `setup` (uv sync, pnpm install, copy `config.example.toml` → `config.toml` if missing), `dev` (server and Vite together; Ctrl-C stops both), `build` (pnpm build → `web/build`), `test` (pytest + vitest), `lint` (ruff + svelte-check + prettier --check).

- [ ] **Step 1: Write failing tests.**

```ts
test('getHealth throws ApiError on non-2xx', async () => {
  globalThis.fetch = vi.fn().mockResolvedValue(new Response('boom', { status: 500 }));
  await expect(getHealth()).rejects.toMatchObject({ status: 500 });
});
test('HealthPanel shows fix text for failing checks only', () => {
  render(HealthPanel, { report: { ok: false, checks: [
    { name: 'ffmpeg', ok: false, detail: 'not found', fix: 'brew install ffmpeg' },
    { name: 'data_dir', ok: true, detail: 'writable', fix: null } ] } });
  expect(screen.getByText('brew install ffmpeg')).toBeInTheDocument();
  expect(screen.queryByText('writable')).toBeNull();   // passing checks collapse to a single "All good" line
});
```

- [ ] **Step 2: Run** `cd web && pnpm vitest run`. Expected: FAIL.
- [ ] **Step 3: Implement.** The page at `/` renders `HealthPanel` with the live report. Styling is minimal and unstyled; Task 16 sets the look.
- [ ] **Step 4: Verify.** `make test` passes. `make build && uv run diction-diary serve` then shows the health panel at `http://127.0.0.1:8765/` in the browser pane.
- [ ] **Step 5: Commit** with the message `feat: sveltekit skeleton with health panel and makefile`.

**M1 milestone review:** code review of Tasks 2–5, plus a manual check of `make dev` in the browser pane.

---

## M2 — Topics

### Task 6a: Topic bank loader (Lane A)

The loader is split from the content because Tasks 7 and 8 import `Topic`, `DOMAINS`, `FORMATS` and `load_bank` from it. Writing 700 topics is the slow part and must not hold them up.

**Files:**
- Create: `src/diction_diary/topics/bank.py`, `tests/topics/conftest.py`
- Test: `tests/topics/test_bank_loader.py`

**Interfaces:**
- Produces:
  - `Topic(id: str, prompt: str, domain: str, format: str, familiarity: str, primer: str | None)`
  - `DOMAINS: tuple[str, ...]`, `FORMATS: tuple[str, ...]` (exactly as in Global Constraints)
  - `load_bank(path: Path | None = None) -> list[Topic]`, which raises `ValueError` naming the offending id on any invalid entry. With `None` it reads the packaged `topics/topics.json`.
  - In `tests/topics/conftest.py`: `synthetic_bank() -> list[Topic]`, 420 topics covering every domain × format, 4 each (2 `known`, 2 `new` with a primer), with ids `t0001`… The picker and TodayService unit tests (Tasks 7 and 8) use this bank, never the real file, so they don't depend on Task 6b and don't change when the content does.

- [ ] **Step 1: Write failing tests,** each loading a small JSON file written to `tmp_path`.

```python
def test_loads_valid_entries(tmp_path): ...       # one known, one new with a primer → two Topics with every field intact
def test_rejects_unknown_domain(tmp_path): ...    # domain "cooking" → ValueError that names the entry's id
def test_rejects_unknown_format(tmp_path): ...
def test_new_requires_primer(tmp_path): ...       # familiarity "new", primer null → ValueError
def test_known_forbids_primer(tmp_path): ...
def test_rejects_duplicate_ids(tmp_path): ...
def test_synthetic_bank_shape():
    b = synthetic_bank()
    assert len(b) == 420 and {t.domain for t in b} == set(DOMAINS) and {t.format for t in b} == set(FORMATS)
```

- [ ] **Step 2: Run** `uv run pytest tests/topics/test_bank_loader.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: topic bank loader`.

### Task 6b: Curated topic bank content (Lane B, runs in parallel)

**Files:**
- Create: `src/diction_diary/topics/topics.json`
- Test: `tests/topics/test_bank.py`

**Interfaces:**
- Consumes: `load_bank`, `DOMAINS`, `FORMATS` (Task 6a).
- Produces: the packaged `topics.json`. This lane merges into Lane A before Task 8.

- [ ] **Step 1: Write failing tests against the real `topics.json`.**

```python
B = load_bank()
def test_size():            assert 680 <= len(B) <= 720
def test_ids():             assert all(re.fullmatch(r"t\d{4}", t.id) for t in B) and len({t.id for t in B}) == len(B)
def test_enums():           assert {t.domain for t in B} == set(DOMAINS) and {t.format for t in B} == set(FORMATS)
def test_domain_balance():  assert min(Counter(t.domain for t in B).values()) >= 40
def test_format_balance():  assert min(Counter(t.format for t in B).values()) >= 80
def test_familiarity_mix(): assert 0.35 <= sum(t.familiarity == "new" for t in B) / len(B) <= 0.50
def test_primers():
    for t in B:
        if t.familiarity == "new": assert t.primer and len(t.primer) <= 300 and t.primer.count(".") <= 3
        else: assert t.primer is None
def test_no_duplicates():
    norm = [re.sub(r"\W+", " ", t.prompt.lower()).strip() for t in B]
    assert len(set(norm)) == len(norm)
def test_no_near_duplicates():   # token-set Jaccard > 0.7 between any two prompts
    ...
def test_not_data_science_heavy():
    kw = ("machine learning", "data science", "neural network", "statistics", "algorithm", "dataset")
    assert sum(any(k in t.prompt.lower() for k in kw) for t in B) <= len(B) * 0.02
```

- [ ] **Step 2: Run** `uv run pytest tests/topics/test_bank.py -v`. Expected: FAIL (no file).
- [ ] **Step 3: Write `topics.json`** in batches, about 47 topics per domain, spread across all 7 formats, roughly 40% `new`. Prompts are one sentence and specific, inviting a 1–2 minute answer. `argue` prompts name the side ("Argue that…"). `story` prompts ask for a personal or imagined narrative. `explain` prompts can be answered without notes. Avoid clichés such as social-media-good-or-bad, AI ethics in general, and "describe your favourite X" repeated across domains.
- [ ] **Step 4: Run** the tests. Expected: PASS. Then print 30 random topics for the reviewer to judge quality.
- [ ] **Step 5: Commit** with the message `feat: curated topic bank`.

### Task 7: Topic picker

**Files:**
- Create: `src/diction_diary/topics/picker.py`
- Test: `tests/topics/test_picker.py`

**Interfaces:**
- Consumes: `Topic`, `TopicLogEntry`.
- Produces:
  - `FormatScore(mean: float, n: int)`
  - `balance_factor(t: Topic, recent: list[Topic]) -> float`
  - `weakness_factor(fmt: str, scores: dict[str, FormatScore]) -> float`
  - `avoidance_factor(domain: str, history: list[TopicLogEntry], bank_by_id: dict[str, Topic]) -> float`
  - `pick_topic(bank: list[Topic], history: list[TopicLogEntry], scores: dict[str, FormatScore], day: date) -> Topic`

The algorithm. These are the decisions; the implementer writes the code.

```
recent      = topics of the last 30 entries with action == "shown"
balance     = Π over attr in (domain, format, familiarity):
                  1 / (0.5 + observed(attr value in recent) / expected)
              where expected = len(recent) / number_of_values(attr); if recent is empty → 1.0
weakness    = 1.0 unless scores[fmt].n >= 3; then clamp(1 + (overall_mean - scores[fmt].mean), 1.0, 2.0)
              where overall_mean = n-weighted mean over formats with n >= 3
avoidance   = for the domain's entries in history with ≥ 3 shown-or-skipped:
                  max(0.5, 1 - skipped/(shown + skipped)); else 1.0
candidates  = bank minus every topic_id in history; if empty → the 100 least-recently-shown topics
rng         = random.Random(f"{day.isoformat()}#{len(history)}")
choice      = rng.choices(candidates, weights=[balance*weakness*avoidance], k=1)[0]
```

- [ ] **Step 1: Write failing tests.** `B` is `synthetic_bank()` from Task 6a. `pick_topic` orders history by each entry's `at`, not by list position (`H_all` below is deliberately newest-first).

```python
def test_deterministic():        assert pick_topic(B, H, {}, D) == pick_topic(B, H, {}, D)
def test_seed_includes_history_length(monkeypatch):   # so a skip on the same day yields a fresh draw
    seeds = []; real = random.Random
    monkeypatch.setattr(picker.random, "Random", lambda s: seeds.append(s) or real(s))
    pick_topic(B, H, {}, D); pick_topic(B, H + [skip(D)], {}, D)
    assert seeds == [f"{D.isoformat()}#{len(H)}", f"{D.isoformat()}#{len(H) + 1}"]
def test_never_repeats():        assert pick_topic(B, H, {}, D).id not in {e.topic_id for e in H}
def test_exhausted_bank_falls_back_to_least_recent():
    H_all = [shown(t, D - timedelta(days=i)) for i, t in enumerate(B)]
    assert pick_topic(B, H_all, {}, D).id in {t.id for t in B[-100:]}
def test_60_day_balance():       # simulate 60 days of shown-only history
    doms, fmts, new = ...
    assert max(doms.values()) <= 9 and min(fmts.values()) >= 4 and 0.25 <= new <= 0.60
def test_weakness_factor_values():
    s = {"story": FormatScore(2.0, 5), "explain": FormatScore(4.0, 5)}
    assert weakness_factor("story", s) == pytest.approx(2.0)   # overall 3.0, gap 1.0 → 2.0
    assert weakness_factor("explain", s) == 1.0
    assert weakness_factor("compare", s) == 1.0                # n < 3
def test_avoidance_floor():      # domain skipped 5/5 times
    assert avoidance_factor("sports", H_skips, by_id) == 0.5
def test_weakness_shifts_distribution():   # over 300 seeded days: story picks with weak story ≥ 1.3× baseline
    ...
```

Fill in the `...` from their comments.

- [ ] **Step 2: Run** `uv run pytest tests/topics/test_picker.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** as specified.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: balanced, weakness-aware topic picker`.

### Task 8: TodayService and the today API

**Files:**
- Create: `src/diction_diary/topics/today.py`
- Modify: `src/diction_diary/app.py` (add `today: TodayService` to `AppDeps`), `src/diction_diary/api/handlers.py`, `src/diction_diary/api/routes.py`, `src/diction_diary/__main__.py` (wire the service)
- Test: `tests/topics/test_today.py`, `tests/integration/test_today_api.py`

**Interfaces:**
- Consumes: `Repo`, `load_bank`, `pick_topic`, `FormatScore`.
- Produces:
  - `Streak(current: int, longest: int)`
  - `TodayView(date: date, topic: Topic, last_focus: Focus | None, streak: Streak, sessions_today: list[Session])`
  - `TodayService(repo: Repo, bank: list[Topic], clock: Callable[[], date])`:
    - `.get_today() -> TodayView`: logs `shown` on the day's first call
    - `.skip() -> TodayView`: logs `skipped` for the current topic, picks and logs the next one
    - `.topic(id: str) -> Topic | None`
    - `get_today` and `skip` run under one service-level `threading.Lock`. Robyn runs sync handlers on a thread pool, and the pick is "read the log, then write to it". Without the lock, two first requests of the day (two tabs, or a page that fetches twice) can each see no topic yet, and the second can draw from a history one entry longer and log a different topic, so the day's topic changes on refresh.
  - `format_scores(repo, bank_by_id) -> dict[str, FormatScore]`: mean of the six `rubric_*` metrics per session, averaged per topic format
  - `compute_streak(dates: list[date], today: date) -> Streak`: current counts consecutive days ending today, **or ending yesterday if today has no session yet**
  - API: `GET /api/today` and `POST /api/today/skip`, both returning `to_json(TodayView)`. The topic's current-day choice is the most recent `shown` entry for today's date.

- [ ] **Step 1: Write failing tests.**

```python
def test_topic_stable_across_calls(svc):            assert svc.get_today().topic == svc.get_today().topic
def test_new_topic_after_local_midnight(repo, bank):
    days = iter([date(2026,11,9), date(2026,11,9), date(2026,11,10)])
    svc = TodayService(repo, bank, clock=lambda: next(days))
    a, b, c = svc.get_today(), svc.get_today(), svc.get_today()
    assert a.topic == b.topic != c.topic and c.date == date(2026,11,10)
def test_skip_logs_and_changes(svc, repo):
    first = svc.get_today().topic; second = svc.skip().topic
    assert first != second and [e.action for e in repo.topic_log()][-2:] == ["skipped", "shown"]
    assert svc.get_today().topic == second
def test_streak():
    d = date(2026,11,9)
    assert compute_streak([d - timedelta(days=2), d - timedelta(days=1)], d) == Streak(2, 2)
    assert compute_streak([d - timedelta(days=3)], d) == Streak(0, 1)
    assert compute_streak([d-timedelta(days=9), d-timedelta(days=8), d-timedelta(days=7), d], d) == Streak(1, 3)
def test_last_focus_comes_from_latest_review(svc, repo): ...  # save a review dated yesterday → view.last_focus.title matches
def test_concurrent_first_requests_agree(svc, repo):
    with ThreadPoolExecutor(8) as ex: ids = {v.topic.id for v in ex.map(lambda _: svc.get_today(), range(8))}
    assert len(ids) == 1 and [e.action for e in repo.topic_log()] == ["shown"]
```

The `bank` and `svc` fixtures use `synthetic_bank()`. Only the integration test below reads the real `topics.json`, which is why Lane B merges before this task.

The integration test: `GET /api/today` returns 200 with keys `date, topic, last_focus, streak, sessions_today`, and `POST /api/today/skip` returns a different `topic.id`.

- [ ] **Step 2: Run** `uv run pytest tests/topics/test_today.py tests/integration/test_today_api.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** In `__main__`, the clock is `lambda: datetime.now().astimezone().date()`.
- [ ] **Step 4: Run** `uv run pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: today service with streaks and skip`.

**M2 milestone review.**

---

## M3 — Transcription

### Task 9: Audio conversion and transcriber adapters

**Files:**
- Create: `src/diction_diary/transcribe/base.py`, `src/diction_diary/transcribe/audio.py`, `src/diction_diary/transcribe/crisper_turbo.py`, `src/diction_diary/transcribe/fake.py`, `tests/fixtures/audio/fillers_say.wav` (generated by `say -o … --data-format=LEI16@16000 "Um, so, I think, uh, the thing is, like, hmm, it works."`)
- Modify: `pyproject.toml` (add `crisperwhisper[transformers]==2.0.4` and `transformers==4.57.6`; the pin is required, because the package allows newer versions and transformers 5.x crashes in `generate`), `src/diction_diary/__main__.py` (choose the transcriber from `config.transcriber`; `--dev-fakes` uses the fake)
- Test: `tests/transcribe/test_audio.py`, `tests/transcribe/test_fake.py`, `tests/transcribe/test_live.py` (marked `live`)

**Interfaces:**
- Produces:
  - `Transcriber` protocol: `name: str`, `is_ready() -> bool`, `ensure_model(progress: Callable[[float], None] | None = None) -> None`, `transcribe(wav: Path) -> Transcript`
  - `AudioError(Exception)`, `to_wav(src: Path, dst: Path) -> None` (ffmpeg to 16 kHz mono s16le), `probe_duration(path: Path) -> float` (ffprobe, seconds)
  - `FakeTranscriber(transcript: Transcript | None = None)`: always ready, returns a copy of the transcript. It defaults to `fake_transcript()`, a canned ~60-word transcript with 0.3 s word spacing that contains `[UM]`, "like" and "I think", written in the real transcriber's conventions, for dev-fakes.
  - `Transcriber.status() -> ModelStatus` (`ModelStatus` is in `models.py`, from Task 2). `__main__` passes `transcriber.status` to `check_health` in place of Task 4's placeholder.
  - **`ensure_model` downloads the weights if they are missing, then loads the model into memory and runs the warm-up.** `serve` calls it in a background thread at startup, moving through `downloading` → `loading` → `ready`. This is the M0 finding: a warm load plus warm-up takes about 30 s, so loading on the first recording instead would push that session to roughly a minute before the coach even starts.
  - `is_ready()` is `status().state == "ready"`, meaning loaded, not merely downloaded. `transcribe()` called before that waits on the load lock; it does not start a second load.
  - `make_transcriber(config: Config) -> Transcriber`, a factory keyed on `config.transcriber` (`crisper_turbo`). It imports the adapter module only for that key, and the adapter imports `crisperwhisper` and `torch` only inside `ensure_model`. `--dev-fakes` and the test suite must never import torch: it adds seconds to every start, and the integration fixture waits at most 20 s.

- [ ] **Step 1: Write failing tests.**

```python
@pytest.mark.parametrize("ext,codec", [("webm","libopus"), ("mp4","aac")])
def test_to_wav_normalises_browser_formats(tmp_path, ext, codec):
    src = tmp_path / f"tone.{ext}"
    subprocess.run(["ffmpeg","-f","lavfi","-i","sine=f=440:d=2","-c:a",codec,str(src),"-y"], check=True, capture_output=True)
    dst = tmp_path / "out.wav"; to_wav(src, dst)
    info = wave.open(str(dst)); assert (info.getframerate(), info.getnchannels()) == (16000, 1)
    assert probe_duration(src) == pytest.approx(2.0, abs=0.1)

def test_to_wav_garbage_raises(tmp_path):
    bad = tmp_path / "x.webm"; bad.write_bytes(b"not audio")
    with pytest.raises(AudioError): to_wav(bad, tmp_path / "o.wav")

@pytest.mark.live
def test_real_transcriber_keeps_fillers():
    t = make_transcriber(load_config(None)); t.ensure_model()
    out = t.transcribe(FIXTURES / "audio/fillers_say.wav")
    words = [w.text for w in out.words]
    assert "[UM]" in words and "[UH]" in words        # fillers arrive as bracketed tokens, passed through unchanged
    assert all(w == w.strip() for w in words) and [w.index for w in out.words] == list(range(len(words)))
    assert all(b.start >= a.start and b.end >= b.start for a, b in zip(out.words, out.words[1:]))
    assert t.status().state == "ready"
```

The fixture was run through the chosen model while this plan was reviewed. It gave `[UM] so I think [UH] the thing is like [UM] it works.`, so the assertion holds for synthetic speech. Note that the spoken "hmm" comes out as `[UM]`.

- [ ] **Step 2: Run** `uv run pytest tests/transcribe -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** The real adapter follows the "Both candidates" and "If D" sections of `spikes/transcription/RESULTS.md` exactly: the download and readiness checks, the load and transcribe calls, and the measured decoding settings. Load once, behind a lock. Map the model's word output to `Word`: strip the text, renumber indices from 0, clamp `end` to the audio duration, set `confidence=None`. Do not rewrite or drop the bracketed tokens.
- [ ] **Step 4: Run** `uv run pytest tests/transcribe -v`, then `uv run pytest -m live tests/transcribe -v`. Expected: PASS for both.
- [ ] **Step 5: Measure on a real 2–3 minute recording,** with a browser open, since the spike only covered clips up to 66 s on an idle machine: the warm load time, the transcribe time and RTF, and peak memory. Add the numbers to `spikes/transcription/RESULTS.md` under a "Task 9 measurements" heading. If RTF is above 0.35, report it to the orchestrator before going on. That is the point where a 2-minute recording leaves the coach under 50 s, and the user may prefer fallback B.
- [ ] **Step 6: Commit** with the message `feat: audio normalisation and transcriber adapters`.

---

## M4 — Deterministic analyser (Lane C)

### Task 10: Lexicon, normalisation, fillers and hedges

**Files:**
- Create: `src/diction_diary/analysis/lexicon.toml`, `src/diction_diary/analysis/lexicon.py`, `src/diction_diary/analysis/phrases.py`
- Test: `tests/analysis/test_phrases.py`

**Interfaces:**
- Consumes: `Word`, `Finding`.
- Produces:
  - `normalize_token(text: str) -> str`: lowercases, maps `’‘` to `'`, strips leading and trailing punctuation except internal apostrophes. Square brackets and a trailing hyphen count as punctuation, so `[UM]` → `um` and `th-` → `th`.
  - `is_nonspeech(text: str, lex: Lexicon) -> bool`: true for a token fully wrapped in square brackets whose inner text is not a certain filler. So `[breath]`, `[laughter]` and any event token a future model adds are non-speech, and `[UM]`/`[UH]` are not. It is a rule, not a list, so an unknown event token can never be counted as a word.
  - `speech_words(words: list[Word], lex: Lexicon) -> list[Word]`: drops non-speech tokens and leaves every remaining `Word.index` unchanged. All analysis in Tasks 10 and 11 runs on this list.
  - `Lexicon(fillers_certain, fillers_candidate, hedges, starters, stopwords, exclusions: dict[str, list[str]])`, where phrase lists are lists of token tuples
  - `load_lexicon(path: Path | None = None) -> Lexicon`
  - `find_fillers_and_hedges(words: list[Word], lex: Lexicon) -> list[Finding]`: greedy longest match, left to right, no overlapping spans. Spans are the matched words' `Word.index` values, not list positions. All results have `source="python"`, and `kind` is `filler` (with `confidence` `high` or `candidate`) or `hedge`.

The `lexicon.toml` contents. These are decisions; "kind of" and "sort of" are classified as **hedges only**.

```toml
[fillers]
certain   = ["um", "uh", "uhm", "er", "erm", "hmm", "mm", "ah"]
candidate = ["like", "so", "basically", "actually", "literally", "right", "you know", "i mean", "okay"]
[hedges]
terms = ["i think", "maybe", "probably", "just", "i guess", "sort of", "kind of"]
[starters]
terms = ["so", "and", "but", "um", "uh", "like", "basically", "okay"]
[exclusions]   # candidate/hedge occurrences inside these phrases are NOT flagged
like  = ["i'd like", "would like", "like to", "looks like", "look like", "something like", "just like"]
so    = ["so far so good", "so far", "so much", "so many", "so that", "and so on", "or so"]
right = ["right now", "right away", "the right", "all right"]
just  = ["just in time", "just like"]
[stopwords]
terms = [ ...standard English stopword list, ~150 words... ]
```

- [ ] **Step 1: Write failing tests.** `W("...")` builds words from a space-split string with 0.3 s spacing.

```python
def kinds(s): return [(f.kind, f.term, f.start_idx, f.end_idx, f.confidence) for f in find_fillers_and_hedges(W(s), LEX)]

def test_mixed_sentence():
    assert kinds("Um, so I think, like, it's basically fine") == [
        ("filler","um",0,0,"high"), ("filler","so",1,1,"candidate"), ("hedge","i think",2,3,None),
        ("filler","like",4,4,"candidate"), ("filler","basically",6,6,"candidate")]
def test_curly_apostrophe_exclusion():  assert kinds("I’d like to go") == []
def test_so_far_so_good():              assert kinds("so far so good") == []
def test_multiword_candidates():        assert kinds("you know what I mean") == [
        ("filler","you know",0,1,"candidate"), ("filler","i mean",3,4,"candidate")]
def test_just_in_time_vs_hedge():       assert kinds("just in time") == [] and kinds("it's just hard") == [("hedge","just",1,1,None)]
def test_case_and_punctuation():        assert kinds("UM. Uh…") == [("filler","um",0,0,"high"), ("filler","uh",1,1,"high")]
def test_empty():                       assert kinds("") == []
def test_bracketed_filler_tokens():     assert kinds("[UM] so [UH]") == [
        ("filler","um",0,0,"high"), ("filler","so",1,1,"candidate"), ("filler","uh",2,2,"high")]
def test_nonspeech_rule():
    assert [is_nonspeech(t, LEX) for t in ("[breath]", "[laughter]", "[UM]", "breath")] == [True, True, False, False]
def test_spans_use_word_index():        # the breath is dropped, but indices still point into the stored transcript
    ws = speech_words(W("I [breath] um think"), LEX)
    assert [w.index for w in ws] == [0, 2, 3]
    assert [(f.term, f.start_idx, f.end_idx) for f in find_fillers_and_hedges(ws, LEX)] == [("um", 2, 2)]
```

`test_so_far_so_good` needs the whole-phrase exclusion added to the lexicon above: `so far` alone covers only the first "so", and the second would be flagged.

- [ ] **Step 2: Run** `uv run pytest tests/analysis/test_phrases.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: lexicon-driven filler and hedge detection`.

### Task 11: Timing, repetition, vocabulary, structure and `analyse()`

**Files:**
- Create: `src/diction_diary/analysis/timing.py`, `repetition.py`, `vocabulary.py`, `structure.py`, `analyse.py`, `tests/fixtures/transcripts/` (3 hand-labelled JSON fixtures: `fluent.json`, `filler_heavy.json`, `rambling.json`, each holding `words` and `expected` metric ranges and finding counts)
- Test: `tests/analysis/test_timing.py`, `test_repetition.py`, `test_vocabulary.py`, `test_structure.py`, `test_analyse.py`

**Interfaces:**
- Consumes: Task 10 functions, `Word`, `Transcript`, `Finding`, `AnalysisResult`.
- Produces:
  - `timing_metrics(words: list[Word], duration_s: float) -> dict[str, float]`, returning exactly `duration_s`, `speaking_time_s` (last.end − first.start), `word_count`, `wpm`, `pauses_gt_1s`, `pauses_gt_2s`, `longest_pause_s`, `time_to_first_word_s`. A pause is `next.start − prev.end` between consecutive **speech** words, so a `[breath]` in the middle of a pause does not split it in two.
  - `find_repetition(words, lex) -> list[Finding]`, with these kinds:
    - `repetition`: an identical normalised token immediately repeated, excluding certain fillers
    - `restart`: a 2–3 token sequence immediately repeated
    - `overused`: every occurrence of a non-stopword token with count ≥ max(3, 2% of word_count), or of a non-stopword bigram with count ≥ 3
  - `mtld(tokens: list[str], threshold: float = 0.72) -> float`: the standard bidirectional MTLD, returning 0.0 for fewer than 10 tokens. `vocabulary_metrics(words, lex) -> dict` returns `unique_words`, `mtld`, and `uncommon_word_ratio` (the share of non-stopword tokens with `wordfreq.zipf_frequency(w, "en") < 3.5`). All three leave out certain fillers, so that saying "um" less does not show up as a better vocabulary.
  - `split_sentences(words) -> list[tuple[int, int]]` (inclusive `Word.index` spans): splits after a token ending in `.?!`. **Only if the transcript has no such token at all** does it fall back to splitting before a gap > 0.7 s. The chosen transcriber punctuates, and in the user's two M0 recordings 16 of the 22 pauses over 0.7 s fell mid-sentence, mostly next to a filler. In the first recording, splitting on both gives 18 "sentences" where the punctuation marks 7, turning an average of 19 words per sentence into 7. The fallback keeps a transcriber that doesn't punctuate usable. `structure_findings(words, lex) -> tuple[dict, list[Finding]]` returns `avg_sentence_words`, plus `starter` findings on every sentence-initial starter term used to open **≥ 3** sentences.
  - `analyse(transcript: Transcript, duration_s: float, lex: Lexicon | None = None) -> AnalysisResult`. It calls `speech_words` once and computes every metric and finding from that list, so `word_count` and everything derived from it exclude non-speech tokens. It returns all 16 Python metric names. The per-minute rates divide by `speaking_time_s / 60`, and are 0.0 when that is 0. `repetition_count` counts the `repetition` + `restart` findings.

- [ ] **Step 1: Write failing tests.** These include:

```python
def test_timing_basic():
    m = timing_metrics([w(0,"a",0.5,0.8), w(1,"b",2.0,2.3), w(2,"c",4.6,5.0)], duration_s=6.0)
    assert m["speaking_time_s"] == pytest.approx(4.5) and m["wpm"] == pytest.approx(40.0)
    assert (m["pauses_gt_1s"], m["pauses_gt_2s"], m["longest_pause_s"], m["time_to_first_word_s"]) == (2, 1, pytest.approx(2.3), 0.5)
def test_immediate_repeat_and_restart():
    # tokens: 0 I, 1 I, 2 went, 3 to, 4 I, 5 went, 6 to, 7 the, 8 shop — restart span = the abandoned first run
    k = [(f.kind, f.start_idx, f.end_idx) for f in find_repetition(W("I I went to I went to the shop"), LEX)]
    assert ("repetition", 0, 1) in k and ("restart", 1, 3) in k
    assert not any(kind == "restart" and s == 2 for kind, s, _ in k)   # longest (3-token) match wins over "went to"
def test_mtld_orders_diversity():
    assert mtld(("the cat sat " * 20).split()) < mtld(DIVERSE_100_TOKENS)
def test_mtld_short_is_zero():  assert mtld("a b c".split()) == 0.0
def test_starters_need_three(): # "So a. So b. So c." → 3 starter findings; "So a. So b." → 0
    ...
def test_sentences_split_on_punctuation_not_pauses():   # a 0.9 s pause before "home." is not a sentence break
    ws = [w(0,"I",0.0,0.2), w(1,"went",0.2,0.5), w(2,"home.",1.4,1.8), w(3,"Then",1.9,2.1), w(4,"slept.",2.1,2.5)]
    assert split_sentences(ws) == [(0, 2), (3, 4)]
def test_sentences_fall_back_to_pauses_without_punctuation():
    assert split_sentences([w(0,"I",0.0,0.2), w(1,"went",0.2,0.5), w(2,"home",1.4,1.8)]) == [(0, 1), (2, 2)]
def test_nonspeech_is_silence_not_a_word():             # timings taken from the M0 recording
    ws = [w(0,"up",31.9,32.16), w(1,"[breath]",32.48,32.58), w(2,"we",33.54,33.7)]
    m = analyse(Transcript("up [breath] we", ws, "en"), duration_s=40.0).metrics
    assert m["word_count"] == 2 and m["pauses_gt_1s"] == 1 and m["longest_pause_s"] == pytest.approx(1.38)
def test_empty_transcript_all_zero():
    r = analyse(Transcript("", [], "en"), duration_s=12.0)
    assert set(r.metrics) == set(PY_METRICS) and r.findings == []
    assert all(v == 0.0 for k, v in r.metrics.items() if k != "duration_s") and r.metrics["duration_s"] == 12.0
@pytest.mark.parametrize("name", ["fluent", "filler_heavy", "rambling"])
def test_fixture_expectations(name):   # each fixture's expected ranges/counts hold
    ...
```

`PY_METRICS` is the Global Constraints list. Fill in the `...` from their comments and the fixture files.

**Write the fixtures the way the transcriber writes.** `filler_heavy.json` uses `[UM]` and `[UH]` rather than "um" and "uh", and includes at least one `[breath]` and one cut-off word (`th-`). All three fixtures have sentence punctuation and capitalised sentence starts. A fixture in clean, invented text would pass while the real output broke.

**Local check on real output (not a test, nothing committed).** If `spikes/transcription/out/D.json` exists, run `analyse()` over its two transcripts and show the reviewer the metrics and findings. That file is the user's own speech and is gitignored: read it, and copy nothing from it into fixtures or tests. This is the only contact between the analyser and real transcriber output before Task 15.

- [ ] **Step 2: Run** `uv run pytest tests/analysis -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest tests/analysis -v`. Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: deterministic speech analyser`.

**M3+M4 milestone review.**

---

## M6 — Coach and memory

### Task 12: Review schema, prompt, sanitiser and fake provider

**Files:**
- Create: `src/diction_diary/coach/schema.py`, `base.py`, `prompts/review.md`, `prompt.py`, `sanitize.py`, `fake.py`
- Test: `tests/coach/test_schema.py`, `test_prompt.py`, `test_sanitize.py`

**Interfaces:**
- Consumes: `Topic`, `Transcript`, `AnalysisResult`, `Finding`, `Focus`.
- Produces:
  - **Pydantic models in `schema.py`:**
    - `FindingVerdict(finding_id: int, verdict: Literal["confirmed","rejected"], note: str | None)`
    - `AddedFinding(kind, term, start_idx: int, end_idx: int, note)`
    - `Issue(title, quote, start_idx: int | None, end_idx: int | None, why, better_version)`
    - `Strength(title, quote: str | None, note)`
    - `NextFocus(title, instruction)`
    - `Suggestion(original, suggested)`
    - `Rubric` (six `int` fields, each `Field(ge=1, le=5)`)
    - `ReviewResponse(finding_verdicts, added_findings, gist, issues: list[Issue] (2–3), strengths (1–2), progress: str, focus_followed: Literal["yes","partly","no","n/a"], focus_next: NextFocus, suggestions, rubric: Rubric, notebook: str)`, with a validator that rejects a `notebook` over 700 words (the prompt asks for ≤ 600)
    - `review_json_schema() -> dict`
  - **Added to `models.py`** (Task 14 fills them in; the prompt renders them):
    - `WeekStats(week_start: date, sessions: int, means: dict[str, float])`
    - `TrendDigest(session_count: int, weeks: list[WeekStats], first_week: WeekStats | None, last_week: WeekStats | None, filler_terms: dict[str, list[int]], focus_follow_rate: float | None)`
  - **In `base.py`:**
    - `ReviewRequest(topic: Topic, transcript: Transcript, analysis: AnalysisResult, notebook: str | None, digest: TrendDigest | None, recent: list[dict], last_focus: Focus | None, previous_attempt: ReviewResponse | None)`. `analysis.findings` carry repo ids.
    - `CoachError(Exception)` with `.kind ∈ {"timeout","exit","invalid"}`
    - `CoachProvider` protocol: `name`, `model`, `review(req) -> ReviewResponse`
  - `render_prompt(req: ReviewRequest) -> str`: the contents of `prompts/review.md` followed by the rendered request
  - `sanitize_review(r: ReviewResponse, finding_ids: set[int], word_count: int) -> ReviewResponse`: drops verdicts with unknown ids, drops added findings whose span is out of `[0, word_count)` or reversed, and sets `Issue.start_idx/end_idx` to `None` when out of range
  - `FakeCoachProvider(responses: list[ReviewResponse | CoachError])`: returns or raises them in order, and records the requests it received in `.calls`. `fake_review() -> ReviewResponse` is a valid canned response for dev-fakes and tests.

`prompts/review.md` must contain:
- **The coach's role:** an articulation coach who judges *how* the user spoke, never the topic content.
- **The framing of Python's findings,** verbatim: *"automated first pass — rule-based heuristics; expect false positives and misses; use as evidence, not as truth."*
- **Behaviour rules:**
  - 2–3 issues, each quoting the user's exact words
  - `progress` cites digest numbers and is empty when fewer than 3 sessions exist
  - one `focus_next`, concrete enough to practise tomorrow
  - the notebook is rewritten in full, at most 600 words, with sections *Habits (first seen)*, *Wins*, *Current focus*, *Tried & results*
- **Rubric anchors:**

| Dimension | 1 | 3 | 5 |
|---|---|---|---|
| clarity | listener often lost | main point clear, some muddled stretches | every point lands first time |
| structure | no discernible shape | has a point but wanders | clear opening, logical progression, deliberate close |
| concision | heavy padding and repetition | some padding | every sentence earns its place |
| vocabulary | vague, generic, repetitive | adequate, a few precise choices | precise, varied, vivid without showing off |
| confidence | constant hedging, trails off | some hedging | committed claims; hedges only when warranted |
| fluency | frequent fillers, restarts, long hesitations | occasional | smooth; pauses used deliberately |

- [ ] **Step 1: Write failing tests.**

```python
def test_rubric_bounds():  with pytest.raises(ValidationError): Rubric(clarity=6, **rest)
def test_issue_count():
    for n in (0, 1, 4):
        with pytest.raises(ValidationError):
            ReviewResponse.model_validate({**fake_review().model_dump(), "issues": [fake_review().issues[0].model_dump()] * n})
def test_notebook_word_cap():
    with pytest.raises(ValidationError):
        ReviewResponse.model_validate({**fake_review().model_dump(), "notebook": "word " * 701})
def test_schema_is_json(): json.dumps(review_json_schema())
def test_prompt_contents():
    p = render_prompt(req_with(gap_after_word_2=1.8, findings=[(17, "filler","like")], notebook="NB-MARK"))
    assert "expect false positives and misses" in p and "[⏸1.8s]" in p and "#17" in p and "NB-MARK" in p
    assert "[0]" in p                         # word indices inline
def test_prompt_first_session(): assert "No previous sessions" in render_prompt(req_with(digest=None, recent=[]))
def test_prompt_retry_includes_previous(): assert "PREVIOUS ATTEMPT" in render_prompt(req_with(previous_attempt=fake_review()))
def test_sanitize_drops_unknown_and_out_of_range():
    r = fake_review().model_copy(update={
        "finding_verdicts": [FindingVerdict(finding_id=1, verdict="confirmed", note=None), FindingVerdict(finding_id=999, verdict="rejected", note=None)],
        "added_findings": [AddedFinding(kind="filler", term="so", start_idx=3, end_idx=3, note=""), AddedFinding(kind="filler", term="x", start_idx=40, end_idx=41, note="")],
        "issues": [issue(5, 6), issue(80, 90)]})
    s = sanitize_review(r, finding_ids={1}, word_count=20)
    assert [v.finding_id for v in s.finding_verdicts] == [1] and [a.term for a in s.added_findings] == ["so"]
    assert (s.issues[0].start_idx, s.issues[1].start_idx) == (5, None)
```

Pause markers are inserted for gaps > 1.0 s, formatted to one decimal place. Findings render as `#<id> <kind> "<term>" [start–end] (<confidence>)`.

- [ ] **Step 2: Run** `uv run pytest tests/coach -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: coach schema, prompt, sanitiser and fake provider`.

### Task 13: Claude Code provider

**Files:**
- Create: `src/diction_diary/coach/claude_code.py`
- Test: `tests/coach/test_claude_code.py`, `tests/coach/test_claude_live.py` (marked `live`)

**Interfaces:**
- Consumes: `render_prompt`, `review_json_schema`, `ReviewResponse`, `CoachError`.
- Produces:
  - `ClaudeCodeProvider(model: str = "opus", timeout_s: int = 180, binary: str = "claude", runner=subprocess.run)`, with `name = "claude_code"`
  - `.review(req) -> ReviewResponse`: one automatic retry on any `CoachError`, then re-raise
  - `build_command(self, schema: dict) -> list[str]`
  - `parse_output(stdout: str) -> ReviewResponse`

- [ ] **Step 1: Verify the CLI contract by hand.** The user must be logged in first (see the orchestration rules). Make real `claude -p --output-format json --json-schema … --no-session-persistence` calls and record the answers to these in the module docstring:
  - **Which JSON field carries the structured output** (e.g. `structured_output` vs. `result`).
  - **Does the real schema work?** Pass `review_json_schema()` itself, not a toy schema. Pydantic's output uses `$defs`/`$ref`, `minItems`/`maxItems` and `minimum`/`maximum`, and those are the parts that could be rejected.
  - **Do the isolation flags work with the user's normal login?** The coach must be a bare model call, not a copy of the user's coding agent. Without isolation, `claude -p` loads the user's own setup: on this Mac that is a session-start hook that injects several pages of instructions, plus plugins, skills, MCP servers and memory. That costs time on every review and can pull the reply off task, and every other person who clones the repo has a different setup. These flags all exist in `claude --help` (2.1.319): `--tools ""` (no tools), `--setting-sources ""` (no user, project or local settings, so no hooks or plugins), `--strict-mcp-config` (no MCP servers), `--disable-slash-commands` (no skills), and `--system-prompt "<one line>"` (replaces the coding-agent system prompt). Compare one call with them and one without: `duration_ms`, the input token counts in `usage`, and whether the output is still valid. Keep every flag that works, and write down why any is dropped. **Do not use `--bare`:** it ignores the OAuth login and requires an API key.
  - **What a failed login looks like.** A logged-out call returns JSON with `is_error: true` and the reason in `result`. Record the exit code.
- [ ] **Step 2: Write failing tests with a fake `runner`.**

```python
def test_command_shape():
    cmd = ClaudeCodeProvider(model="opus").build_command({"type":"object"})
    assert cmd[:2] == ["claude","-p"] and ["--model","opus"] == cmd[cmd.index("--model"):cmd.index("--model")+2]
    assert "--json-schema" in cmd and "--no-session-persistence" in cmd and ("--output-format","json") == tuple(cmd[cmd.index("--output-format"):][:2])
    assert cmd[cmd.index("--tools") + 1] == ""       # plus each isolation flag that Step 1 kept
def test_prompt_sent_on_stdin(): # runner captures input= ; assert "expect false positives" in it
def test_success():              assert ClaudeCodeProvider(runner=ok_runner(fake_review())).review(REQ).gist == fake_review().gist
def test_timeout_then_success(): # runner raises TimeoutExpired once, then ok → returns review; runner called twice
def test_invalid_twice_raises(): # runner returns '{"result": "not json"}' twice → CoachError(kind="invalid"); called twice
def test_nonzero_exit_kind():    # returncode 1 twice → CoachError(kind="exit")
def test_is_error_carries_reason(): # stdout '{"is_error": true, "result": "OAuth session expired"}' → CoachError(kind="exit") whose message contains "OAuth session expired"
@pytest.mark.live
def test_live_review():          assert 1 <= ClaudeCodeProvider().review(SMALL_REAL_REQ).rubric.clarity <= 5
```

- [ ] **Step 3: Run** `uv run pytest tests/coach/test_claude_code.py -v`. Expected: FAIL.
- [ ] **Step 4: Implement.** The subprocess runs with `input=prompt`, `text=True`, `capture_output=True` and `timeout=timeout_s`. It must not inherit a working directory inside the repo with project instructions: use `cwd=tempfile.gettempdir()`.
- [ ] **Step 5: Run** `uv run pytest tests/coach -v`, then `uv run pytest -m live tests/coach -v`. Expected: PASS for both.
- [ ] **Step 6: Commit** with the message `feat: claude code coach provider`.

### Task 14: Memory (trend digest, notebook, suggestion adoption)

**Files:**
- Create: `src/diction_diary/memory/digest.py`, `notebook.py`, `suggestions.py`
- Test: `tests/memory/test_digest.py`, `test_notebook.py`, `test_suggestions.py`

**Interfaces:**
- Consumes: `Repo`, `Transcript`, `normalize_token`.
- Produces:
  - **Digest** (`WeekStats` and `TrendDigest` already exist in `models.py`, from Task 12):
    - `DIGEST_METRICS = ("wpm","fillers_certain_per_min","llm_fillers_confirmed_per_min","hedges_per_min","mtld","longest_pause_s", *rubric_*)`
  - `build_digest(repo: Repo, today: date) -> TrendDigest | None`:
    - returns `None` when there are 0 done sessions
    - weeks are ISO weeks (Monday start), with the last 8 kept
    - `filler_terms` holds confirmed and added filler counts per term per week, aligned with `weeks`
    - `focus_follow_rate` = (yes + 0.5·partly) / (count of verdicts excluding n/a)
  - `save_notebook(repo: Repo, data_dir: Path, session_id: int | None, content: str) -> int`: stores a version, then writes `data_dir/notebook.md` atomically (tmp + `os.replace`)
  - `stem(token: str) -> str`: strips one of `ing`, `ed`, `es`, `s` when `len > 4`, then strips a trailing `e` if at least 3 letters remain (`like` → `lik`, `the` stays). The second step is what makes `leverage` and `leveraging` meet at `leverag`; without it they stem to `leverage` and `leverag`, and `test_adoption_matching` below fails.
  - `update_adoption(repo: Repo, session_id: int, transcript: Transcript) -> int`: for each open suggestion from earlier sessions, a match means every stemmed token of `suggested` appears as a contiguous stemmed-token run in the transcript. It records the adoption and returns the number of matches.

- [ ] **Step 1: Write failing tests.**

```python
def test_digest_none_when_empty(repo):  assert build_digest(repo, D) is None
def test_digest_weekly_means(repo):     # seed 2 done sessions in week A (wpm 120, 140) and 1 in week B (wpm 150)
    d = build_digest(repo, D); assert [w.means["wpm"] for w in d.weeks] == [130.0, 150.0]
    assert d.first_week.week_start < d.last_week.week_start
def test_focus_follow_rate(repo):       # verdicts yes, partly, no, n/a → (1 + 0.5) / 3
    assert build_digest(repo, D).focus_follow_rate == pytest.approx(0.5)
def test_notebook_versioned_and_mirrored(repo, tmp_path):
    save_notebook(repo, tmp_path, None, "v1"); save_notebook(repo, tmp_path, None, "v2")
    assert (tmp_path / "notebook.md").read_text() == "v2" and len(repo.notebook_versions()) == 2
def test_adoption_matching(repo):
    # suggestions from session 1: "pivotal", "leverage", "pivot"; session 2 transcript: "It was Pivotal, leveraging ..."
    assert update_adoption(repo, 2, T("It was Pivotal, leveraging the data")) == 2   # pivotal + leverage; not pivot
def test_adoption_ignores_same_session(repo): # suggestion saved on session 2, transcript of session 2 contains it → 0
def test_stem():
    assert stem("leverage") == stem("leveraging") == "leverag" and stem("liked") == stem("likes") == stem("like")
    assert stem("pivot") != stem("pivotal") and stem("data") == "data"
```

- [ ] **Step 2: Run** `uv run pytest tests/memory -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: trend digest, notebook versions and suggestion adoption`.

### Task 15: Pipeline, worker, session API and the `process` CLI

**Files:**
- Create: `src/diction_diary/worker/pipeline.py`, `src/diction_diary/worker/queue.py`
- Modify: `src/diction_diary/app.py` (`AppDeps` gains `worker`, `transcriber`, `coach`), `api/handlers.py`, `api/routes.py`, `__main__.py` (wire everything; add the `process <audio> [--topic ID]` subcommand, which runs the pipeline synchronously and prints the gist, issues, focus and rubric)
- Test: `tests/worker/test_pipeline.py`, `tests/worker/test_queue.py`, `tests/integration/test_sessions_api.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `Pipeline(repo, transcriber, coach, bank_by_id, config, clock)`, with `.process(session_id: int) -> None`. It resumes from the session's current status:
    1. `recorded`/`transcribing` → set `transcribing`; `to_wav` into a tmp dir; `transcribe`; `save_transcript`; `set_session_meta(duration_s=probe_duration(audio), transcriber=…)`. **If there are fewer than 5 speech words (`len(speech_words(...))`, so five breaths are not speech), set `failed` with `error="no_speech"` and stop.**
    2. → set `analysing`; `analyse`; `replace_findings(python)` and `replace_metrics(python)`; build the `ReviewRequest`: findings with their repo ids, `latest_notebook`, `build_digest`, `recent_review_summaries(5, date)`, `last_focus_before(date)`, and the parent's review if `attempt > 1`.
    3. `coach.review`, then `sanitize_review`. Then:
       - `set_verdict` for each verdict
       - `replace_findings(llm, added → verdict="added")`
       - `replace_metrics(llm)`: the six `rubric_*` plus `llm_fillers_confirmed_per_min` = (python filler findings not rejected + added fillers) / speaking minutes
       - `save_review`, `save_suggestions`, `save_notebook`, `update_adoption`
       - `log_topic(date, topic_id, "done")`
       - `set_session_meta(provider, model)`, then set `done`
    - On `CoachError`: set `coach_pending` with `error=f"coach_{kind}"`; Python results stay.
    - On `AudioError` or a transcriber exception: set `failed` with `error="transcription"`.
    - Any other exception: set `failed` with `error="internal"`, logged with a traceback.
  - `Worker(pipeline)`: `.start()` (daemon thread; re-queues sessions in `recorded`/`transcribing`/`analysing` on start), `.enqueue(id)`, `.stop()`. It processes strictly one at a time.
  - **Session API:**
    - `POST /api/sessions` takes multipart `audio` (≤ 25 MB, otherwise 413), `topic_id` (must exist in the bank, otherwise 400) and an optional `parent_session_id`. The attempt number is the parent's attempt + 1, and the session takes the parent's topic. The date comes from `clock()`. Audio is saved to `data/audio/{date}_s{id:04d}.{ext}`, where `ext` comes from the content type (`webm`/`mp4`/`m4a`/`ogg`/`wav`; anything else → 415). Match on the media type only and ignore parameters: browsers send `audio/webm;codecs=opus` and `audio/mp4;codecs=mp4a.40.2`, not the bare type, and an exact match would reject every real recording with 415. The session is enqueued and the response is `201 {"id": n}`.
    - `GET /api/sessions/{id}` returns `{id, date, attempt, parent_session_id, status, error, duration_s, topic, transcript, findings, metrics: {python: {…}, llm: {…}}, review}`, or 404.
    - `POST /api/sessions/{id}/retry` requires a status of `failed` (except `no_speech`) or `coach_pending`. It resets the status (`coach_pending` → `analysing`; `failed` → `recorded`), enqueues the session and returns 202. Any other status gets 409.
    - `GET /api/sessions/{id}/audio` returns the bytes, with the content type derived from the file extension.
    - `GET /api/notebook` returns `{content, versions: [{id, session_id, created_at}]}`.

- [ ] **Step 1: Write failing tests** (pipeline with `FakeTranscriber` and `FakeCoachProvider`).

```python
def test_happy_path_stores_everything(pipe, repo, sid):
    pipe.process(sid); s = repo.get_session(sid)
    assert s.status == "done" and repo.get_review_json(sid) and repo.latest_notebook() == fake_review().notebook
    m = repo.get_metrics(sid); assert "wpm" in m and "rubric_clarity" in m and "llm_fillers_confirmed_per_min" in m
    assert repo.topic_log()[-1].action == "done"
def test_no_speech_skips_coach(pipe_with_words(3), repo, sid, coach):
    pipe.process(sid); assert (repo.get_session(sid).status, repo.get_session(sid).error) == ("failed", "no_speech") and coach.calls == []
def test_coach_failure_keeps_python_results(pipe_coach_raises, repo, sid):
    pipe.process(sid); assert repo.get_session(sid).status == "coach_pending" and "wpm" in repo.get_metrics(sid)
def test_retry_from_coach_pending_is_idempotent(...):  # second run with a working coach → done; python findings not duplicated
def test_retry_passes_previous_attempt(...):           # attempt 2 → coach.calls[-1].previous_attempt is not None
def test_rejected_filler_not_counted(...):              # verdict rejected on 1 of 2 fillers, speaking time 60 s → llm_fillers_confirmed_per_min == 1.0
def test_worker_recovers_unfinished(repo, pipe):        # a session left in 'transcribing' → Worker.start() processes it to done
```

Integration tests (dev-fakes server):

```python
def test_upload_to_done(live_server, webm_tone):
    sid = httpx.post(f"{live_server}/api/sessions", files={"audio": ("a.webm", webm_tone, "audio/webm")},
                     data={"topic_id": today_topic_id(live_server)}).json()["id"]
    body = poll_until(lambda: httpx.get(f"{live_server}/api/sessions/{sid}").json(), lambda b: b["status"] in ("done","failed"), 30)
    assert body["status"] == "done" and body["review"]["gist"] and body["transcript"]["words"]
def test_retry_conflict(live_server, done_sid): assert httpx.post(f"{live_server}/api/sessions/{done_sid}/retry").status_code == 409
def test_bad_topic_400(live_server, webm_tone): ...
def test_unsupported_type_415(live_server): ...
def test_content_type_with_codecs_accepted(live_server, webm_tone): ...   # "audio/webm;codecs=opus" → 201
def test_two_quick_uploads_both_finish(live_server, webm_tone): ...
```

- [ ] **Step 2: Run** `uv run pytest tests/worker tests/integration/test_sessions_api.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest -v`. Expected: PASS.
- [ ] **Step 5: Real end-to-end check.** Record a 60–90 s clip. Run `uv run diction-diary process <clip>` and confirm that a real Claude review prints and that `data/notebook.md` exists. Share the printed review with the user.
- [ ] **Step 5b: Check the 90-second target** (spec §1), which M0 showed is tight. `process` prints the seconds spent in each stage: convert, transcribe, analyse, coach. Then time one upload through the running server, with the model already loaded, from the upload to `done`, on a recording of about 2 minutes. Report the stage times to the user. If the total is over 90 s, do not tune anything silently. Give the user the measured options: `model = "sonnet"` for the coach, or transcriber fallback B (about 4 s instead of about 25 s, at a higher word error rate).
- [ ] **Step 6: Commit** with the message `feat: processing pipeline, worker and session api`.

**M6 milestone review:** a broad review of Tasks 9–15, plus the user reads their first real review.

---

## M5 — Design exploration (Lane D; can start any time after Task 5)

### Task 16: Pick and codify the visual direction

**Files:**
- Create (temporary): `web/src/routes/design/[direction]/+page.svelte` with fixture data in `web/src/lib/design/fixtures.ts`
- Create (final): `web/src/lib/design/tokens.css`, the theme in `web/src/app.css`, base components in `web/src/lib/ui/` (`Button`, `Tag`, `Card`, `MarginNote`, `TimerArc`, `LevelRing`, `Highlight`, `ThemeToggle`), `docs/design-system.md`
- Test: `web/src/lib/ui/*.test.ts`

**Interfaces:**
- Produces:
  - CSS custom properties for all colours, in light and dark (honouring `prefers-color-scheme`, with a `data-theme` override)
  - a type scale and font stacks (serif display, humanist sans UI, mono numerics)
  - spacing and radius tokens
  - the components listed above, with typed props, documented in `docs/design-system.md`
  - Plan 2's screens use only these tokens and components

- [ ] **Step 1: Load the `frontend-design:frontend-design` skill.** Build **three distinct directions** (`a`, `b`, `c`). Each mocks the Today screen (hero topic, margin-note focus, streak, actions), the Record screen (focus mode, voice-reactive `LevelRing` driven by a fake oscillating level, `TimerArc` with 1:00 and 2:00 marks), and the Feedback screen (gist, issues as quote → better version, annotated transcript with highlights in several finding kinds). Direction `a` is the spec's "speaker's journal" (spec §8); `b` and `c` must differ meaningfully in palette, typography and layout.
- [ ] **Step 2: Verify each direction** in the browser pane at desktop and narrow (≤ 420 px) widths, in light and dark. Check AA contrast for body text, and that finding kinds are distinguishable without colour (underline style). Capture screenshots.
- [ ] **Step 3: Human gate.** The orchestrator sends the screenshots to the user (`SendUserFile`) and asks them to pick one or a mix. Record the choice and any tweaks.
- [ ] **Step 4: Write failing component tests.**

```ts
test('Highlight encodes kind by class and data attribute', () => {
  render(Highlight, { kind: 'filler', text: 'um' });
  expect(screen.getByText('um')).toHaveAttribute('data-kind', 'filler');
});
test('TimerArc exposes progress for screen readers', () => {
  render(TimerArc, { elapsed: 75, target: 120, max: 180 });
  expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '75');
});
test('ThemeToggle persists choice and sets data-theme', async () => { ... });   // try/catch around storage
```

- [ ] **Step 5: Codify the chosen direction** into tokens and components, rebuild the health page with them, write `docs/design-system.md` (palette table, type scale, components with props, motion rules including `prefers-reduced-motion`), and **delete the `design/` routes**.
- [ ] **Step 6: Run** `cd web && pnpm vitest run && pnpm svelte-check`. Expected: PASS. Then take a browser-pane screenshot of the restyled health page in both themes.
- [ ] **Step 7: Commit** with the message `feat: design system from chosen direction`.

---

## Done criteria for Plan 1

- `make test` and `make lint` are green. `uv run pytest -m live` is green on the user's Mac.
- `uv run diction-diary process <clip>` produces a real review with sensible fillers, rubric and focus.
- The design direction is chosen and codified.
- **Next:** write Plan 2 (screens, stats, E2E, README, publish) against the now-real API and design system.
