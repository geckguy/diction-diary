# M0 transcription spike: results

**Decision (confirmed by the user, 2026-11-10): candidate D, CrisperWhisper 2.0
turbo.** It runs `nyralabs/CrisperWhisper2.0_turbo` via `crisperwhisper[transformers]`
2.0.4 on MPS.

| | D | B (CrisperWhisper 2.0 small, MLX) |
|---|---|---|
| Fillers caught | all | all |
| WER | 9.8% (6.2% on s1) | 14.6% |
| RTF | 0.43 | 0.03 |

- **Why D:** word accuracy feeds every downstream metric and every coach quote, and D
  installs from PyPI with no login.
- **The cost:** latency. Some 2-minute sessions may exceed the 90 s feedback target
  (spec §1). Load the model eagerly at startup.

Task 9 implements exactly the "Both candidates" and "If D" sections below, as
`transcribe/crisper_turbo.py`. B is the first fallback.

## Setup

- **Machine:** Apple M4 with 16 GB RAM, macOS, Python 3.13 in uv environments.
- **Samples:** two of the user's own recordings, recorded with ffmpeg avfoundation
  through the built-in MacBook Air mic at 48 kHz mono.
  - s1: 51.0 s
  - s2: 66.1 s
  - Total: 117 s
- **Fewer samples than planned.** The plan asked for 3–4; the user chose to proceed
  with 2. The evidence is correspondingly thin.
- **Hand counts are approximate.** The user listened once: s1 = 7, s2 = 6
  (um/uh/er/hmm).
- **Run settings:** each candidate ran once with `language="en"` and an untimed
  warm-up. Model load is excluded from RTF. Each package's decoding defaults were left
  as they are; see "Not like for like" below.

## Results

| Candidate | Model and runtime | Fillers found (s1 / s2) | Recall vs hand count | RTF s1 / s2 / overall | Timestamps | Size |
|---|---|---|---|---|---|---|
| A | `nyrahealth/CrisperWhisper` (v1, large) via transformers 4.47.1 on MPS (greedy decoding, batch 1, fp16) | 10* / 6 | 100% | 1.344 / 0.900 / **1.093** | OK | 3.2 GB |
| B | `amal-david/CrisperWhisper2.0_small-MLX` via `crisperwhisper-mlx` 0.2.0 | 11* / 6 | 100% | 0.030 / 0.030 / **0.030** | OK | 481 MB |
| C | `mlx-community/whisper-large-v3-turbo` via `mlx-whisper`, with the filler-priming `initial_prompt` | 2 / 6 | 62% | 0.217 / 0.677 / 0.477 | OK | 1.6 GB |
| D | `nyralabs/CrisperWhisper2.0_turbo` via `crisperwhisper[transformers]` 2.0.4 on MPS (fp16) | 10* / 6 | 100% | 0.337 / 0.509 / **0.434** | OK | 1.6 GB |

`*` means more fillers were found than were hand-counted. Recall is capped at 100% per sample.

Bars: recall ≥ 80% and RTF ≤ 0.5. **B and D pass both. A fails on speed. C fails on recall.**
D's s2 on its own (0.509) is just over the bar.

### The over-counts are real fillers

Recall is a count ratio, not a position-matched score. But when the fillers are
aligned by timestamp, the candidates agree:

- **s1:**
  - B and D agree on all 10 of D's filler positions, to within about 0.05 s.
  - A independently finds 8 of the 10.
  - B's one extra is at 46.06 s ("but `[UH]` aunty").
- **s2:** B, C and D agree on all 6 positions.

So s1 has about 10 fillers, and the single-listen hand count of 7 was an undercount.
C finds only 2 of them: even with the priming prompt, it writes "the new planned data
dictionary" where D writes "the new `[UH]` planned `[UM]` data dictionary".

### Word accuracy

WER is scored against the user's typed reference transcripts, `samples/s1.ref.txt`
and `samples/s2.ref.txt`. Fillers, bracketed tokens and punctuation are ignored, and
numbers are written as words.

| Candidate | WER s1 | WER s2 | WER overall |
|---|---|---|---|
| B | 15.4% | 14.1% | 14.6% |
| C | 11.5% | 12.4% | 12.1% |
| **D** | **6.2%** | 12.4% | **9.8%** |

**s1 is the cleaner test.** The s2 reference reads as a cleaned-up retelling, so its
WER inflates every candidate about equally. In about 10 places, all three models
agree with one another but not with the reference. Examples:

| s2 reference | B, C and D all wrote |
|---|---|
| "we rushed" | "we we rushed" |
| "all of that happened" | "all of that added up" |
| "we were thirty minutes" | "we were like thirty minutes late" |
| "goes to Ahmedabad" | "goes back to Ahmedabad" |
| "um the situation" | "I I th- the situation" |

So the s2 differences between candidates mean little. The s1 column shows the real
gap: **D makes about 60% fewer word errors than B on s1, and about 33% fewer
overall.**

Same phrases across candidates:

| Said (per the reference) | B | C | D |
|---|---|---|---|
| "or whatever it is called, I forgot the name" (s1) | "over what is called if I got the name" | exact | exact |
| "We were late thirty minutes" (s1) | "We would lay at thirty" | exact | exact |
| "goes to Ahmedabad" (s2) | "goes back to another" | "goes back to Ahmedabad" | "goes back to Ahmedabad" |
| "We started at six" (s1) | "stopped" | "stopped" | exact (A also: "started") |

Proper names are wrong in every candidate.

**s1 has 8 fillers, not 7.** The user's s1 reference marks 8 (um ×6, uh, ah),
against the first count of 7. D and B find 10 at matching timestamps, so the
reference itself probably misses 2.

To re-score without re-running the models:

    uv run --no-project python spikes/transcription/eval.py --candidate X --score-only

### Not like for like

The two packages have different decoding defaults, and the spike measured each with
its own:

| | B: `crisperwhisper-mlx` 0.2.0 | D: `crisperwhisper` 2.0.4 |
|---|---|---|
| `temperature_fallback` default | `False` | `True` |
| Effect | One decode pass | Retries harder audio, which can raise RTF but may improve words |

The longform strategy is the same for both: `"continuation"`, chunk 30 s, stride 26 s.
Task 9 must use the measured setting for whichever candidate is chosen.

### Other caveats

- **C drifted into Hangul** at the end of s2 before the language was pinned to
  English.
- **A loses text.** Its s2 has a 22.8 s hole with 8 zero-length words, about 70 words
  dropped. It also ran out of MPS memory with beam search on 16 GB. A is superseded by
  D, which uses the same model family at version 2.0, is faster and comes as an
  official package.

### Latency against the spec

The spec (§1) targets feedback typically under 90 s after stopping, for 1–2 minute
recordings. The coach call (`claude -p`) comes on top of every row below.

| | B | D |
|---|---|---|
| Transcribing 1 min of audio | ~2 s | ~26 s |
| Transcribing 2 min of audio | ~4 s | ~52–61 s |
| First session after `serve` starts, if the model loads on the first transcribe | warm load not measured; the 54 s first load included the download | 24.5 s warm load + ~8 s warm-up + 52–61 s ≈ **85–94 s before the coach call** |

**Either way:** Task 9 should load the weights eagerly in the startup `ensure_model`
thread, not lazily on the first `transcribe`.

**With D:** 2-minute sessions will often miss 90 s once the coach call is added.

**With B:** nearly the whole budget is left for the coach.

## Integration notes for Task 9

**Both candidates:**
- **Licence:** CrisperWhisper 2.0's weights and tokenizer come under the **nyra health
  Non-Commercial Research License**, which also covers the model's **outputs**, so it
  applies to the transcripts too. The Python packages themselves are MIT. Whether
  daily personal practice counts as "non-commercial research" is the user's call. The
  README licence note (spec §11, §14) must name this licence and say that it covers
  outputs. (CC BY-NC 4.0 is the v1 licence, candidate A, and does not apply.)
- **Download and load:** download with progress, then load from a local path. This
  keeps loads offline, and it gives `ensure_model(progress)`, `status()` and
  `is_ready()` something to report.
  - **Download:** `huggingface_hub.snapshot_download(repo_id, tqdm_class=<progress
    adapter>)`. It returns a local directory.
    - **Progress granularity depends on the hub version.** In hub ≥ 1.0,
      `tqdm_class` drives byte-level bars.
    - Under hub < 1.0, it drives only the "Fetching N files" bar. D's
      `transformers==4.57.6` pin forces `huggingface-hub>=0.34,<1.0`, and D's weights
      are a single 1.6 GB `model.safetensors`. So a "downloading 42%" readout can't
      track bytes for D unless the weights file is downloaded separately with
      `hf_hub_download`, which reports bytes.
  - **Load:** pass that directory to the constructor. Both packages accept a local
    path.
  - **Readiness:** hub < 1.0 returns the snapshot folder even after an interrupted
    download, so `snapshot_download(repo_id, local_files_only=True)` alone is not
    enough. Also require
    `huggingface_hub.try_to_load_from_cache(repo_id, "model.safetensors")` to return a
    path.
  - **Why D needs this:** with a repo id instead of a path, D's `detect_model_version`
    calls `hf_hub_download` on every construction, and it silently assumes v2 when
    offline.
- **Word text:** `.strip()` each word's text, as `eval.py` does.
- **Fillers are bracketed tokens:** `[UM]` and `[UH]`. A spoken "hmm" comes out as
  `[UM]`, so a per-term "hmm" count is lost. Task 10's lexicon maps the brackets to
  um/uh.
- **Non-speech event tokens:** `[breath]` and `[laughter]`.
  - The adapter keeps them in `words` as they are, because spec §4.3's `Word` has no
    kind field.
  - Task 10's lexicon classifies them as non-speech.
  - The analyser excludes them from `word_count`, WPM, MTLD and the other vocabulary
    metrics.
  - When measuring pauses (`pauses_gt_1s` and the 0.7 s sentence split), the
    analyser treats them as silence, not as speech.
- **Truncated words:** for example `th-`. These are useful signals for restarts.
- **Repeats are kept:** for example "I I I I". This is good for repetition findings.
- **Timestamps:** never negative or out of order. The largest inter-word gap was
  1.8 s (B 1.78 s, D 1.62 s), so pauses show up. Clamp `end` to the audio duration.
- **Confidence:** no word confidence was measured for either candidate, so the
  adapter sets `Word.confidence = None`. D's API offers one (see "If D").
- **To measure in Task 9's live test:**
  - a 2–3 minute recording, end to end;
  - the warm model load;
  - peak RSS, given A's out-of-memory failure on 16 GB alongside a browser and
    `claude -p`.

**If B: `crisperwhisper-mlx` 0.2.0**
- **Install:** the package is not on PyPI. Pin the git commit:

      crisperwhisper-mlx @ git+https://github.com/Amal-David/crisperwhisper-2-mlx.git@bd38e0020c3d22a6daa91ffc62f48be405030137

  It was tested with mlx 0.32 and mlx-audio 0.4.6. Auto mode in this session blocks
  git installs, so the user installed it by hand, and Task 9 will hit the same block.
- **Access:** the repo is gated. The user must run `hf auth login` and accept the
  licence on the model page. On a 401, the health panel should say exactly that.
- **Load:**

      CrisperWhisperMLX(local_dir)

  The first load took 54 s, including the 487 MB download. Warm-up took 1.3 s.
- **Transcribe:**

      model.transcribe(str(wav), mode="verbatim", word_timestamps=True, language="en")

  It returns `.words` with `.word`, `.start` and `.end`. Keep the default
  `temperature_fallback=False`, which is what was measured.
- **Zero-duration words:** some have `end == start` (2 in s2).
- **Long audio:** the model card's 30 s warning applies to the separate `verbatimize`
  method, not to `transcribe(mode="verbatim")`, which Task 9 uses. `transcribe`
  defaults to continuation longform and handled 51 s and 66 s in full. Still test it
  with 2–3 minute audio.
- **No temperature fallback:** B's README says it is not implemented, so the setting
  gap with D can only be closed from D's side, with `temperature_fallback=False`.

**If D: `crisperwhisper[transformers]` 2.0.4**
- **Install:** the package is on PyPI under the MIT licence. Task 9's
  `pyproject.toml` must pin `transformers==4.57.6` itself, because the package only
  requires `>=4.40`. Unpinned, transformers 5.22.2 crashes in `generate`. torch comes
  with the extra, but its version was not recorded. The CTranslate2 backend has no
  macOS wheels.
- **Access:** the repo is not gated, so no login is needed.
- **Load:**

      CrisperWhisperModel(local_dir, backend="transformers", device="mps", compute_type="float16")

  The first load took 140 s, including the download. A warm load takes 24.5 s.
  Warm-up took 8 s.
- **Transcribe:**

      model.transcribe(str(wav), language="en", word_timestamps=True)

  It returns `.words` with `.word`, `.start` and `.end`. It decodes greedily and uses
  the default `temperature_fallback=True`, which is what was measured.
- **Confidence:** `word_confidence=True` exists in the API but was **not exercised by
  the spike**, and RTF was measured without it. It adds a teacher-forced pass and
  needs continuation longform. Measure its RTF cost before enabling it.

## Fallback

If D breaks, or its latency proves unacceptable in daily use, switch to B (see "If B"). After
that, fall back to C, `mlx-whisper` with `whisper-large-v3-turbo`. It needs
`language="en"` and the priming prompt. Expect missed fillers, and treat the coach's
`llm_fillers_confirmed_per_min` as the stronger filler signal. A Parakeet MLX build
(spec §4.2) was not tested.

## Reproduce

See `README.md` for the per-candidate commands. Raw outputs go to `out/`, which is
gitignored.
