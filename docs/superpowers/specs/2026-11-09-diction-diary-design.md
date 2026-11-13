# Diction Diary — Design Spec

**Date:** 2026-11-09
**Status:** Draft for review
**Repo name:** `diction-diary` (working folder: `Articu-ate`)

---

## 1. What this is

Diction Diary is a local-first web app for daily speaking practice. Each day it serves one topic. You optionally prepare for up to 5 minutes, then speak about it for 1–2 minutes. The app transcribes the recording verbatim and coaches you on **how** you spoke (filler words, crutch phrases, hedging, word choice, structure, fluency), not on what you said. It remembers your history, so feedback is grounded in your trajectory: "you've cut 'basically' by half since week 2", or "you're still opening every sentence with 'So'".

### Goals

- A daily habit that takes about 10 minutes and makes you a clearer, more articulate everyday speaker. Not public speaking.
- Coaching that is specific (it quotes your words, then gives a better version), focused (2–3 issues plus one focus for tomorrow) and longitudinal (it knows your history).
- Analysis split roughly 50/50: deterministic Python finds consistent, countable signals, and the LLM applies judgement on top, free to confirm, override or add.
- A UI that looks genuinely good and is a pleasure to use every day.
- An open-source project on GitHub that anyone can clone and run on their own machine.

### Non-goals (v1)

- Hosted or multi-user deployment, accounts, cloud sync.
- Video, body-language or eye-contact analysis.
- Pronunciation or accent coaching.
- Push or daily reminder notifications.
- Mobile apps.

### Success criteria

- A full session (topic → record → feedback) runs end to end on the user's Mac, with feedback typically under 90 seconds after stopping.
- Filler words ("um", "uh") survive transcription. This is verified on the user's own voice before anything depends on it.
- After 2+ weeks of use, feedback references concrete historical trends, backed by stored numbers.
- The stats page answers "am I improving, at what, and which advice actually stuck?"

---

## 2. Decisions log

| Decision | Choice | Why |
|---|---|---|
| Deployment | Local-only on the user's Mac, opened in the browser, installable via Safari **File → Add to Dock** | Claude Code runs locally; no servers, accounts or privacy concerns |
| Recording | Audio only | Transcript is where the value is; small files |
| Storage | One local SQLite file, plus audio files kept as recorded | ~250 KB per session, ~90 MB per year; a cloud DB isn't worth the complexity |
| Backend | Python with **Robyn**, managed by **uv** | User's choice; keeps the whole backend in Python next to the speech model |
| Frontend | **Svelte 5** (SvelteKit, static/SPA adapter), TypeScript, Vite, Tailwind CSS | User's choice; modern, light, pleasant to write |
| Charts | **Observable Plot** | Grammar-of-graphics API, familiar to a data scientist |
| Transcription | **CrisperWhisper 2.0 turbo** (`crisperwhisper[transformers]` on PyTorch/MPS) behind a swappable `Transcriber` interface | Verbatim output that keeps fillers, accurate word timings. Chosen by the M0 spike (`spikes/transcription/RESULTS.md`) over the MLX small build for its lower word error rate, at the cost of about 25 s to transcribe 2 minutes |
| Coach LLM | **Claude via Claude Code** (`claude -p`) behind a swappable `CoachProvider` interface | Uses the user's existing Claude Code login; other providers are one file each |
| Topics | Curated, tagged bank (~700) shipped in the repo, plus a smart picker | Better variety than daily LLM generation; instant, offline, provider-independent |
| Analysis | Deterministic Python first pass → LLM judgement pass | Python is consistent (trustworthy trends); the LLM adds judgement and nuance |
| Name | Diction Diary | Least-used of the shortlisted names (no existing product found) |

---

## 3. Architecture

```
┌──────────────────────────────────────────────┐
│  Browser: Svelte 5 SPA (Add to Dock)         │
│  Today · Prep · Record · Feedback · Stats    │
└──────────────┬───────────────────────────────┘
               │ JSON API + audio upload; polls session status
┌──────────────▼───────────────────────────────┐
│  Robyn server (Python, single process)       │
│                                              │
│  api/         HTTP routes, serves built SPA  │
│  worker/      in-process job queue           │
│  topics/      bank loader + picker           │
│  transcribe/  Transcriber ─► CrisperWhisper  │  ← swappable
│  analysis/    deterministic analyser         │
│  coach/       CoachProvider ─► ClaudeCode    │  ← swappable
│  memory/      notebook + trend digest        │
│  store/       SQLite repo + migrations       │
└──────────────┬───────────────────────────────┘
               │
         data/ (gitignored): diction.db, notebook.md, audio/
```

**Key properties**

- `uv run diction-diary` starts Robyn, which also serves the built SPA. In development, the Vite dev server runs alongside it and proxies `/api`.
- Robyn runs as **one process** so that the job queue and the loaded speech model live in memory once.
- Processing is asynchronous. The upload returns a session id immediately, a background worker processes sessions one at a time, and the frontend polls status.
- Each module has a single responsibility and a small interface. `transcribe/` and `coach/` are the two pluggable seams.
- `data/` lives at `./data` by default, is configurable in `config.toml`, and is always gitignored.

---

## 4. Components

### 4.1 Topics (`topics/`)

**Bank:** `topics/topics.json`, about 700 entries, written once (generated with Claude during implementation, then de-duplicated and reviewed for spread). Each entry:

```json
{
  "id": "t0412",
  "prompt": "Why do we find ruins beautiful?",
  "domain": "philosophy",
  "format": "opinion",
  "familiarity": "known",
  "primer": null
}
```

- **domain:** about 15 values, evenly represented: philosophy, sports, technology, science, history, food, travel, arts & culture, music, business & economics, psychology, nature & environment, everyday life, society, language.
- **format:** `opinion`, `story`, `explain`, `describe`, `argue` (an assigned side), `compare`, `hypothetical`.
- **familiarity:** `known` (most people can speak on it cold) or `new` (you will likely learn something). `new` topics carry a 1–2 sentence `primer`.
- The mix is balanced. There is no skew toward data-science topics.

**Picker:** deterministic per day, seeded by date.
- Candidates are topics never shown before.
- Weight = **balance** × **weakness** × **avoidance**:
  - *balance:* inverse frequency of the candidate's domain, format and familiarity among the last 30 shown topics.
  - *weakness:* boosts formats where the user's average rubric score is below their overall average (capped at ×2). It only applies once a format has 3 or more scored sessions.
  - *avoidance:* gently down-weights domains that are skipped often (floored at ×0.5, so no domain disappears).
- The day's topic is persisted in `topic_log` on first request. Refreshing never changes it, and a new topic arrives at local midnight. **Skip** logs the skip and picks the next topic.
- When fewer than 60 unused topics remain, the UI offers to generate more with the coach provider. This is a later feature; the hook is defined now.

### 4.2 Transcription (`transcribe/`)

```python
class Transcriber(Protocol):
    name: str
    def transcribe(self, wav_path: Path) -> Transcript: ...

@dataclass
class Word:
    index: int
    text: str
    start: float   # seconds
    end: float
    confidence: float | None

@dataclass
class Transcript:
    text: str
    words: list[Word]
    language: str
```

- **Default:** CrisperWhisper 2.0 turbo, with verbatim output and word timestamps. The model downloads on first run, with progress shown in the health panel. It is loaded at startup and kept in memory.
- **Token conventions:** fillers arrive as `[UM]` and `[UH]`, and non-speech events as `[breath]` and `[laughter]`. They are stored as written. The analyser reads the first pair as fillers and treats the second as silence, not as words.
- Browser audio (WebM/Opus from Chrome, MP4/AAC from Safari) is converted to a temporary 16 kHz mono WAV by ffmpeg, which is deleted after use.
- **Fallbacks,** in the order M0 ranked them: the CrisperWhisper 2.0 small MLX build (much faster, more word errors), then `mlx-whisper` with a filler-laden initial prompt (misses fillers). The `FakeTranscriber` is used in tests.

### 4.3 Deterministic analyser (`analysis/`)

This is a pure function `analyse(transcript) -> AnalysisResult`, with no I/O. It produces **metrics** (name → value) and **findings** (kind, term, word span, confidence).

| Area | Output |
|---|---|
| Timing | `duration_s`, `speaking_time_s`, `wpm`, `pauses_gt_1s`, `pauses_gt_2s`, `longest_pause_s`, `time_to_first_word_s` |
| Fillers (certain) | "um", "uh", "er", "erm", "hmm", "ah" → findings with `confidence=high`; `fillers_certain_per_min` |
| Fillers (possible) | "like", "so", "basically", "actually", "literally", "right", "you know", "I mean", "kind of", "sort of", "okay" → findings with `confidence=candidate`; `fillers_candidate_per_min` |
| Hedges | "I think", "maybe", "probably", "just", "I guess", "sort of", "kind of" → findings; `hedges_per_min` |
| Repetition | immediate repeats ("I I"), restarts (a phrase begun and abandoned), and overused content words/bigrams (frequency above a threshold relative to length) → findings; `repetition_count` |
| Vocabulary | `unique_words`, `mtld` (lexical diversity), `uncommon_word_ratio` (via `wordfreq`, Zipf < 3.5) |
| Structure | `avg_sentence_words` (sentences split on the transcriber's punctuation; on pauses > 0.7s only when a transcript has none), and repeated sentence starters ("So…", "And…") → findings |

The term lists live in a single editable data file (`analysis/lexicon.toml`), not in code.

### 4.4 Coach (`coach/`)

```python
class CoachProvider(Protocol):
    name: str
    model: str
    def review(self, request: ReviewRequest) -> ReviewResponse: ...
```

**`ClaudeCodeProvider`** runs:

```
claude -p --model opus --output-format json --json-schema <schema> \
       --no-session-persistence  (tools disabled)
```

The prompt goes in on stdin. Timeout is 180 s. The response is validated with Pydantic, with one retry on failure.

**ReviewRequest** (rendered into the prompt from `coach/prompts/review.md`):
- the topic (prompt, format, familiarity)
- the transcript, with word indices and pause markers inline (e.g. `[⏸1.8s]`)
- the Python `AnalysisResult`, explicitly framed: *"automated first pass — rule-based heuristics; expect false positives and misses; use as evidence, not as truth"*
- the current coach notebook
- the trend digest (§4.5)
- the last 5 session summaries: gist, focus, whether the focus was followed
- yesterday's focus
- if this is a retry: the previous attempt's review

**ReviewResponse** (JSON schema):

```
finding_verdicts:  [{finding_id, verdict: confirmed|rejected, note?}]
added_findings:    [{kind, term, start_idx, end_idx, note}]
gist:              string (≤ 2 sentences)
issues:            [{title, quote, start_idx, end_idx, why, better_version}]   (2–3)
strengths:         [{title, quote?, note}]                                     (1–2)
progress:          string (references trend numbers; empty if < 3 sessions)
focus_followed:    yes|partly|no|n/a
focus_next:        {title, instruction}
suggestions:       [{original, suggested}]   (word/phrase upgrades)
rubric:            {clarity, structure, concision, vocabulary, confidence, fluency}  (1–5)
notebook:          string (full rewritten notebook, ≤ 600 words)
```

The rubric anchors (what a 1, 3 and 5 look like for each dimension) are defined in the prompt so that scores stay stable across sessions.

Future providers (`AnthropicAPIProvider`, `OpenAICompatibleProvider` for OpenAI and Ollama) implement the same protocol. Tests use `FakeCoachProvider`.

### 4.5 Memory (`memory/`)

There are three layers:

1. **Exact record:** the database (§6). It is never edited after the fact.
2. **Trend digest:** computed by Python. It holds weekly averages of the key metrics for the last 8 weeks, plus all-time first-week vs. last-week values, per-word filler counts and focus follow-through rate. Claude receives these as facts, so its "you've improved" claims rest on real numbers.
3. **Coach notebook:** about one page of Markdown that Claude rewrites after each review. It covers persistent habits (with the date each was first seen), wins, the current focus, what has been tried and what worked. Every version is stored in `notebook_versions`, and `data/notebook.md` mirrors the latest. It is plain text, so it works with any provider.

### 4.6 Worker (`worker/`)

- An in-process queue that processes one session at a time: `recorded → transcribing → analysing → done`. A session can also end at `coach_pending` (the coach was unreachable; Python results are saved) or `failed` (transcription error; the audio is kept).
- On startup, any session left mid-pipeline is re-queued.
- `POST /api/sessions/{id}/retry` re-runs from the failed stage.

### 4.7 API (`api/`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | ffmpeg, model downloaded and loaded, `claude` installed and logged in, data folder writable |
| GET | `/api/today` | today's topic, yesterday's focus, streak, today's sessions |
| POST | `/api/today/skip` | skip and get the next topic |
| POST | `/api/sessions` | multipart audio + `topic_id` + optional `parent_session_id` → `{id}` |
| GET | `/api/sessions/{id}` | status plus everything that's ready (transcript, findings, metrics, review) |
| POST | `/api/sessions/{id}/retry` | re-run the failed or pending stage |
| GET | `/api/sessions` | list with filters (date range, format, domain), sorting and pagination |
| GET | `/api/sessions/{id}/audio` | stream the original audio |
| GET | `/api/stats?range=2w\|3m\|all` | all stats-page datasets in one payload |
| GET | `/api/notebook` | current notebook + version list |
| GET | `/api/notebook/versions/{id}` | one past version |
| GET/PUT | `/api/settings` | prep length, recording limits, provider and model, transcriber |

---

## 5. Daily session flow

1. **Today.** A topic card (prompt, domain/format/familiarity tags, primer if `new`), yesterday's focus shown prominently, the streak, and **Prep (5:00)**, **Speak now** and **Skip** buttons.
2. **Prep (optional).** A countdown you can end early, and a scratchpad for notes that is cleared when recording begins, so you speak from memory.
3. **Record.** A 3-2-1 countdown, then a live timer and level meter. Markers at 1:00 (minimum) and 2:00 (target), with an automatic stop at 3:00. Afterwards: playback, then **Submit** or **Redo** (discarded, not stored). A recording under 20 s triggers a warning with "submit anyway" or "redo".
4. **Processing.** Live stages: Transcribing → Analysing → Done.
5. **Feedback.**
   - the gist
   - issues (quote → why → better version)
   - strengths
   - progress
   - tomorrow's focus
   - a numbers row (duration, WPM, fillers/min, longest pause)
   - an **annotated transcript**: findings highlighted by kind, with hover showing Python's flag and Claude's verdict, and **click any word to play audio from that moment**
6. **Try again (optional).** Re-record the same topic as attempt 2, linked to the original. Its review focuses on whether the first round's feedback was applied.

Multiple attempts per day are allowed. The streak counts days with at least one completed session.

---

## 6. Data model

**Files**

```
data/
├── diction.db
├── notebook.md
└── audio/2026-11-09_s0042.webm
```

**Tables** (SQLite, accessed through the standard-library `sqlite3` module and a thin repository layer; numbered migrations `store/migrations/001_init.sql`, … applied on startup):

| Table | Columns (key ones) |
|---|---|
| `topic_log` | date, topic_id, action (`shown`/`skipped`/`done`), at |
| `sessions` | id, date, topic_id, attempt, parent_session_id, audio_path, duration_s, status, error, transcriber, provider, model, created_at |
| `transcripts` | session_id, text, words_json, language |
| `findings` | id, session_id, source (`python`/`llm`), kind, term, start_idx, end_idx, confidence, verdict (`confirmed`/`rejected`/`added`/null), note |
| `metrics` | session_id, name, value, source (`python`/`llm`): long format |
| `reviews` | session_id, response_json, focus_next_title, focus_next_instruction, focus_followed, created_at |
| `suggestions` | id, session_id, original, suggested, adopted_count, first_adopted_session_id |
| `notebook_versions` | id, session_id, content, created_at |

LLM rubric scores and confirmed filler counts are written into `metrics` with `source='llm'`, so every chart reads from one table. Suggestion adoption is updated by Python after each new transcript: a whole-word, lemma-aware match on `suggested`.

---

## 7. Stats page

There is one range switch (2 weeks / 3 months / all), and every chart uses Observable Plot.

1. **Overview:** current and longest streak, total sessions, total minutes spoken, and a calendar heatmap.
2. **Trends:** small multiples, each showing per-session points plus a 7-session rolling mean:
   - fillers/min as two lines (Python candidates vs. Claude-confirmed)
   - WPM
   - pauses
   - hedges/min
   - MTLD
   - the six rubric dimensions
3. **Fillers and crutch words:** per-term usage over time, plus **Retired** (dropped off) and **Rising** (newly creeping in) lists.
4. **Vocabulary:** first-time words, words overused across sessions, and **suggestion adoption** ("suggested 'pivotal' on Oct 3, used 4 times since").
5. **Focus tracker:** every focus with its followed/partly/not verdict, and the follow-through rate.
6. **By format and domain:** mean rubric scores per format and per domain, and the average retry uplift.
7. **Session browser:** a sortable, filterable table; each row opens that session's feedback view.

---

## 8. UI and visual design

The bar: **it should look distinctive and feel delightful to use every day**, with no generic dashboard template look.

**Proposed direction: "a speaker's journal."** Editorial, calm and focused, a cross between a beautifully typeset notebook and a recording studio.
- **Palette:** warm paper off-white and near-black ink in light mode, deep "night ink" in dark mode, one confident accent (an ember or vermilion) reserved for recording state and key highlights. Finding kinds get distinct but harmonious highlight tones. Colors are tokens with full dark-mode support that follows the system setting.
- **Type:** an expressive serif for the daily topic and headings (it reads like the day's journal entry), a clean humanist sans for the UI, and a monospace face for numbers, timers and stats.
- **Today:** the topic is the hero, set large like a page title, with yesterday's focus as a margin note beside it.
- **Record:** a full-focus mode where everything else fades. A voice-reactive visual (a breathing ring or waveform) and a timer arc with the 1:00 and 2:00 marks make it clear the mic is live and where you are.
- **Feedback:** reads like a coach's annotated page. The transcript has marginalia-style highlights, and issues are laid out as quote → better version.
- **Stats:** dense but quiet, in the style of small multiples. Annotations call out notable changes.
- **Motion:** purposeful and subtle (stage transitions, the recording pulse). Respects `prefers-reduced-motion`.
- **Usability:**
  - keyboard shortcuts: Space to start/stop, R to redo, Enter to submit
  - WCAG AA contrast, with finding kinds distinguished by underline style as well as color
  - responsive down to narrow window widths
  - empty states that teach (e.g. what the stats page will show after the first week)

**Process:** before the frontend screens are built, the implementation runs a **design-exploration step**: 2–3 distinct visual directions mocked up for the Today, Record and Feedback screens. The user picks one (or mixes), and that choice becomes the design system (tokens, type and components) that all later screens use.

---

## 9. Error handling

| Situation | Behaviour |
|---|---|
| Dependency missing (ffmpeg, model, `claude` login, data folder) | The health panel on launch shows a plain-English fix; recording is disabled until resolved |
| Mic blocked or silent | The level meter shows it before recording starts, with permission instructions |
| Recording < 20 s | Warning: "submit anyway" or "redo" |
| Transcription error | Session marked `failed`, audio kept, **Retry** offered |
| Coach timeout, non-zero exit or schema-invalid reply | One automatic retry → `coach_pending` with Python results shown and a **Re-run review** button |
| App closed mid-pipeline | Unfinished sessions are re-queued on startup |
| Upload failure | The client keeps the recording blob and offers to retry the upload |

---

## 10. Testing

- **Analyser:** TDD against hand-labelled fixture transcripts, including ambiguous cases ("I'd like to", "so far so good", "just in time"). Fully deterministic.
- **Picker:** a seeded determinism test, no-repeat test, balance across tags over 60 simulated days, weakness boost, and the avoidance floor.
- **Coach:** `FakeCoachProvider` tests for prompt assembly, schema validation, retry, the `coach_pending` path, notebook versioning and suggestion adoption. An **opt-in** live test (`-m live`) calls the real `claude` once.
- **Transcriber:** `FakeTranscriber` for pipeline tests. An **opt-in** test on a real sample WAV asserts that the fillers survive and the timestamps are monotonic.
- **Store:** migrations from empty, repository round-trips.
- **API:** Robyn endpoint integration tests with fakes injected.
- **Frontend:** Vitest for components and stores. One **Playwright** end-to-end test drives the full flow (today → record → feedback) using Chrome's `--use-fake-device-for-media-stream` with a WAV file.
- **Manual check** of each milestone in the browser pane before it's marked done.

---

## 11. Tooling and repo

- **Python:** uv, ruff (lint and format), pytest.
- **Frontend:** pnpm, Vite, svelte-check, Vitest, Playwright, Prettier.
- **`Makefile`:** `make setup`, `make dev`, `make test`, `make build`, `make lint`.
- **`config.toml`:** data_dir, transcriber, provider, model, prep_seconds, min/target/max recording seconds.
- **README:** what it is, screenshots, setup, how to add a provider or transcriber, and a note that CrisperWhisper 2.0's weights come under the nyra health Non-Commercial Research License, which also covers the model's outputs (the transcripts).
- **License:** MIT.
- **GitHub:** the repo is created and pushed only with the user's go-ahead.

---

## 12. How the work gets done

- **The main agent acts only as the orchestrator.** It dispatches every implementation task to a fresh **implementer subagent**, following the `superpowers:subagent-driven-development` workflow, and does not write product code itself.
- **Every task is reviewed.** After an implementer finishes, a separate **reviewer subagent** checks it for spec compliance and code quality. Issues loop back to an implementer until the reviewer passes it.
- **Every milestone gets a broader review** (`superpowers:requesting-code-review`) before the next milestone starts, plus a manual run of the app.
- **Independent tasks run in parallel subagents** where they touch different files, e.g. writing the topic bank alongside building the analyser.
- **The user is in the loop** for the M0 transcription result, the M5 design-direction choice and the end of each milestone.

## 13. Milestones

| # | Milestone | Done when |
|---|---|---|
| M0 | **Transcription spike:** CrisperWhisper MLX on 3–4 of the user's own recordings | Fillers preserved, timestamps sane, speed acceptable; fallback chosen if not |
| M1 | **Skeleton:** repo, uv/Robyn app, SvelteKit app, Makefile, config, migrations, `/api/health` | `make dev` serves a page showing a live health status |
| M2 | **Topics:** bank written and reviewed, picker, `/api/today`, skip | Today's topic is stable across refreshes; picker tests pass |
| M3 | **Pipeline:** upload, ffmpeg, transcriber, worker, statuses, recovery | An uploaded file becomes a stored transcript |
| M4 | **Analyser:** deterministic metrics and findings | Fixture tests pass; results stored |
| M5 | **Design exploration:** 2–3 directions for Today/Record/Feedback | User picks a direction; tokens and components set up. Can run in parallel with M2–M4 |
| M6 | **Coach and memory:** provider, prompt, schema, notebook, digest, suggestions | A real review is stored end to end; `coach_pending` path works |
| M7 | **Core screens:** Today, Prep, Record, Processing, Feedback, Try again | A full daily session works in the browser |
| M8 | **Stats page** | All seven sections render with real data and informative empty states |
| M9 | **Finish:** Playwright end-to-end test, README with screenshots, polish, publish (with OK) | All tests green; repo ready on GitHub |

---

## 14. Risks

- **Robyn's maturity.** A smaller ecosystem and possible rough edges, e.g. multipart uploads or background tasks. *Mitigation:* the M1 skeleton exercises upload, static serving and a background thread early. The HTTP layer is thin, so swapping to FastAPI later would be cheap.
- **CrisperWhisper quality or licensing.** *Mitigation:* the M0 spike, the swappable `Transcriber`, and the README license note.
- **`claude -p` latency or availability.** *Mitigation:* async pipeline, timeout and retry, and the `coach_pending` fallback.
- **LLM scoring drift across sessions.** *Mitigation:* rubric anchors in the prompt, and charts that pair LLM scores with deterministic Python metrics.
- **Safari MediaRecorder quirks.** *Mitigation:* accept any container the browser produces, since ffmpeg normalises it, and the E2E test runs in Chrome.

## 15. Later

- Monthly letter from the coach.
- Generating more topics with the LLM once the bank runs low.
- More providers: the Anthropic API, OpenAI-compatible APIs and Ollama.
- A macOS reminder via a launchd job.
- A Tauri desktop wrapper.
- Optional cloud sync.
