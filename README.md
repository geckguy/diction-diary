# Diction Diary

Diction Diary is a daily speaking-practice app that runs on your own Mac. Each day it gives you one topic. You can prepare for a few minutes, then you speak about it for a minute or two. The app transcribes the recording word for word, fillers included, measures how you spoke, and has Claude review it: what to change, what went well, and one thing to focus on next time. It keeps your history, so the coach can point to your trends and the Stats page can show whether you are improving.

It coaches how you speak (fillers, hedges, repetition, structure, word choice), not what you say.

![Today: the day's topic, yesterday's focus and the current streak](docs/screenshots/today-light.png)

![Feedback: the coach's notes, the next focus and the rubric](docs/screenshots/feedback-light.png)

![Feedback in dark mode: the transcript with fillers, hedges and overused phrases marked](docs/screenshots/transcript-dark.png)

![Stats in dark mode: streaks, a calendar of sessions and trend charts](docs/screenshots/stats-dark.png)

The screenshots show made-up history from `diction-diary seed`.

## How it works

- The backend is Python ([Robyn](https://robyn.tech)) with a single SQLite database. It serves the web app and a JSON API on `127.0.0.1`.
- The frontend is a SvelteKit single-page app in `web/`, built to static files.
- Speech is transcribed locally by [CrisperWhisper 2.0 turbo](https://huggingface.co/nyralabs/CrisperWhisper2.0_turbo) on PyTorch with Apple's GPU (MPS). It keeps fillers such as "um" and "uh" in the transcript.
- A deterministic Python pass measures pace, pauses, fillers, hedges, repetition, vocabulary and structure.
- The coach is Claude, run through the Claude Code CLI (`claude -p`) with your existing login. Each review is an isolated call with no tools, no MCP servers, no settings and no project files.
- The coach keeps a notebook of your habits, which it rewrites after each review. You can read it on the Notebook page, and a copy is kept as `notebook.md` in the data folder.

## Requirements

- macOS on Apple Silicon. The speech model runs on the GPU through MPS.
- Python 3.13, managed by [uv](https://docs.astral.sh/uv/). uv installs Python for you.
- Node 24 with [pnpm](https://pnpm.io). `web/.nvmrc` pins Node 24; Node 23 also works.
- ffmpeg on your `PATH`: `brew install ffmpeg`.
- The [Claude Code](https://docs.claude.com/en/docs/claude-code) CLI on your `PATH`, logged in with:

  ```sh
  claude auth login
  ```

  Opening plain `claude` interactively does not log the CLI in. Run `claude auth login` once in a terminal.

## Setup

```sh
make setup
```

This runs `uv sync` and `pnpm --dir web install`, and copies `config.example.toml` to `config.toml` if you don't have one yet.

To use the app:

```sh
make build
uv run diction-diary
```

`make build` builds the web app into `web/build`. `uv run diction-diary` (the same as `uv run diction-diary serve`) starts the server; open <http://127.0.0.1:8765>. In Safari you can use **File → Add to Dock** to give it its own window. Stop the server with Ctrl-C.

To work on the app:

```sh
make dev
```

This starts the backend and the Vite dev server together, with hot reload; Ctrl-C stops both. Open the URL Vite prints (normally <http://localhost:5173>). Vite forwards `/api` to the backend's port. Extra arguments go to `diction-diary serve` through `SERVE_ARGS`, for example:

```sh
make dev SERVE_ARGS="--dev-fakes --config /tmp/dd/config.toml"
```

## The first run

On first launch the speech model is not on your Mac yet. The server starts at once and downloads it in the background from Hugging Face (`nyralabs/CrisperWhisper2.0_turbo`, about 1.6 GB) into the standard Hugging Face cache, then loads it into memory. Later starts load it from the cache.

Until recording is possible, the Today page shows **Getting ready**: a checklist of what recording needs, with download progress and the fix for anything missing.

- **ffmpeg** missing: install it with `brew install ffmpeg`, then restart Diction Diary.
- **Speech model**: wait for the download and the load to finish. If the load fails, **Try loading again** restarts it; the server log has the full reason.
- **Data folder**: the `data_dir` from your config must be writable.

Press **Re-check** after fixing something. Recording needs ffmpeg, the data folder and the speech model.

The Claude login does not block recording. If `claude` is not logged in, Today shows a line telling you to run `claude auth login`. You can still record: the session gets its transcript and measurements, and ends as "review pending" (`coach_pending`). Once you have logged in, open the session and press **Re-run review**.

## Configuration

All configuration is in `config.toml` in the repo root, which `make setup` creates from `config.example.toml`. Every key is optional. Pass another file with `--config PATH`.

| Key                     | Default           | What it sets                                                                         |
| ----------------------- | ----------------- | ------------------------------------------------------------------------------------ |
| `host`                  | `"127.0.0.1"`     | The address the server binds to.                                                     |
| `port`                  | `8765`            | The port the server listens on. There is no `--port` flag.                           |
| `data_dir`              | `"data"`          | The folder for the database (`diction.db`), recordings (`audio/`) and `notebook.md`. |
| `web_dir`               | `"web/build"`     | The built web app the server serves.                                                 |
| `transcriber`           | `"crisper_turbo"` | The speech-to-text engine.                                                           |
| `provider`              | `"claude_code"`   | The coach provider.                                                                  |
| `model`                 | `"opus"`          | The model the coach uses. Settings offers `opus`, `sonnet` and `haiku`.              |
| `effort`                | `"medium"`        | The coach's reasoning effort: `low`, `medium`, `high`, `xhigh` or `max`.             |
| `prep_seconds`          | `300`             | Preparation time before recording. `0` hides Prep. Range 0–900.                      |
| `min_record_seconds`    | `60`              | The low end of the length to aim for, marked on the timer. Range 10–600.             |
| `target_record_seconds` | `120`             | The recording length to aim for. Range 10–600.                                       |
| `max_record_seconds`    | `180`             | Recording stops automatically at this length. Range 30–600.                          |
| `short_warning_seconds` | `20`              | Shorter recordings get a "submit anyway or redo" warning. Range 5–600.               |
| `coach_timeout_seconds` | `180`             | How long to wait for the coach before giving up.                                     |

The server refuses to start on a bad config file. It names the problem: an unknown key, a value of the wrong type, an `effort` outside the list, a number outside its range, or recording lengths that don't fit together. The lengths must satisfy `short_warning_seconds <= min_record_seconds <= target_record_seconds <= max_record_seconds`.

### Settings and config.toml

The Settings page edits `model`, `effort`, the prep time and the four recording lengths. It stores them in the database, and **stored values override `config.toml`**. Settings saves only the values you change, but changing any one recording length saves all four. Once a value is saved in Settings, changing it in `config.toml` has no effect, and there is no reset: change it in Settings instead. Model and effort changes apply to the next review without a restart. If a stored value stops being valid against `config.toml` (for example, the recording lengths no longer fit together), the app falls back to the config values.

`provider` and `transcriber` are shown in Settings but can only be changed in `config.toml`, followed by a restart. So can `host`, `port`, `data_dir`, `web_dir` and `coach_timeout_seconds`.

## Commands

| Command                                              | What it does                                                                                                                                                        |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make setup`                                         | Installs Python and web dependencies, and creates `config.toml` if missing.                                                                                         |
| `make dev`                                           | Runs the backend and the Vite dev server together.                                                                                                                  |
| `make build`                                         | Builds the web app into `web/build`.                                                                                                                                |
| `make test`                                          | Runs the Python tests (`uv run pytest`) and the web unit tests (Vitest).                                                                                            |
| `make lint`                                          | Runs `ruff check`, `ruff format --check`, `svelte-check` and a Prettier check.                                                                                      |
| `make e2e`                                           | Runs the Playwright end-to-end test. It builds the app, serves it with `--dev-fakes` from a temporary data folder, and drives your installed Google Chrome.         |
| `uv run pytest -m live`                              | Runs the opt-in live tests, which download and load the real speech model and make one real `claude -p` call. `make test` skips them.                               |
| `uv run diction-diary serve [--config PATH]`         | Starts the server. `serve` is the default command.                                                                                                                  |
| `uv run diction-diary process AUDIO [--topic ID]`    | Runs one recording through the whole pipeline with the real model and coach, and prints the review and the time spent in each stage. It is stored as a new session. |
| `uv run diction-diary seed --config PATH [--days N]` | Fills an empty database with made-up history (42 days by default), for working on the screens.                                                                      |
| `--dev-fakes`                                        | For `serve` and `process`: uses a fake transcriber and a fake coach instead of the real model and `claude`, and exposes `/api/_debug` routes.                       |

`seed` needs `--config`, and refuses to touch the default `data` folder or a database that already has sessions, so it cannot overwrite your real diary. For example:

```sh
mkdir -p /tmp/dd
printf 'data_dir = "/tmp/dd/data"\nport = 8770\n' > /tmp/dd/config.toml
uv run diction-diary seed --config /tmp/dd/config.toml
uv run diction-diary serve --dev-fakes --config /tmp/dd/config.toml
```

## Adding a coach provider

A coach provider is any object that matches the `CoachProvider` protocol in `src/diction_diary/coach/base.py`:

```python
class CoachProvider(Protocol):
    name: str
    model: str

    def review(self, req: ReviewRequest) -> ReviewResponse: ...
```

- `review` gets a `ReviewRequest` with the topic, transcript, analysis, notebook, trend digest, recent sessions and last focus. It returns a `ReviewResponse` (`src/diction_diary/coach/schema.py`).
- `render_prompt(req)` in `src/diction_diary/coach/prompt.py` turns a request into the full prompt text, and `review_json_schema()` gives the JSON schema of the reply. `src/diction_diary/coach/claude_code.py` shows both in use.
- On failure, raise `CoachError("timeout" | "exit" | "invalid", message)`. The session then ends as `coach_pending`, with a **Re-run review** button.
- If the provider has `model` and `effort` attributes, Settings sets them at startup and whenever they are changed. Set `takes_settings = False` on the class to opt out.

Then register it in `make_coach` in `src/diction_diary/__main__.py`, which maps the `provider` config key to a class, and set `provider` in `config.toml`. Note that the health checks still look for the `claude` CLI and its login whatever the provider.

## Adding a transcriber

A transcriber matches the `Transcriber` protocol in `src/diction_diary/transcribe/base.py`:

```python
class Transcriber(Protocol):
    name: str

    def status(self) -> ModelStatus: ...

    def is_ready(self) -> bool: ...

    def ensure_model(
        self, progress: Callable[[float | None], None] | None = None
    ) -> None: ...

    def transcribe(self, wav: Path) -> Transcript: ...
```

- `ensure_model` downloads and loads the model. The server calls it on a background thread at startup, and `status()` feeds the Getting ready panel (`checking`, `missing`, `downloading` with a progress fraction, `loading`, `ready` or `error`).
- `transcribe` gets a 16 kHz mono WAV and returns a `Transcript` of `Word`s with start and end times in seconds (`src/diction_diary/models.py`).
- Write fillers as `[UM]` and `[UH]`, and non-speech events as `[breath]` and `[laughter]`, as CrisperWhisper does. The analyser relies on these tokens.
- Raise `TranscriberError` if the model can't be loaded, or isn't loaded when `transcribe` is called.
- Keep heavy imports (torch and the like) inside the methods, so that importing the module stays cheap.

Then add it to `ADAPTERS` in `src/diction_diary/transcribe/base.py` (config key to module and class), set `transcriber` in `config.toml` and restart. `src/diction_diary/transcribe/crisper_turbo.py` is the real example; `src/diction_diary/transcribe/fake.py` is the smallest one.

## Privacy

Everything stays on your Mac except the review request sent to Claude.

- **Kept locally:** your recordings (in `data_dir/audio/`), the database, the transcripts and the coach's notebook. ffmpeg converts each recording to a temporary WAV for transcription and deletes it afterwards.
- **Audio never leaves your Mac.** Transcription runs locally.
- **Sent to Claude for each review** (through your Claude Code login): the session date and attempt number, the topic (with its format, its familiarity and any primer), the transcript with word timings turned into pause markers, the measured stats and the flagged spans, the coach's notebook, a digest of your weekly trends, a one-line summary of your recent sessions (date, topic, gist, focus and whether you followed it), yesterday's focus, and, for a second take of the same topic, the coach's review of the first take.
- **Downloaded once:** the speech model, from Hugging Face, on first run.

## Licensing

- The code in this repository is under the MIT licence; see [LICENSE](LICENSE).
- The CrisperWhisper 2.0 weights are under the **nyra health Non-Commercial Research License**, which also covers the model's outputs: the transcripts it produces.
- The fonts, Young Serif and Newsreader, are under the SIL Open Font License 1.1.

The design system is described in [docs/design-system.md](docs/design-system.md).
