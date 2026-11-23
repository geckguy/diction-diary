# Diction Diary — Plan 2: Screens, Stats and Finish (M7–M9) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the Plan 1 backend into the daily app. That means the Today, Record, Feedback, History, Stats, Notebook and Settings screens; the API routes they need; a Playwright end-to-end test; a README; and a publish once the user gives the OK.

**Architecture:** There are two lanes.
- **Backend lane (sequential).** It adds settings, the session list, notebook versions, the stats API and upload/playback fixes to the existing Robyn handlers. Every route goes through `api/handlers.py` (plain functions) and `api/routes.py` (Robyn glue), so these tasks run one after another.
- **Frontend lane.** It builds the SvelteKit screens against the JSON shapes pinned in this plan's Interfaces blocks, testing with a mocked `fetch` until the backend lane merges.
- Charts use Observable Plot. All styling comes from the Plan 1 design system.

**Tech Stack:** Python 3.13, uv, Robyn 0.88, sqlite3, pytest, ruff. SvelteKit 3 (Svelte 5 runes, adapter-static SPA), TypeScript, Tailwind v4, Vitest, `@observablehq/plot`, Playwright, pnpm.

**Spec:** `docs/superpowers/specs/2026-11-09-diction-diary-design.md`, especially §4.7 API, §5 flow, §7 stats, §8 UI and §9 errors. The design system is `docs/design-system.md`. Plan 1 is `docs/superpowers/plans/2026-11-09-diction-diary-core.md`.

**Layout reference:** the chosen mock for direction A covers Today, Record and Feedback. It was deleted in Task 16 but lives in git:
- `git show bb87d99:web/src/lib/design/DirectionA.svelte`
- `git show bb87d99:web/src/lib/design/fixtures.ts`

Screenshots are in `.superpowers/sdd/2026-11-09-diction-diary-core/design-shots/a2-d3-desktop-dark.png` and `a2-desktop-light.png`; they exist only in the main checkout. The type is A2 "press" and the dark theme is d3.

## Global Constraints

- All of Plan 1's Global Constraints still hold: statuses, formats, domains, rubric dimensions, metric names, transcript token conventions, the local-date clock, no attribution lines in commits, no push without an OK, and ruff clean at the end of every task.
- **Never touch `./data`.** Every manual run, seed and E2E run uses a scratch `data_dir`, written through a `--config` file in the scratchpad or `tmp_path`.
- **Tests never call the real `claude` or load the real model.** Use `--dev-fakes`, `FakeCoachProvider` or `FakeTranscriber`. Only `-m live` tests may call real tools.
- **The Host guard.** The backend accepts only `127.0.0.1:<port>` or `localhost:<port>` as Host, and rejects non-GET requests whose Origin is foreign. Playwright, httpx and the browser pane must use `http://127.0.0.1:<port>`.
- **Robyn keeps one startup handler per event.** Extend `build_app`'s `on_startup`; never call `app.startup_handler` again.
- **JSON errors everywhere under `/api`.** Every error body is `{"error": code}`, plus `"field"` where this plan says so. Unknown `/api/*` paths return a JSON 404 for GET, POST, PUT, PATCH and DELETE, and so do the bare `/api` and `/api/`.
- **Screens use only tokens and `#lib/ui` components.** No raw hex values, and no font other than the four in `docs/design-system.md`. Finding kinds are always told apart by line style as well as colour. Every screen with highlights shows the Legend.
- **Motion respects `prefers-reduced-motion`** through `#lib/ui/motion.svelte.ts`. Stage transitions, the countdown and the recording pulse go still when reduced motion is on.
- **Copy rules.** UI text is plain English and sentence case. Give no generic mic or room advice: say what was measured, such as "No sound from the microphone for 3 seconds", and nothing more.
- **Recording limits come from `GET /api/settings`,** never from constants in the frontend.
- **Node.** Support Node 24 LTS (`.nvmrc` holds `24`). The user's Node 23 must keep working; `engineStrict` stays false.
- **Frontend test hygiene.** Stub `fetch` and other globals with `vi.stubGlobal` and restore them with `vi.unstubAllGlobals()` in `afterEach`.
- **Imports.** In the web app, import with `#lib/...` and include the file extension.

## Review Focus

1. **Keyboard shortcuts while typing.** Space, R and Enter must do nothing when focus is in the prep scratchpad, a form field or a select. Typing "R" in a note must never throw away a recording. This is pinned in Task 8.
2. **Recording edge cases:**
   - mic permission denied;
   - no `MediaRecorder`;
   - Safari's `audio/mp4` blob;
   - a blob with an empty `type`;
   - an upload that fails.

   The user is never left stuck, and never loses the take: the blob is kept and the upload can be retried. The backend accepts the file by sniffing its bytes. This is pinned in Tasks 3 and 8.
3. **Feedback for sessions that aren't `done`:**
   - `no_speech`;
   - `coach_pending`, where verdicts are null;
   - `failed` with `transcription` or `internal`;
   - reloading the page mid-pipeline.

   Each has a clear state and the right single action. This is pinned in Task 9.
4. **Stats with almost no history:** 0, 1 or 2 sessions, and everything on one day. There must be no division errors or `NaN`; rates are `null`, lists are empty, and each chart shows its teaching empty state. This is pinned in Tasks 4 and 12.
5. **A bad settings PUT:**
   - malformed JSON;
   - an unknown key;
   - a wrong type, including a bool where an int is expected;
   - `max < target`.

   Each gets a 400 naming the field, and nothing is stored. A valid model or effort change applies to the next review without a restart. This is pinned in Task 1.

## Decisions this plan makes (flagged for the user's review)

1. **Settings live in SQLite.** Migration `002_settings.sql` adds a key/value table. Stored values override `config.toml`.
   - Editable keys: `model`, `effort`, `prep_seconds`, `min_record_seconds`, `target_record_seconds`, `max_record_seconds` and `short_warning_seconds`.
   - Read-only in the UI: `provider` and `transcriber`. Each has only one real choice, and switching the transcriber means reloading a 1.6 GB model, so they stay in `config.toml` and need a restart.
   - Model and effort apply live: the coach object's attributes are updated, and `ClaudeCodeProvider.build_command` reads them for each review.
2. **Health gating departs slightly from spec §9.** Recording is disabled until ffmpeg, the data folder and the speech model pass. A failing `claude` login only shows a warning: the session still gets its transcript and analysis, and it ends `coach_pending` with a **Re-run review** button.
3. **Recovering from a model error.** `POST /api/model/load` restarts a failed or missing model load, and the health panel shows a **Try loading again** button.
4. **The record flow follows the spec, not the mock.** The flow is:
   - optional Prep;
   - a 3-2-1 countdown;
   - recording, with a **Stop** button and R to redo;
   - a review with playback;
   - **Submit** or **Redo**.

   The mock's single "Stop and submit" button is not used.
5. **One rule for counting fillers.** A finding counts unless its verdict is `rejected`. That covers python findings that are confirmed or not yet reviewed, and llm findings that the coach added. The rule is already used for `llm_fillers_confirmed_per_min`, and the digest now uses it too, which fixes the M6 minor.
6. **Showing the transcript:**
   - `[UM]` and `[UH]` show as "um" and "uh".
   - `[breath]` and `[laughter]` show as muted, small words in parentheses.
   - A pause of 1.0 s or more shows as a small mono marker, e.g. `·1.8s`.
   - Overlapping findings collapse into one mark, styled by the first kind in this order: filler, restart, repetition, hedge, starter, overused, other. The hover or focus note lists every finding on the span.
   - A null verdict shows in a third state, "not reviewed".
   - Rejected findings are hidden behind a "Show dismissed marks" toggle.
   - An issue with null spans shows its quote without a link into the transcript.
7. **Audio seeking.** Task 3 opens with a check in the browser pane. The default, if the check is inconclusive, is to remux WebM in the pipeline with `ffmpeg -c copy` (which writes the duration and cues) and to play from a Blob URL.
8. **The Notebook screen** (`/notebook`) is what uses `GET /api/notebook/versions/{id}`.

## Deferred minors from Plan 1 (triage)

**Taken in:**
- T4 404s and charset → Task 1.
- T2 min ≤ target ≤ max validation → Task 1.
- T9 no recovery after a failed load → Task 3.
- T12 the fake coach's verdict ids are hard-coded → Task 3: `FakeCoachProvider` echoes the request's finding ids.
- T15 (6) the upload writes the file under the Repo lock → Task 3.
- M6 filler rule → Task 4.
- From T5:
  - `request()` drops the default headers and calls `res.json()` on a 204 → Task 5;
  - the proxy target is hardcoded to 8765 → Task 5;
  - `engines` and `.nvmrc` → Task 5;
  - tests replace `globalThis.fetch` without restoring it → Task 5;
  - an `ApiError` shows as "Could not reach the server" → Task 6.
- T5 scaffold leftovers (`web/README` says npm, `.vscode`, the Svelte favicon, the npm `test` script) → Task 14.
- From T16, all to Task 6:
  - the Tag mark asks for weight 600 (use 500);
  - the layout comment about subsets is wrong;
  - Highlight announces its note twice;
  - ThemeToggle's `storageKey` prop vs the pre-paint key (remove the prop and use one exported constant);
  - dark `--k-restart` equals `--ok` (pick a new dark restart hue that passes the contrast test);
  - there is no Legend component;
  - the LevelRing docs say "four shades" (there are five);
  - `docs/design-system.md` isn't checked by prettier;
  - unused exports (`prefersReducedMotion`; `kindInfo.line` and `meaning` are now used by the Legend).

**Dropped, and why:**
- Task 1 spike nits: the spike is finished.
- Test-only nits in T3, T6a, T7, T8, T10, T11, T13, the M1–M4 fix and the M6 fix: these are tests of code that is already reviewed, and they carry no user risk.
- T6b topic wording: content polish, which can happen any time.
- T14 fsync and stem: negligible for a local app.
- T15 (5), (7) and (8): internal API shape, with no user effect.
- M6: `focus_follow_rate` counting attempts; the `no_speech` 409 message (the UI reads `session.error`); the snapshot read.
- T16: Tailwind name collisions (harmless); light `--k-other` equals `--ink-3` (on purpose: "other" is muted).

---

## How this plan is executed

- **Process.** The process is subagent-driven development. The controller coordinates and does not implement.
  - Implementers are Opus subagents at medium effort.
  - Sonnet takes docs-only and one-file tasks, and the scoped re-reviews of small fixes.
  - Each task runs implementer → reviewer → fix loop, with at most 5 rounds, each with a scoped re-review.
  - Rulings and deferred minors go in `.superpowers/sdd/2026-11-23-diction-diary-screens/progress.md`.
- **Lanes:**
  - **Lane A (backend)** runs Tasks 1 → 2 → 3 → 4 on branch `plan2`, in the main checkout.
  - **Lane B (frontend)** runs Tasks 5 → 6 → 7 → 8 → 9 in its own worktree, on branch `plan2-web`, cut from `plan2` at its start. It merges into `plan2` after Task 9's review, and after Lane A has finished.
  - Tasks 10–14 then run on `plan2`.
- **Milestone reviews** use `superpowers:requesting-code-review`:
  - **M7** after Task 9 is merged;
  - **M8** after Task 12;
  - **M9** after Task 14.
- **Human gates.** Send screenshots with `SendUserFile`, at desktop 1280 px and narrow 400 px, in light and dark.
  - After Task 9: Today, Record (prep, recording and review states) and Feedback.
  - After the M7 review: **the user records one real session through the UI**, with the real model and real `claude`, against a scratch `data_dir`.
  - After Task 12: Stats, History, Notebook and Settings, on seeded history.
  - Task 13: before any Playwright browser download.
  - Task 15: merging and publishing.
- **Manual checks** run in the browser pane against `uv run diction-diary serve --config <scratch>/config.toml` (add `--dev-fakes` unless the check is a real one). Stop the server with `kill -INT <python pid>`. Real `claude` needs the controller's sandbox disabled.

## File Structure

```
src/diction_diary/
  store/migrations/002_settings.sql   settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)  -- JSON-encoded value
  settings.py                         Settings, SettingsService, SettingsError
  stats/__init__.py, stats/build.py   build_stats() and its section helpers
  devtools/seed.py                    seed_history(): synthetic multi-week history for screenshots and E2E
  transcribe/audio.py                 + sniff_audio(), remux_webm()
  api/handlers.py, api/routes.py      + settings, session list, notebook version, stats, model load
  models.py                           + counts_as_usage()
web/
  .nvmrc                              24
  playwright.config.ts, e2e/          the end-to-end test
  src/lib/api.ts                      typed client for every endpoint
  src/lib/health.svelte.ts            the health poll loop, moved out of the old +page.svelte
  src/lib/ui/Legend.svelte            the finding-kind legend
  src/lib/ui/Chart.svelte             wrapper around Observable Plot (theme- and width-aware)
  src/lib/record/recorder.svelte.ts   mic, MediaRecorder and level meter, behind an injectable env
  src/lib/record/flow.ts              the record screen's state machine and key map (pure)
  src/lib/feedback/marks.ts           transcript segmentation (pure)
  src/routes/+layout.svelte           header nav (hidden on /record), ThemeToggle
  src/routes/+page.svelte             Today (with the health gate)
  src/routes/record/+page.svelte      Prep → countdown → record → review → upload
  src/routes/sessions/[id]/+page.svelte  Processing + Feedback
  src/routes/history/+page.svelte, stats/+page.svelte, notebook/+page.svelte, settings/+page.svelte
README.md, LICENSE
```

---

## M7a — Backend lane (Lane A)

### Task 1: Settings API and JSON 404s for every method

**Files:**
- Create: `src/diction_diary/store/migrations/002_settings.sql`, `src/diction_diary/settings.py`, `tests/test_settings.py`
- Modify:
  - `store/repo.py` (`get_settings() -> dict[str, object]`, `put_settings(values: dict[str, object]) -> None`, values JSON-encoded);
  - `config.py` (export `EFFORTS = _EFFORTS`);
  - `app.py` (`AppDeps.settings: SettingsService | None = None`);
  - `api/handlers.py` (`ApiError` gains `field: str | None = None`; `get_settings` and `put_settings`);
  - `api/routes.py`: the error body includes `field` when it is set. Add `GET` and `PUT /api/settings`. Add catch-alls for PUT, PATCH and DELETE on `/api/*rest`, and JSON 404s for `GET /api` and `GET /api/`. Add `; charset=utf-8` to text, HTML, JS and CSS responses.
  - `__main__.py`: build `SettingsService`, call `apply_to(coach)` before the worker starts, for both `serve` and `process`.
- Test: `tests/test_settings.py`, `tests/integration/test_settings_api.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Settings` with the fields `model: str`, `effort: str`, `prep_seconds: int`, `min_record_seconds: int`, `target_record_seconds: int`, `max_record_seconds: int` and `short_warning_seconds: int`.
  - `class SettingsError(Exception)` with `.code` (`"unknown_setting"` or `"invalid_setting"`) and `.field: str`.
  - `class SettingsService(repo: Repo, config: Config)` with:
    - `.get() -> Settings`, which is `config` overridden by the stored values;
    - `.update(patch: dict) -> Settings`, which validates the whole patch first, then stores it, then calls `apply_to` on the coach it was given;
    - `.apply_to(coach) -> None`, which sets `coach.model` and `coach.effort` where the coach has those attributes, and remembers the coach for later updates;
    - `MODEL_CHOICES = ("opus", "sonnet", "haiku")`. `config.model` is also allowed when it is not in this list.
  - **Validation** (ints only; bools are rejected):
    - `prep_seconds` 0–900, where 0 hides Prep;
    - `min_record_seconds` 10–600;
    - `target_record_seconds` 10–600;
    - `max_record_seconds` 30–600;
    - `min ≤ target ≤ max`;
    - `short_warning_seconds` 5 up to `min_record_seconds`;
    - `effort` in `EFFORTS`;
    - `model` in the choices.
  - `GET /api/settings` →
    ```json
    {"settings": {"model": "opus", "effort": "medium", "prep_seconds": 300, "min_record_seconds": 60,
                  "target_record_seconds": 120, "max_record_seconds": 180, "short_warning_seconds": 20},
     "fixed": {"provider": "claude_code", "transcriber": "crisper_turbo"},
     "choices": {"model": ["opus", "sonnet", "haiku"], "effort": ["low", "medium", "high", "xhigh", "max"]}}
    ```
  - `PUT /api/settings` takes a JSON object with any subset of the `settings` keys and returns 200 with the same shape as GET. Errors are 400:
    - `{"error": "bad_json"}`, also when the body isn't an object;
    - `{"error": "unknown_setting", "field": k}`;
    - `{"error": "invalid_setting", "field": k}`.

- [ ] **Step 1: Write the failing tests.**

```python
def test_defaults_come_from_config(svc): assert svc.get().model == "opus" and svc.get().max_record_seconds == 180
def test_update_persists_across_instances(repo, config): SettingsService(repo, config).update({"effort": "high"}); assert SettingsService(repo, config).get().effort == "high"
def test_update_applies_to_coach_live(svc):
    coach = ClaudeCodeProvider(runner=fake_runner); svc.apply_to(coach); svc.update({"model": "sonnet", "effort": "low"})
    cmd = coach.build_command({}); assert cmd[cmd.index("--model") + 1] == "sonnet" and cmd[cmd.index("--effort") + 1] == "low"
@pytest.mark.parametrize("patch,field", [({"max_record_seconds": 100}, "max_record_seconds"),   # < target 120
    ({"effort": "huge"}, "effort"), ({"prep_seconds": True}, "prep_seconds"), ({"model": "gpt"}, "model"),
    ({"short_warning_seconds": 90}, "short_warning_seconds")])
def test_invalid_rejected_and_nothing_stored(svc, patch, field):
    with pytest.raises(SettingsError) as e: svc.update({"effort": "low", **patch})
    assert e.value.field == field and svc.get().effort == "medium"
def test_unknown_key(svc): ...                                   # {"color": 1} → code unknown_setting, field color
def test_stored_config_model_outside_choices_still_valid(repo): ...  # config.model="claude-opus-5-5" → GET choices include it
```

Integration tests (dev-fakes server):

```python
def test_put_then_get(live_server): r = httpx.put(f"{live_server}/api/settings", json={"prep_seconds": 120}); assert r.status_code == 200 and httpx.get(...).json()["settings"]["prep_seconds"] == 120
def test_put_bad_json(live_server): assert httpx.put(..., content=b"{nope", headers={"Content-Type": "application/json"}).json() == {"error": "bad_json"}
def test_put_invalid_field(live_server): assert httpx.put(..., json={"max_record_seconds": 5}).json() == {"error": "invalid_setting", "field": "max_record_seconds"}
@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_unknown_api_json_404(live_server, method): r = httpx.request(method, f"{live_server}/api/nope"); assert r.status_code == 404 and r.json() == {"error": "not_found"}
@pytest.mark.parametrize("path", ["/api", "/api/"])
def test_bare_api_json_404(live_server, path): ...
def test_html_has_charset(live_server): assert "charset=utf-8" in httpx.get(f"{live_server}/").headers["content-type"]
```

- [ ] **Step 2: Run** `uv run pytest tests/test_settings.py tests/integration/test_settings_api.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** as specified above. `routes.py` passes `request.body` (a str) to `handlers.put_settings(deps, body)`, which runs `json.loads` itself.
- [ ] **Step 4: Run** `uv run pytest && uv run ruff check && uv run ruff format --check`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: settings api with live coach model and effort`.

### Task 2: Session list and notebook versions

**Files:**
- Modify: `store/repo.py` (the queries; all SQL stays in repo.py), `api/handlers.py`, `api/routes.py`
- Test: `tests/test_sessions_list.py`, `tests/integration/test_sessions_api.py` (extended)

**Interfaces:**
- `GET /api/sessions` takes these query parameters, all optional:
  - `from` and `to`: `YYYY-MM-DD`, inclusive;
  - `format` and `domain`: values from the bank;
  - `status`;
  - `sort`: one of `date` (the default), `duration`, `wpm`, `fillers` or `score`;
  - `order`: `asc` or `desc` (the default);
  - `page`: 1-based, default 1;
  - `per_page`: 1–100, default 25.

  It returns:
  ```json
  {"items": [{"id": 7, "date": "2026-11-23", "attempt": 1, "parent_session_id": null, "status": "done",
              "duration_s": 109.2, "topic": {"id": "t0412", "prompt": "…", "format": "opinion", "domain": "philosophy"},
              "wpm": 151.0, "fillers_per_min": 2.4, "rubric_mean": 3.5}],
   "total": 1, "page": 1, "per_page": 25}
  ```
  - `fillers_per_min` is `llm_fillers_confirmed_per_min`, or `null` when there is none.
  - `rubric_mean` is the mean of the `rubric_*` values present, or `null`.
  - `topic` is `null` when the topic has left the bank.
  - Ties sort by `id` descending. Nulls sort last whatever the order.
  - Format and domain are filtered in Python through the bank, because topics aren't in the DB.
  - Any bad parameter gets `400 {"error": "bad_query", "field": name}`.
- `GET /api/notebook/versions/{id}` → `{"id", "session_id", "created_at", "content"}`, or a 404 `not_found`.

- [ ] **Step 1: Write the failing tests:**
  - `test_list_filters_by_date_format_domain`
  - `test_list_sorts_nulls_last_both_orders`: a coach_pending session has no rubric, so it sorts last for `sort=score` in both orders.
  - `test_list_paginates`: 30 sessions, `per_page=25`, `page=2` → 5 items, `total` = 30.
  - `test_list_bad_query`, parametrized over `from=2026-13-01`, `per_page=0`, `per_page=101`, `sort=nope`, `page=-1` and `format=poetry`, each giving `field`.
  - `test_list_empty`: `{"items": [], "total": 0, "page": 1, "per_page": 25}`.
  - `test_notebook_version_found_and_404`.
- [ ] **Step 2: Run** `uv run pytest tests/test_sessions_list.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Register `GET /api/sessions` next to the existing session routes, under the same `deps.today and deps.worker` guard.
- [ ] **Step 4: Run** `uv run pytest && uv run ruff check && uv run ruff format --check`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: session list and notebook version routes`.

### Task 3: Upload sniffing, seekable playback, model reload, fake coach realism

**Before dispatch (controller):** run the seek check that Decision 7 calls for.
1. Make a MediaRecorder-style file:
   ```bash
   ffmpeg -f lavfi -i sine=d=60 -c:a libopus -live 1 -f webm x.webm
   ```
2. Serve it from a scratch `--dev-fakes` server as a session's audio.
3. In the browser pane:
   - play it from `/api/sessions/{id}/audio`, set `currentTime = 30`, and read back `currentTime` and `duration`;
   - then do the same from a `fetch → Blob → URL.createObjectURL` source;
   - then repeat both after a `ffmpeg -c copy` remux.
4. Record the four results in the ledger, and give the implementer whichever approach passes. The default, as Decision 7 says, is to remux plus a Blob URL.

**Files:**
- Modify:
  - `transcribe/audio.py`: `sniff_audio(data: bytes) -> str | None`, and `remux_webm(path: Path) -> None`;
  - `api/handlers.py`: `create_session` sniffs first, and writes the file outside the transaction;
  - `worker/pipeline.py`: remux after a successful `to_wav`. A failure is logged and is not fatal;
  - `app.py`: `AppDeps.load_model: Callable[[], None] | None = None`;
  - `api/routes.py`: `POST /api/model/load`, registered only when `deps.load_model` is set;
  - `__main__.py`: pass `_load_in_background(transcriber)` as `load_model`, except under `--dev-fakes`;
  - `coach/fake.py`: echo the request's finding ids;
  - `tests/integration/test_sessions_api.py`: in the M6-fix minor, pass `content_type` as a form field.
- Test: `tests/transcribe/test_audio.py`, `tests/test_sessions_handlers.py`, `tests/worker/test_pipeline.py`, `tests/coach/test_fake.py`

**Interfaces:**
- **`sniff_audio(data)`** returns:
  - `"webm"` when the data starts with `1A 45 DF A3`;
  - `"ogg"` for `OggS`;
  - `"wav"` for `RIFF....WAVE`;
  - `"mp4"` when bytes 4–8 are `ftyp`;
  - otherwise `None`.
- **Type precedence for an upload:**
  1. the sniffed container;
  2. otherwise `audio_ext(content_type, filename)`;
  3. otherwise a 415.
- **`remux_webm(path)`** remuxes a webm only, to a sibling temp file followed by `os.replace`. It uses the same ffmpeg timeout as `to_wav`.
- **`POST /api/model/load`:**
  - when the model state is `error` or `missing`: starts the load and returns `202 {"state": "loading"}`;
  - otherwise: `409 {"error": "not_needed"}`.
- **`FakeCoachProvider.review(req)`:** the verdicts cover the request's actual finding ids. The first filler is `confirmed`, every other filler `rejected`, and other kinds are left out. That keeps the null state visible in dev-fakes.

- [ ] **Step 1: Write the failing tests:**
  - `test_sniff_each_container`
  - `test_sniff_unknown_none`
  - `test_upload_with_empty_type_and_blob_name_accepted_by_sniff` (Review Focus 2)
  - `test_upload_mp4_with_safari_type`, using `audio/mp4;codecs=mp4a.40.2`
  - `test_upload_garbage_415`
  - `test_remux_webm_adds_duration`: build a `-live 1` webm with ffmpeg; afterwards `probe_duration` on the original path succeeds.
  - `test_remux_failure_not_fatal`: the pipeline still reaches `done`.
  - `test_model_load_202_on_error_and_409_when_ready`
  - `test_fake_coach_verdicts_use_request_ids`
- [ ] **Step 2: Run** these tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest && uv run ruff check && uv run ruff format --check`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: sniffed uploads, seekable webm, model reload endpoint`.

### Task 4: Stats API, one filler rule, seeded history

**Files:**
- Create:
  - `src/diction_diary/stats/__init__.py` and `stats/build.py`;
  - `src/diction_diary/devtools/__init__.py` and `devtools/seed.py`.
- Modify:
  - `models.py`: `counts_as_usage(f: Finding) -> bool`, which returns `f.verdict != "rejected"`;
  - `memory/digest.py`: `_counts_as_filler` becomes `f.kind == "filler" and counts_as_usage(f)`;
  - `store/repo.py`: the queries;
  - `api/handlers.py` and `routes.py`: `GET /api/stats`;
  - `__main__.py`: a `seed` subcommand, `diction-diary seed [--days N] [--config PATH]`.
- Test: `tests/stats/test_build.py`, `tests/devtools/test_seed.py`, `tests/memory/test_digest.py` (updated), `tests/integration/test_stats_api.py`

**Interfaces:**
- `build_stats(repo: Repo, bank_by_id: dict[str, Topic], today: date, range_: Literal["2w", "3m", "all"]) -> dict`. "In range" means done sessions with `date >= today - 13 days` for `2w`, `date >= today - 90 days` for `3m`, and all done sessions for `all`.
- `GET /api/stats?range=2w|3m|all` (default `3m`) returns the following. A bad range gets `400 {"error": "bad_query", "field": "range"}`.

```json
{"range": "3m", "today": "2026-11-23",
 "overview": {"current_streak": 6, "longest_streak": 11, "total_sessions": 31, "total_minutes": 52.4,
              "calendar": [{"date": "2026-11-20", "count": 2}]},
 "trends": {"series": {"wpm": [{"session_id": 3, "date": "…", "value": 148.0, "mean7": 150.2}], "…": []},
            "change": {"wpm": {"first": 141.0, "last": 152.3, "n": 31}}},
 "fillers": {"terms": [{"term": "like", "kind": "filler",
                        "points": [{"session_id": 3, "date": "…", "count": 4, "per_min": 2.1}]}],
             "retired": [{"term": "basically", "before": 6, "after": 0}], "rising": []},
 "vocabulary": {"first_time_words": [{"word": "pivotal", "date": "…", "session_id": 9}],
                "overused": [{"term": "really", "sessions": 5}],
                "suggestions": [{"original": "very big", "suggested": "vast", "suggested_on": "…",
                                 "adopted_count": 2, "first_adopted_on": "…"}]},
 "focus": {"items": [{"date": "…", "session_id": 4, "title": "…", "instruction": "…", "verdict": "partly"}],
           "rate": 0.62},
 "by_format": [{"key": "opinion", "sessions": 8, "rubric": {"clarity": 3.6, "…": 0}}],
 "by_domain": [],
 "retry_uplift": {"pairs": 3, "mean_delta": 0.4}}
```

Rules:
- **`overview`:**
  - The streaks are all-time, using `compute_streak`.
  - `total_sessions` and `total_minutes` count the range. `total_minutes` is the sum of `duration_s / 60`, rounded to 1 decimal.
  - `calendar` lists only the days that have a done session.
- **`trends.series`:**
  - The metrics are `fillers_candidate_per_min`, `llm_fillers_confirmed_per_min`, `wpm`, `pauses_gt_1s`, `hedges_per_min`, `mtld` and the six `rubric_*`.
  - Points are in session order.
  - `mean7` is the mean of the up-to-7 latest points, including the current one.
  - `change` is present only when `n ≥ 6`. It compares the mean of the first 5 points with the mean of the last 5.
- **`fillers`:**
  - Terms come from the `filler` and `hedge` findings where `counts_as_usage` holds, counted per session in range.
  - `retired` and `rising` need at least 10 sessions in range; otherwise both are `[]`. They compare the earliest 5 sessions with the latest 5:
    - **retired:** `before ≥ 3` and `after == 0`;
    - **rising:** `before == 0` and `after ≥ 3`.
- **`vocabulary`:**
  - **First-time words** are `normalize_token` results that are alphabetic, at least 4 letters long, and have a `wordfreq.zipf_frequency(w, "en")` below 4.0. A word qualifies when its first use across all history falls inside the range. Return the newest 30.
  - **`overused`** lists the terms of `overused` findings that appear in at least 3 sessions in range, sorted by session count, descending.
  - **`suggestions`** are the suggestions made inside the range, newest first.
- **`focus`:**
  - There is one item per review in range, in date order.
  - An item's `verdict` is the `focus_followed` of the next review by (date, id), or `null` if there isn't one yet.
  - `rate` uses the digest's scores (yes = 1, partly = 0.5, no = 0; `n/a` and `null` are excluded), or `null`.
- **`by_format` and `by_domain`:** the mean of each rubric dimension over the sessions in range that have rubric metrics, sorted by key.
- **`retry_uplift`:** over the sessions in range with `attempt ≥ 2` whose parent is done, the mean of (the child's rubric mean − the parent's rubric mean). `mean_delta` is `null` when `pairs` is 0.

`seed_history(repo, bank: list[Topic], end: date, days: int = 42, seed: int = 7) -> int`:
- It writes about 1–2 done sessions a day, with gaps, so that the current streak is at least 3.
- Each session has:
  - a transcript of real words, including `[UM]` and `[breath]`;
  - python and llm findings, including one null verdict, one rejected and one added;
  - metrics that trend: fillers falling, MTLD rising;
  - a review JSON that passes `ReviewResponse.model_validate`;
  - suggestions, some of them adopted later;
  - a notebook version.
- At least 3 of the sessions are attempt-2 retries.
- It returns the session count.
- The `seed` command refuses with a clear error when the DB already has sessions. It prints the `data_dir` it wrote to.

- [ ] **Step 1: Write the failing tests:**
  - `test_empty_history`: every list is `[]`, `rate` and `mean_delta` are `None`, `total_minutes == 0`, there is no exception, and the result survives a `json.dumps` round-trip (Review Focus 4).
  - `test_one_and_two_sessions`: `change` is absent; `retired` and `rising` are `[]`.
  - `test_single_day_history`: `calendar` has one entry, and `current_streak` is 1.
  - `test_mean7_window`: values 1–8 → the last point's `mean7` is 5.0.
  - `test_retired_and_rising_rules`
  - `test_focus_verdict_is_next_reviews_followed`
  - `test_rejected_findings_not_counted`
  - `test_first_time_words_only_first_use`
  - `test_retry_uplift`
  - `test_range_bounds`: a session dated `today - 13` is inside `2w`, and `today - 14` is outside.
  - `test_digest_counts_unreviewed_python_filler`: a python filler with verdict `None` now counts in `filler_terms`.
  - `test_seed_history_round_trip`: `build_stats(... "all")` on a 42-day seed has `total_sessions ≥ 40`, non-empty retired, focus and suggestions, and `retry_uplift.pairs ≥ 3`.
  - `test_seed_refuses_non_empty`
  - Integration: `test_stats_bad_range_400` and `test_stats_shape`, which checks the keys above.
- [ ] **Step 2: Run** `uv run pytest tests/stats tests/devtools tests/memory -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Add whatever Repo queries are needed, avoiding N+1: fetch the findings for a set of session ids in one query.
- [ ] **Step 4: Run** `uv run pytest && uv run ruff check && uv run ruff format --check`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: stats api, unified filler rule, seed command`.

---

## M7b — Frontend lane (Lane B, its own worktree)

### Task 5: Typed API client and dev setup

**Files:**
- Modify: `web/src/lib/api.ts`, `web/src/lib/api.test.ts`, `web/vite.config.ts`, `web/package.json`, `scripts/dev.sh`
- Create: `web/.nvmrc`

**Interfaces** (exact; later tasks import these):
- **Types:** `Topic`, `Focus`, `Streak`, `TodayView`, `Word`, `Transcript`, `Finding`, `SessionStatus`, `SessionDetail`, `SessionListItem`, `SessionList`, `SessionQuery`, `Settings`, `SettingsResponse`, `Notebook`, `NotebookVersion`, `Stats`, `ReviewResponse`, `HealthReport` and `ModelLoadResult`.
  - They mirror the JSON in Tasks 1–4 and Plan 1 Task 15.
  - `ReviewResponse` mirrors `coach/schema.py`.
  - `TodayView.sessions_today` items are Plan 1's `Session`: `id`, `date`, `topic_id`, `attempt`, `parent_session_id`, `audio_path`, `duration_s`, `status`, `error`, `transcriber`, `provider`, `model` and `created_at`.
  - `Finding.verdict` is `'confirmed' | 'rejected' | 'added' | null`.
  - `Finding.kind` is `string`, because the coach may invent a kind. The frontend maps unknown kinds to `'other'`.
- **`request<T>(path, init)`:**
  - merges the default `Accept: application/json` with `init.headers`;
  - returns `undefined` on a 204;
  - throws `ApiError(status, code, field?)`.
- **Functions:**
  - `getHealth(deep?)`, `loadModel()`, `getToday()` and `skipToday()`;
  - `uploadSession(blob: Blob, opts: { topicId?: string; parentId?: number }) -> Promise<{ id: number }>`. It sends the form fields `audio` (with the filename `recording.<ext>`, where the extension comes from `extFor(blob.type)` and defaults to `webm`), `content_type: blob.type`, and `topic_id` or `parent_session_id`;
  - `getSession(id)`, `retrySession(id)` and `getSessionAudio(id) -> Promise<Blob>`;
  - `listSessions(q: SessionQuery)` and `getStats(range: '2w' | '3m' | 'all')`;
  - `getNotebook()`, `getNotebookVersion(id)`, `getSettings()` and `putSettings(patch: Partial<Settings>)`.
- **`extFor(type: string): 'webm' | 'mp4' | 'ogg' | 'wav' | null`** lives in `api.ts`.
- **Vite proxy target:** `` `http://127.0.0.1:${process.env.DD_PORT ?? '8765'}` ``.
  - `serve` has no `--port` flag, so `scripts/dev.sh` gets the port from the config file: the `--config` path in its arguments if there is one, otherwise `./config.toml`, read from its `port = N` line.
  - It exports that as `DD_PORT` and leaves it unset when there's no such line.
  - Document this in both files' comments.
- **`package.json`:** `"engines": {"node": ">=23"}`, and `.nvmrc` holds `24`.

- [ ] **Step 1: Write the failing tests** in `api.test.ts`, with `vi.stubGlobal('fetch', …)`:
  - `request keeps Accept when init.headers given`
  - `204 resolves undefined`
  - `ApiError carries field from {"error","field"}`
  - `uploadSession sends content_type and an extension filename for audio/mp4;codecs=…`
  - `uploadSession with empty blob.type names recording.webm`
  - `listSessions serialises only set query params`
- [ ] **Step 2: Run** `pnpm --dir web exec vitest run src/lib/api.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `make test && make lint`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): typed client for every endpoint`.

### Task 6: App shell, health store, Legend and design fixes

**Files:**
- Create: `web/src/lib/health.svelte.ts`, `web/src/lib/ui/Legend.svelte`, and the placeholder routes `record`, `sessions/[id]`, `history`, `stats`, `notebook` and `settings` (each a heading only)
- Modify:
  - `web/src/routes/+layout.svelte`, which gets the header nav;
  - `web/src/routes/+page.svelte`, which becomes the Today placeholder with the health gate;
  - `HealthPanel.svelte`;
  - `web/src/lib/ui/{Tag,Highlight,ThemeToggle,LevelRing,index}`;
  - `tokens.css`, `app.html` and `docs/design-system.md`.
- Test: `health.svelte.test.ts`, `Legend.test.ts`, `layout.test.ts`, plus updates to the existing ones

**Interfaces:**
- **`createHealth(opts?: { pollMs?: number })`** returns `{ report, error, canRecord, coachWarning, modelState, recheck(), retryModel(), stop() }`.
  - It holds Plan 1's poll logic: deep while login is pending, otherwise shallow, using `keepLoginCheck`.
  - `canRecord` is true when the `ffmpeg`, `data_dir` and `transcriber_model` checks pass (Decision 2).
  - `coachWarning` is true when `claude_installed` or `claude_login` fails.
  - `error` shows the server's code for an `ApiError`, and "Could not reach the server" only when the network fails.
- **`Legend`** has the props `{ kinds?: FindingKind[] }` and defaults to all kinds. For each kind it shows a sample word marked with Highlight's own styling, the label and `kindInfo.meaning`.
- **The header nav:**
  - It shows a "Diction Diary" wordmark in the display face, the links Today, History, Stats, Notebook and Settings, and the ThemeToggle.
  - It is hidden on `/record` (focus mode).
  - `aria-current="page"` marks the active link.
- **`THEME_KEY = 'dd-theme'`** is exported from `ThemeToggle.svelte`'s module script. The `storageKey` prop is removed. `app.html` keeps its literal key, and a test asserts that the two are equal.
- **HealthPanel** shows **Try loading again** when the model state is `error`. The button calls `retryModel()`.

- [ ] **Step 1: Write the failing tests:**
  - `canRecord false while model downloading, true when ready though claude_login fails`
  - `coachWarning when claude_login fails`
  - `ApiError shows its code, network failure shows "Could not reach the server"`
  - `stops polling on unmount`
  - `Legend renders every kind with its label`
  - `nav hidden on /record and marks current page`
  - `THEME_KEY matches the pre-paint script in app.html`
  - `Highlight note announced once`
  - `dark --k-restart differs from --ok`, alongside the existing contrast checks
- [ ] **Step 2: Run** `pnpm --dir web exec vitest run`. Expected: FAIL.
- [ ] **Step 3: Implement**, including the T16 design minors from the triage list. Add `docs/` to prettier's checked paths and format `docs/design-system.md`, documenting Legend in it.
- [ ] **Step 4: Run** `make test && make lint`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): app shell, health store and legend`.

### Task 7: Today screen

**Files:** `web/src/routes/+page.svelte`, `web/src/routes/today.test.ts`

**Interfaces:**
- Consumes: `getToday`, `skipToday`, `getSettings` and `createHealth`.

Layout: follow DirectionA's Today section.
- **Main column:**
  - the date and "Entry N", where N is `listSessions({ status: 'done', per_page: 1 }).total + 1`;
  - the prompt in `--step-5` display type;
  - the line "An {format}, on {domain}", with underscores turned into spaces and the article chosen correctly;
  - the primer, as a MarginNote with the lead "New to you", when `familiarity === 'new'`.
- **Actions:**
  - **Prep (m:ss)**, shown only when `prep_seconds > 0`, goes to `/record?prep=1`;
  - **Speak now** goes to `/record`;
  - **Skip this topic** calls `skipToday` and swaps in the new topic;
  - Space presses Speak now, except when focus is in a field.
- **Margin column:**
  - Yesterday's focus as a MarginNote;
  - the streak ("N days running", "best M");
  - Today's sessions, each linking to `/sessions/{id}` with its status.
- **The health gate:**
  - When `!canRecord`, Prep and Speak now are disabled and HealthPanel shows above the topic.
  - When `coachWarning` is true, a quiet note says: "Reviews will wait until Claude is signed in: run `claude auth login`."
  - While the model downloads, its progress shows.

- [ ] **Step 1: Write the failing tests:**
  - `renders prompt, tags and primer for new topics`
  - `buttons disabled until canRecord`
  - `Prep hidden when prep_seconds is 0`
  - `Skip swaps topic`
  - `Space starts only when focus is not in a field`
  - `lists today's sessions with links`
  - `first-day empty state: no focus note, streak 0 copy`
- [ ] **Step 2: Run** these tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `make test && make lint`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): today screen`.

### Task 8: Recorder and Record screen

**Files:**
- Create: `web/src/lib/record/recorder.svelte.ts`, `web/src/lib/record/flow.ts`, and the tests `recorder.test.ts` and `flow.test.ts`
- Modify: `web/src/routes/record/+page.svelte`, `web/src/routes/record/record.test.ts`

**Interfaces:**
```ts
// recorder.svelte.ts
export type MicState = 'idle' | 'requesting' | 'ready' | 'blocked' | 'unsupported' | 'error';
export type RecorderEnv = { getUserMedia: (c: MediaStreamConstraints) => Promise<MediaStream>;
  MediaRecorder: typeof MediaRecorder | undefined; AudioContext: typeof AudioContext; now: () => number };
export function pickMimeType(isSupported: (t: string) => boolean): string | undefined; // webm;codecs=opus → mp4 → ogg;codecs=opus
export function createRecorder(env?: RecorderEnv): {
  readonly mic: MicState; readonly level: number /* 0..1, RMS */; readonly silentFor: number /* s */;
  open(): Promise<void>; start(): void; stop(): Promise<Blob>; close(): void };

// flow.ts
export type Limits = Pick<Settings, 'prep_seconds' | 'min_record_seconds' | 'target_record_seconds' | 'max_record_seconds' | 'short_warning_seconds'>;
export type Phase = 'ready' | 'prep' | 'countdown' | 'recording' | 'review' | 'short' | 'uploading' | 'upload_failed';
export type FlowState = { phase: Phase; prepLeft: number; count: number; elapsed: number; error: string | null };
export type FlowEvent = { type: 'PREP' } | { type: 'SPEAK' } | { type: 'TICK'; dt: number } | { type: 'STOP' }
  | { type: 'REDO' } | { type: 'SUBMIT' } | { type: 'SUBMIT_ANYWAY' } | { type: 'UPLOAD_OK' } | { type: 'UPLOAD_FAIL'; error: string };
export function initial(limits: Limits, withPrep: boolean): FlowState;
export function next(s: FlowState, e: FlowEvent, limits: Limits): FlowState;
export function keyEvent(phase: Phase, key: string, target: EventTarget | null): FlowEvent | null; // null inside input/textarea/select/contenteditable
```

Flow rules:
- **Prep.** It counts down `prep_seconds` and can be ended early with "Start speaking". The scratchpad is a textarea that is never stored, and it is cleared when the countdown starts.
- **Countdown.** It runs 3, 2, 1, then recording begins.
- **Recording:**
  - It stops automatically at `max`.
  - TimerArc carries `marks=[min, target]` and the label "aim for m:ss".
  - LevelRing is live from `open()` onwards, before recording starts too.
  - `silentFor ≥ 3` shows "No sound from the microphone for 3 seconds" (Global Constraints).
- **Stopping.**
  - STOP before `short_warning_seconds` goes to `short`, which shows **Submit anyway** and **Redo**.
  - Otherwise STOP goes to `review`, which plays back from an object URL and shows **Submit** and **Redo**.
- **Uploading.** UPLOAD_FAIL keeps the blob and shows the error with **Try again**. UPLOAD_OK goes to `/sessions/{id}`.
- **Keys:**
  - Space starts in `ready`, and stops in `recording`.
  - R redoes in `recording`, `review` and `short`.
  - Enter submits in `review`.
- **URL parameters.** `?parent=<id>` makes this a try-again on the parent's topic: the parent's prompt is shown and the page uploads with `parentId`. Otherwise the page uses today's topic.
- **Mic states.** `blocked` shows: "Microphone access is blocked for this page. Allow it in the browser's site settings, then reload." `unsupported` shows: "This browser can't record audio here."

- [ ] **Step 1: Write the failing tests:**
  - `flow.test.ts`:
    - `prep → countdown → recording`
    - `auto-stop at max`
    - `stop under short_warning → short`
    - `redo from review resets elapsed`
    - `UPLOAD_FAIL keeps phase upload_failed and SUBMIT retries`
    - `keyEvent ignores keys in textarea/input/select` (Review Focus 1)
    - `R in recording → REDO, Enter in review → SUBMIT`
  - `recorder.test.ts`, using fake env classes:
    - `blocked on NotAllowedError`
    - `unsupported without MediaRecorder`
    - `pickMimeType prefers webm opus then mp4`
    - `silentFor grows on zero level`
  - `record.test.ts`:
    - `upload failure shows Try again and resubmits same blob`
    - `parent param uploads with parent_session_id`
- [ ] **Step 2: Run** these tests. Expected: FAIL.
- [ ] **Step 3: Implement.** Release the mic tracks and close the AudioContext on unmount, on redo, and after the upload succeeds.
- [ ] **Step 4: Run** `make test && make lint`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): recorder and record screen`.

### Task 9: Processing and Feedback screen

**Files:**
- Create: `web/src/lib/feedback/marks.ts`, `marks.test.ts`
- Modify: `web/src/routes/sessions/[id]/+page.svelte`, `feedback.test.ts`

**Interfaces:**
```ts
export type MarkState = 'confirmed' | 'added' | 'unreviewed' | 'rejected';
export type Mark = { findingId: number | null; kind: FindingKind; state: MarkState; source: 'python' | 'llm'; term: string; note: string | null };
export type Segment = { words: Word[]; marks: Mark[]; display: Mark | null; pauseBefore: number | null };
export const KIND_PRIORITY: readonly FindingKind[]; // filler, restart, repetition, hedge, starter, overused, other
export function displayToken(text: string): { text: string; nonspeech: boolean }; // [UM]→um, [breath]→breath (nonspeech)
export function segments(words: Word[], findings: Finding[], opts: { showRejected: boolean }): Segment[];
```

Screen rules (Decision 6, spec §5 steps 4–6, and §9):
- **While `recorded`, `transcribing` or `analysing`:**
  - Show three stages: Transcribing, Analysing, Reviewing. `analysing` covers both of the last two, labelled "Analysing and reviewing".
  - Poll `getSession` every 1 s, and stop on `done`, `coach_pending` or `failed`.
  - A reload resumes polling.
- **`done`.** The page shows:
  - the gist (`--step-3`, reading italic);
  - "What to change": each issue as a quote → arrow → better version → why;
  - Strengths;
  - Progress, hidden when empty;
  - "Words to try": suggestions, original → suggested;
  - the numbers row: duration, WPM, fillers per minute and longest pause;
  - the annotated transcript.

  The margin column holds:
  - the Legend;
  - the coach's notes on dismissed and added marks;
  - Tomorrow's focus;
  - the rubric as dots plus `n/5`.

  The actions are **Try again** (`/record?parent={id}`) and **Back to today**.
- **The annotated transcript:**
  - It uses `segments()`.
  - Each segment with a `display` is a Highlight. Its hover or focus note lists every mark: Python's flag and confidence, the coach's verdict or "not reviewed", and the note.
  - Clicking a word plays from `word.start`, using `getSessionAudio` → Blob URL (or Task 3's chosen approach).
  - A "Show dismissed marks" toggle sits above the transcript.
  - An issue with spans gets a "Hear it" button that plays from its first word and scrolls the span into view.
- **`coach_pending`:**
  - It shows the transcript with unreviewed marks and the numbers row.
  - A notice reads "The coach couldn't review this yet ({reason})", with **Re-run review** (`retrySession`, then resume polling).
  - The reasons map as: `coach_timeout` → "it took too long", `coach_exit` → "Claude exited with an error", and any other value → "it returned something unusable".
- **`failed`:**
  - `no_speech`: "We didn't hear enough speech to review." with **Record again**, which goes to `/record`, and no retry.
  - `transcription` or `internal`: "Something went wrong while transcribing. Your recording is kept." with **Retry**.
- **Attempt 2+:** show "Attempt N" and link to the parent session.

- [ ] **Step 1: Write the failing tests:**
  - `marks.test.ts`:
    - `[UM] displays um and is speech`
    - `[breath] is nonspeech`
    - `overlapping filler+hedge on "kind of" → one segment, display filler, both marks listed`
    - `null verdict → unreviewed`
    - `rejected hidden unless showRejected`
    - `unknown llm kind → other`
    - `pauseBefore set when gap ≥ 1.0 s, rounded to 0.1`
    - `span past last word ignored`
  - `feedback.test.ts`, with a stubbed fetch and fake timers:
    - `polls until done then renders gist, issues, focus, rubric`
    - `coach_pending shows Re-run review and calls retry`
    - `no_speech shows Record again and no Retry`
    - `transcription failure shows Retry`
    - `issue with null spans has no Hear it`
    - `clicking a word seeks audio to word.start`
- [ ] **Step 2: Run** these tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `make test && make lint`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): processing and feedback screen`.

**After Task 9:**
1. Merge `plan2-web` into `plan2`. Lane A must be done by then.
2. Run `make build`.
3. The controller runs the screens in the browser pane against a `--dev-fakes` scratch server, and takes screenshots at 1280 and 400 px, in light and dark. The screens are Today, Record (prep, recording and review) and Feedback (done and coach_pending).
4. **Human gate:** the screenshots go to the user.
5. Run the **M7 milestone review**.
6. **Human gate:** the user does one real session through the UI (real model, real `claude`, scratch `data_dir`), and checks click-to-play and the time from upload to done.

---

## M8 — History, Notebook, Settings, Stats (on `plan2`)

### Task 10: History and Notebook screens

**Files:** `web/src/routes/history/+page.svelte`, `history.test.ts`, `web/src/routes/notebook/+page.svelte`, `notebook.test.ts`

- **History** is the session browser (spec §7.7).
  - Filters: from and to dates, format, domain and status.
  - The table columns are date, topic (truncated prompt), format, attempt, duration, WPM, fillers per minute, score and status.
  - Sortable headers carry `aria-sort` and map to `sort` and `order`.
  - Pagination has Previous and Next, plus "N–M of T".
  - The filter state lives in the URL query, so reloading keeps it.
  - Clicking a row, or pressing Enter on it, opens `/sessions/{id}`.
  - The empty state says: "No sessions yet. Your first one will appear here."
- **Notebook:**
  - The current notebook shows as pre-wrapped text in the reading face. It is never rendered as HTML.
  - A version list shows each version's date, linked to its session.
  - Choosing a version loads it with `getNotebookVersion`, and offers **Back to current**.
  - The empty state says: "Your coach starts this notebook after your first review."

- [ ] **Step 1: Write the failing tests:**
  - `history.test.ts`:
    - `filters write to URL and call listSessions`
    - `header click toggles order and sets aria-sort`
    - `row Enter opens session`
    - `empty state`
  - `notebook.test.ts`:
    - `shows current and switches to a version`
    - `content with <script> renders as text`
    - `empty state`
- [ ] **Step 2: Run** these tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `make test && make lint`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): history and notebook screens`.

### Task 11: Settings screen

**Files:** `web/src/routes/settings/+page.svelte`, `settings.test.ts`

The form is built from `getSettings()`:
- a model select and an effort select, from `choices`;
- the hint: "Higher effort, a larger model or clips over about 2 minutes can push feedback past 90 seconds.";
- prep, in minutes;
- min, target and max recording length, in m:ss inputs, stored as seconds;
- the short-recording warning;
- provider and transcriber, read-only, with the note: "Set in config.toml; restart to change."

**Save** sends only the changed keys with `putSettings`. A 400's `field` shows inline at that input. Success shows "Saved".

- [ ] **Step 1: Write the failing tests:**
  - `renders current values and choices`
  - `sends only changed keys`
  - `400 invalid_setting shows error at the named field`
  - `provider and transcriber are read-only`
- [ ] **Step 2: Run** these tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `make test && make lint`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): settings screen`.

### Task 12: Chart component and Stats screen

**Files:**
- Create: `web/src/lib/ui/Chart.svelte`, `Chart.test.ts`
- Modify: `web/src/routes/stats/+page.svelte`, `stats.test.ts`, `web/package.json` (add `@observablehq/plot` as an exact pinned version)

**Interfaces:**
- **`Chart`** takes the props `{ label: string; render: (o: { width: number; colors: Record<string, string> }) => SVGElement | HTMLElement; empty?: string }`.
  - It reads the token colours with `getComputedStyle(document.documentElement)`, for `--ink`, `--ink-2`, `--ink-3`, `--line`, `--accent` and every `--k-*`. SVG presentation attributes can't use `var()`.
  - It re-renders on width changes (ResizeObserver) and on theme changes (a MutationObserver on `data-theme`, plus the `prefers-color-scheme` matchMedia).
  - It sets `role="img"` and `aria-label={label}`.
  - When `empty` is set, it shows that text instead.

The Stats screen (spec §7):
- **Range switch:** 2w, 3m and all. It is kept in the URL, and the default is 3m.
- **Sections, in order:**
  1. **Overview:** the numbers and a calendar heatmap (Plot `cell`).
  2. **Trends:** small multiples, each showing points plus a `mean7` line. Fillers get two lines, candidates and confirmed. A `change` value becomes an annotation such as "Fillers/min down 38% since your first sessions".
  3. **Fillers and crutch words:** per-term lines for the top 6 terms, plus Retired and Rising lists.
  4. **Vocabulary:** first-time words, overused words, and suggestion adoption ("suggested 'pivotal' on 3 Oct, used 4 times since").
  5. **Focus tracker:** a list with a Tag tone per verdict, and the follow-through rate.
  6. **By format and domain:** mean rubric bars, plus the retry uplift.
  7. A link to History, for the session browser.
- **Empty states teach.** For example, with fewer than 10 sessions: "Retired and rising words appear after 10 sessions: we compare your first five with your latest five."

- [ ] **Step 1: Write the failing tests:**
  - `Chart.test.ts`:
    - `renders svg with aria-label`
    - `re-renders when data-theme changes`
    - `shows empty text`
  - `stats.test.ts`, with stubbed `getStats`:
    - `empty payload renders every section's empty state without errors` (Review Focus 4)
    - `range switch refetches and updates URL`
    - `retired list renders terms`
    - `focus rate null shows "—"`
- [ ] **Step 2: Run** these tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `make test && make lint && make build`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): stats screen with observable plot`.

**After Task 12:**
1. The controller seeds a scratch data dir with `uv run diction-diary seed --config <scratch>/config.toml`.
2. It serves the app with `--dev-fakes` and screenshots Stats (all three ranges), History, Notebook and Settings, in both themes, at 1280 and 400 px.
3. **Human gate:** the screenshots go to the user.
4. Run the **M8 milestone review.**

---

## M9 — Finish

### Task 13: Playwright end-to-end test

**User gate:** Use the installed Google Chrome (`channel: 'chrome'`). If Chrome isn't installed, ask the user before running `pnpm exec playwright install chromium`, which is a download of about 150 MB.

**Files:**
- Create: `web/playwright.config.ts`, `web/e2e/global-setup.ts`, `web/e2e/daily-session.spec.ts`
- Modify: `web/package.json` (`@playwright/test`, exact pin), `Makefile` (an `e2e` target; not part of `make test`), `.gitignore` (`web/test-results`, `web/playwright-report`)

The global setup:
1. runs `make build`;
2. makes a temp dir holding a config with a free port, a scratch `data_dir` and `web_dir = web/build`;
3. generates `speech.wav`, about 8 s long, from `say` and then `ffmpeg -ar 48000`, into that temp dir;
4. starts `uv run diction-diary serve --dev-fakes --config …` in its own process group;
5. waits for `/api/health`;
6. sets `baseURL` to `http://127.0.0.1:<port>`.

The teardown sends SIGINT to the process group.

The Chrome arguments are `--use-fake-ui-for-media-stream`, `--use-fake-device-for-media-stream` and `--use-file-for-fake-audio-capture=<wav>`.

- [ ] **Step 1: Write the test** `today → record → feedback`:
  1. Open `/` and expect the prompt heading.
  2. Click Speak now.
  3. Wait for the countdown, then wait for about 3 s of recording.
  4. Click Stop. Expect the short-recording warning, then click Submit anyway.
  5. Expect the URL to be `/sessions/\d+`.
  6. Expect the gist to be visible within 30 s, and at least one transcript mark.
  7. Click a transcript word and expect the audio element's `currentTime` to be greater than 0.
  8. Open `/history` and expect one row.
- [ ] **Step 2: Run** `make e2e`. Expected: PASS. If it fails, follow `superpowers:systematic-debugging`; never loosen the assertions.
- [ ] **Step 3: Commit** `test: playwright daily-session e2e`.

### Task 14: README, licence, screenshots and polish

**Files:**
- Create: `README.md`, `LICENSE` (MIT, © 2026 the repo owner's name from `git config user.name`), `docs/screenshots/*.png`
- Modify: `web/README.md` (delete it, or reduce it to a pointer), remove `web/.vscode/`, replace the Svelte favicon with a simple ember mark, remove the npm `test` script

**README sections:**
- what it is, with 3–4 screenshots taken from seeded history;
- requirements: macOS on Apple Silicon, Python via uv, Node 24 with pnpm, ffmpeg, and the Claude Code CLI logged in with **`claude auth login`**. Note that opening plain `claude` interactively does not log the CLI in;
- setup (`make setup`, `make dev`, `make build`, `uv run diction-diary`);
- the first run, including the model download (about 1.6 GB);
- config keys and settings precedence (Decision 1);
- the dev and test commands (`make test`, `make lint`, `make e2e`, `pytest -m live`, `diction-diary seed`);
- how to add a coach provider or a transcriber;
- privacy: everything stays local except the transcript and stats sent to Claude for review;
- **licensing:** the code is MIT. CrisperWhisper 2.0's weights come under the **nyra health Non-Commercial Research License**, which also covers the model's outputs (the transcripts). The fonts are under SIL OFL.

- [ ] **Step 1:** Take the screenshots. They are a seeded Today, Feedback and Stats, in light and dark.
- [ ] **Step 2:** Write the README and LICENSE, and tidy the scaffold.
- [ ] **Step 3: Run** `make test && make lint && make build && make e2e`. Expected: PASS.
- [ ] **Step 4: Commit** `docs: readme, licence and screenshots`.

Then run the **M9 milestone review** over the whole of Plan 2, from `main..plan2`.

### Task 15: Integrate and publish (controller + user)

- [ ] Run `superpowers:finishing-a-development-branch`: merge `plan2` into `main` locally, with the user's choice of how.
- [ ] **Human gate:** ask whether to create the GitHub repo and push. Ask about name, visibility and which branches go up. Do nothing remote without an explicit yes.

---

## Done criteria for Plan 2

- `make test`, `make lint`, `make build` and `make e2e` are green. `uv run pytest -m live` is still green.
- The user has done a real daily session in the browser: Today → Record → Feedback, with click-to-play working.
- Stats renders all seven sections from seeded history, and shows teaching empty states on a fresh data dir.
- The settings change model and effort live. The README covers setup, `claude auth login` and the CrisperWhisper licence.
- `main` holds Plan 2. Publishing happens only if the user approved it.
