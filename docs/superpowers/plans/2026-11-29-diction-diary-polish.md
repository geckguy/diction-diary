# Polish Pass Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the open follow-ups that Plan 2's final review parked: five things a user can meet, eight small code and test items, and the DESIGN.md contradictions.

**Architecture:** No new subsystems. Small changes to the Robyn backend (`src/diction_diary/`) and the SvelteKit screens (`web/src/`). One new shared UI component (`lib/ui/Segmented.svelte`) and one shared stylesheet move. DESIGN.md (uncommitted) is brought in line at the end.

**Tech Stack:** Python 3.13 (uv), Robyn, SQLite, pytest; SvelteKit SPA, Svelte 5 runes, Tailwind v4, Vitest, Playwright 1.65.1 (`channel: 'chrome'`), pnpm.

**Spec:** `docs/superpowers/specs/2026-11-09-diction-diary-design.md` (binding), with `PRODUCT.md` and `DESIGN.md` (uncommitted, binding). Source of each item: `.superpowers/sdd/2026-11-23-diction-diary-screens/final-review.md` → "Deferred-minor triage" (item numbers below are that table's).

## Global Constraints

- Fonts: only Young Serif and Newsreader.
- Habit is **quiet**: no nudges, no scolding, no streak pressure in copy.
- Craft floor (`.claude/skills/impeccable/reference/craft-floor.md`) holds: no kicker or eyebrow above a heading.
- Every UI task follows the Impeccable method: read `.claude/skills/impeccable/SKILL.md`, run `scripts/impeccable context --target <file>` once, read `reference/craft-floor.md`, treat PRODUCT.md and DESIGN.md as binding. **Never use `live` mode.**
- Tailwind: never name a class `ring`.
- Robyn keeps one startup handler per event: extend `build_app`'s `on_startup`, never add a second.
- Lean tests: the minimum covering test per behaviour. Test names below are a ceiling.
- Tests never call the real `claude` or load the real model. Never touch `./data`; any manual run uses a scratch `data_dir` through `--config`.
- Never commit `.superpowers/`, `.claude/`, `.impeccable/`, `PRODUCT.md`, `DESIGN.md`, `DESIGN.json`, `docs/superpowers/handoff-*.md`, `docs/superpowers/rulings-plan2.md`.
- Commits carry no attribution lines. Never push.
- Gates per task: `uv run pytest`, `cd web && pnpm vitest run`, `make lint`; plus `make build` and `make e2e` on Tasks 7 and 8.

## Review Focus

- A crash mid-upload leaves `.upload-*` files; the next start must remove them and nothing else in `audio/` (a real take named `YYYY-MM-DD_sNNNN.ext` must survive). Pinned in Task 1.
- Entry N on a day with several takes and retries must not move between takes, and a first-ever visit reads "Entry 1". Pinned in Task 2.
- A Notebook version older than the newest 10 that is on show (via a click after "Show all") must stay reachable and marked current-on-show. Pinned in Task 3.
- History "Clear filters" from an empty filtered page must go straight from the filtered empty state to the rows, never through "No sessions yet". Pinned in Task 4.
- The shared Segmented control must keep the ThemeToggle's and the Stats range switch's keyboard and `aria-pressed` behaviour exactly. Pinned in Task 8.

---

### Task 1: Backend hygiene: upload sweep, pragmas test, filler keys

**Files:**
- Modify: `src/diction_diary/api/handlers.py` (add `sweep_uploads`), `src/diction_diary/app.py:67-71` (call it in `on_startup`)
- Modify: `src/diction_diary/stats/build.py:168-217` (`_fillers`)
- Modify: `web/src/lib/api.ts` (retired/rising entry type gains `kind`), `web/src/routes/stats/+page.svelte:419,464,483` (each-block keys)
- Test: `tests/test_api.py`, `tests/store/test_db.py`, `tests/stats/test_build.py`

**Interfaces:**
- Produces: `sweep_uploads(audio_dir: Path) -> int` (files removed). Stats JSON: `fillers.retired[]` and `fillers.rising[]` entries become `{term, kind, before, after}`; `fillers.terms[]` unchanged.

- [ ] **Step 1: Write the failing tests**
  - `test_startup_sweeps_orphan_uploads` in `tests/test_api.py`: `_deps` sets `data_dir=tmp_path`, so in `tmp_path/"audio"` create `.upload-abc.webm` and `2026-11-09_s0001.webm`; build the app as in `test_startup_handler_starts_the_worker_and_the_probe` and call `app.event_handlers[Events.STARTUP].handler()`; assert the `.upload-` file is gone and the take remains. Also assert it does not raise when `audio/` does not exist (a fresh data folder).
  - `test_connect_pragmas` in `tests/store/test_db.py`, restored verbatim from commit `a4d4c6d`: `journal_mode` is `"wal"` and `foreign_keys` is `1`.
  - `test_filler_and_hedge_with_one_term_stay_apart` in `tests/stats/test_build.py`: one session with a `filler` finding and a `hedge` finding on the same term (build findings directly, as the file's other filler tests do); assert `fillers.terms` has two entries for that term, one per kind, each with count 1.
- [ ] **Step 2: Run them; the sweep and filler tests fail** (`uv run pytest tests/test_api.py tests/stats/test_build.py -k "sweep or apart" -v`). The pragmas test passes at once; it restores a guard, it doesn't drive code.
- [ ] **Step 3: Implement.** `sweep_uploads` globs `.upload-*` in `audio_dir` (missing dir → 0) and unlinks each with `missing_ok=True`. `on_startup` calls it with `deps.config.data_dir / "audio"` before `worker.start()`. In `_fillers`, key `kind_of`, `counts` and `totals` by `(kind, term)`; sort terms by `(-total, term, kind)`; retired/rising entries carry `kind`. The web keys each block by `` `${t.kind}:${t.term}` ``.
- [ ] **Step 4: Run all gates; green.**
- [ ] **Step 5: Commit** `fix(api): sweep orphan upload files at startup; keep filler and hedge terms apart in stats` (pragmas test may ride in this commit or its own `test(store): restore test_connect_pragmas`).

### Task 2: Today: Entry N counts days practised; retries labelled by attempt

User ruling (2026-11-29): **Entry N = the diary's day number** — days with a finished session before today, plus one. It stays the same across today's takes.

**Files:**
- Modify: `src/diction_diary/topics/today.py` (`TodayView` gains `entry: int`; `_view` computes it)
- Modify: `web/src/lib/api.ts` (`Today` type gains `entry: number`), `web/src/routes/+page.svelte:29,53-57,222,292,296`
- Modify: `PRODUCT.md:59` terminology line (uncommitted file; do not stage it)
- Test: `tests/topics/test_today.py`, `web/src/routes/today.test.ts`

**Interfaces:**
- Produces: `GET /api/today` gains `"entry": int` (≥ 1).

- [ ] **Step 1: Write the failing tests**
  - `test_entry_counts_days_before_today` in `tests/topics/test_today.py`: empty history → `entry == 1`; two done sessions yesterday and one done today plus one not-done the day before yesterday → `entry == 2` (yesterday counts once, today and unfinished sessions don't).
  - In `today.test.ts`, one test: the dateline shows "Entry 7" for a Today response with `entry: 7`, and a group whose head has `attempt: 2` and a retry with `attempt: 3` shows "Take 1 · Retry" for the head and "Retry 2" for the retry.
- [ ] **Step 2: Run; both fail.**
- [ ] **Step 3: Implement.** `entry = len({d for d in self.repo.completed_dates() if d < today}) + 1`. On Today, drop the `doneCount` fetch and state and render `Entry {today.entry}`. Retries render `attemptLabel(r.attempt)`; a head renders `Take {i+1}`, plus ` · {attemptLabel(head.attempt)}` when `head.attempt > 1` (a retry of another day's take). Edit PRODUCT.md:59 to: a *session* is one recording and its review; an *entry* is a day in the diary, as in "Entry N" (the Nth day with a finished session).
- [ ] **Step 4: Run all gates; green.**
- [ ] **Step 5: Commit** `fix(today): Entry N counts days practised; retries are labelled by their attempt`.

### Task 3: Notebook: newest 10 versions, then Show all

**Files:**
- Modify: `web/src/routes/notebook/+page.svelte:39,134-155`
- Test: `web/src/routes/notebook/notebook.test.ts`

- [ ] **Step 1: Write the failing test** `shows the newest ten versions until Show all`: a notebook with 12 versions → 10 version buttons and a "Show all 12 versions" button; clicking it shows 12 and the button is gone, with focus moved to the 11th version's button.
- [ ] **Step 2: Run; fails.**
- [ ] **Step 3: Implement** `const VISIBLE = 10;` and `let showAll = $state(false)`. The list renders `versions.slice(0, VISIBLE)` unless `showAll` or the version on show (`onShow`) is beyond the first 10. The button is a quiet text button under the list, inside the MarginNote, labelled `Show all {versions.length} versions`, rendered only when `versions.length > VISIBLE && !showAll`.
- [ ] **Step 4: Run all gates; green.**
- [ ] **Step 5: Commit** `feat(notebook): show the newest ten versions, then Show all`.

### Task 4: History: no flash on Clear filters; topic lists checked against the bank

**Files:**
- Create: `web/src/lib/topics.ts` (`FORMATS`, `DOMAINS`, moved from `routes/history/+page.svelte:23-35`)
- Modify: `web/src/routes/history/+page.svelte`
- Test: `web/src/routes/history/history.test.ts`, `tests/topics/test_web_lists.py`

**Interfaces:**
- Produces: `export const FORMATS: readonly string[]`, `export const DOMAINS: readonly string[]` in `web/src/lib/topics.ts`, in `bank.py` order.

- [ ] **Step 1: Write the failing tests**
  - `test_web_topic_lists_match_the_bank` in `tests/topics/test_web_lists.py`: read `web/src/lib/topics.ts`, pull the quoted strings out of the `FORMATS` and `DOMAINS` array literals with a regex, assert they equal `bank.FORMATS` and `bank.DOMAINS`.
  - In `history.test.ts`, `clearing filters on an empty page never shows the no-sessions line`: filtered query returns `total: 0`; the unfiltered fetch is held pending; click Clear filters; assert "No sessions yet" is absent while pending and after it resolves with rows.
- [ ] **Step 2: Run; both fail.**
- [ ] **Step 3: Implement.** Move the lists to `lib/topics.ts` unchanged (checked 2026-11-29: they match `bank.py` today; the test guards future drift). The no-sessions branch reads whether the **loaded** list's query was filtered (a `$state` set alongside `list`, from the query `load` was called with), not the current URL query.
- [ ] **Step 4: Run all gates; green.**
- [ ] **Step 5: Commit** `fix(history): Clear filters never flashes No sessions yet; topic lists checked against the bank`.

### Task 5: Record: no kicker above the topic

**Files:**
- Modify: `web/src/routes/record/+page.svelte:457,681-685`
- Test: `web/src/routes/record/record.test.ts`

- [ ] **Step 1: Update the existing test** that asserts the "Try again" kicker (find it with `grep -n "Try again" record.test.ts`) to assert instead: with `?parent=`, no element precedes the topic heading inside `.stage`, and a line after the topic reads "Another take on this topic."
- [ ] **Step 2: Run; fails.**
- [ ] **Step 3: Implement.** Delete the `.kicker` paragraph and its CSS. Under the topic `h2`, when `parentId !== null`, render `<p class="again">Another take on this topic.</p>` in Newsreader `--step--1`, `--ink-2`, matching Today's `.meta` line.
- [ ] **Step 4: Run all gates; green.**
- [ ] **Step 5: Commit** `fix(record): the retry line sits under the topic, not above it`.

### Task 6: Shared helpers, proxy [::1], design-system wording

**Files:**
- Create: `web/src/lib/generations.ts` (moved from `lib/today/latest.ts`; delete that file and move its test to `lib/generations.test.ts`)
- Modify: `web/src/lib/labels.ts` (add `longDate`), `web/src/routes/+page.svelte:97-104`, `web/src/routes/sessions/[id]/+page.svelte:248-255`
- Modify: `web/src/routes/settings/+page.svelte:101-102`, `web/src/routes/notebook/+page.svelte:23-24`, `web/src/routes/history/+page.svelte:149-152`, `web/src/routes/stats/+page.svelte:53-56` (use `couldNot`)
- Modify: the five `generations()` importers; `web/src/lib/proxy.ts:17`; `docs/design-system.md:172,177`
- Test: `web/src/lib/proxy.test.ts`

**Interfaces:**
- Produces: `longDate(iso: string): string` in `lib/labels.ts` ("Tuesday 24 November", built on `localDate`); `generations()` from `#lib/generations.ts`.

- [ ] **Step 1: Write the failing test**: in `proxy.test.ts`, `http://[::1]:<vitePort>` is rewritten to the backend origin.
- [ ] **Step 2: Run; fails.**
- [ ] **Step 3: Implement.** Add `` `http://[::1]:${vitePort}` `` to `own`. Replace both local `longDate`s with the import. Replace `why()` in Settings and Notebook and the inline ternaries in History and Stats with `couldNot(e, '<what>')`, keeping each screen's exact sentence (`load your settings`, `save your settings`, `load the notebook`, `load that version`, `load your sessions`, `load your stats`). Move `generations`. In `docs/design-system.md`, line 172 drops "Start recording" from the list; line 177's example reads `Start speaking`.
- [ ] **Step 4: Run all gates; green.** Existing screen tests cover every error sentence; none should change.
- [ ] **Step 5: Commit** `refactor(web): share longDate, couldNot and generations; proxy accepts [::1]; design-system wording`.

### Task 7: E2E: bounded teardown, kept log, real chart

**Files:**
- Modify: `web/e2e/global-setup.ts:55,84` and teardown; `web/e2e/daily-session.spec.ts`

- [ ] **Step 1: Add the assertion** to the end of `daily-session.spec.ts`: `page.goto('/stats')`, then `expect(page.locator('[role="img"] svg').first()).toBeVisible()`.
- [ ] **Step 2: Implement.** The post-SIGKILL loop stops after `KILL_GRACE_MS` more and then gives up silently. When setup throws (health never answers, server exits), teardown keeps `server.log`: copy it to `web/test-results/server.log` before `rmSync`, and the thrown message names that path. Add `web/test-results/` to `.gitignore` if it is not already ignored.
- [ ] **Step 3: Run** `make build && make e2e`; green.
- [ ] **Step 4: Commit** `test(e2e): bounded teardown, keep the server log on failure, assert a real chart on stats`.

### Task 8: Segmented control and shared form and notice styles

**Files:**
- Create: `web/src/lib/ui/Segmented.svelte`, `web/src/lib/ui/Segmented.test.ts`
- Modify: `web/src/lib/ui/ThemeToggle.svelte`, `web/src/routes/stats/+page.svelte` (range switch, ~line 264), `web/src/lib/ui/index.ts`, `docs/design-system.md` (Segmented entry with props)
- Modify: `web/src/routes/layout.css` (shared `.notice`, `.teach`, field styles), and remove the per-screen copies from History, Settings, Stats, Notebook, Today, Record, Feedback

**Interfaces:**
- Produces: `<Segmented label: string, options: { value: T; label: string }[], value: T, onchange: (v: T) => void />`, rendering `role="group"` with `aria-label={label}` and one `button` per option with `aria-pressed`.

- [ ] **Step 0: Before screenshots.** Seed a scratch config (`uv run diction-diary seed --config <scratch>`; never `./data`), `make build`, serve with `--dev-fakes`, and capture Today, History, Settings, Stats and Notebook at 1280 px, light and dark, with the CDP driver. Keep them in the scratchpad.
- [ ] **Step 1: Write the failing test** `Segmented.test.ts`: three options; the chosen one has `aria-pressed="true"` and the others `"false"`; a click calls `onchange` with that value. The ThemeToggle and Stats tests must pass unchanged.
- [ ] **Step 2: Run; fails.**
- [ ] **Step 3: Implement** Segmented from ThemeToggle's current markup and CSS; ThemeToggle and the Stats range switch use it. Move the copied field, notice and teaching-line rules into `layout.css` once, keeping the most common declaration set; screens keep only real differences.
- [ ] **Step 4: Run all gates, including `make build` and `make e2e`; green.**
- [ ] **Step 5: After screenshots** at the same sizes; any visible difference is a defect to fix or to report. Send the before/after pairs to the user with SendUserFile.
- [ ] **Step 6: Commit** `refactor(web): Segmented control; shared field, notice and teaching styles`.

### Task 9: DESIGN.md brought in line (uncommitted)

Run by `impeccable-documenter` after Tasks 1–8, scan mode, uncommitted files only (`DESIGN.md`, `.impeccable/design.json`).

- [ ] **Step 1: Record the facts the code now holds.**
  - The Display Figures Rule covers **big** numbers (Young Serif). Small figures in tables and forms (History, Settings, Stats) are Newsreader with `tabular-nums`; Newsreader ships `tnum` (checked 2026-11-29: features `liga pnum rvrn tnum`).
  - Charts draw only filler and hedge series. A chart line can't be wavy, so filler is solid and hedge dotted, each paired with its kind colour.
  - The Segmented control, and the shared field, notice and teaching-line styles in `layout.css`.
  - Today's "Entry N" is the diary's day number; Record's retry line sits under the topic.
- [ ] **Step 2: Report any contradictions left** to the controller; do not change code.

---

Final: a whole-branch review (Opus, `superpowers:requesting-code-review`) over `main..plan3`, then `superpowers:finishing-a-development-branch`. Merge and push need the user's OK.
