# Transcription spike (M0)

Throwaway. Decides which local verbatim transcriber (keeps "um/uh") Diction Diary uses.

## Samples

Record 3-4 mono 60-90 s WAVs (never committed; `samples/` is gitignored):

    ffmpeg -f avfoundation -i ":0" -t 90 -ac 1 -ar 16000 spikes/transcription/samples/s1.wav

Optionally hand-count um/uh/er/hmm per sample in `spikes/transcription/samples/counts.toml`,
keyed by file stem:

    s1 = 12
    s2 = 9

## Run (one candidate per run, each in its own env)

    # A: CrisperWhisper via transformers + MPS. The model card recommends the nyrahealth transformers
    # fork; stock transformers 4.47.1 was verified to work for word timestamps (newer releases crash
    # in _extract_token_timestamps, and 4.43 fails to build tokenizers on py3.13).
    uv run --with torch --with accelerate --with "transformers==4.47.1" --with "numpy<2.3" \
      python spikes/transcription/eval.py --candidate A spikes/transcription/samples/*.wav

    # B: CrisperWhisper 2.0 small MLX (GATED: run `hf auth login` and accept the license on the HF page first)
    uv run --with "git+https://github.com/Amal-David/crisperwhisper-2-mlx.git@bd38e0020c3d22a6daa91ffc62f48be405030137" --with huggingface_hub \
      python spikes/transcription/eval.py --candidate B spikes/transcription/samples/*.wav

    # C: mlx-whisper large-v3-turbo with a filler-priming initial prompt
    uv run --with mlx-whisper \
      python spikes/transcription/eval.py --candidate C spikes/transcription/samples/*.wav

    # D: CrisperWhisper 2.0 turbo via the official PyPI `crisperwhisper` package (transformers backend, MPS).
    # transformers 5.x (what uv resolves by default) crashes in generate; the model config's 4.57.6 works.
    # D2 = same with nyralabs/CrisperWhisper2.0_medium (use --candidate D2).
    uv run --with "crisperwhisper[transformers]" --with "transformers==4.57.6" \
      python spikes/transcription/eval.py --candidate D spikes/transcription/samples/*.wav

    # Dnf: D without temperature fallback (same output as D). D2 / D3: CrisperWhisper 2.0 medium / large.
    # Same --with line as D; only --candidate changes.
    uv run --with "crisperwhisper[transformers]" --with "transformers==4.57.6" \
      python spikes/transcription/eval.py --candidate Dnf spikes/transcription/samples/*.wav
    uv run --with "crisperwhisper[transformers]" --with "transformers==4.57.6" \
      python spikes/transcription/eval.py --candidate D2 spikes/transcription/samples/*.wav
    uv run --with "crisperwhisper[transformers]" --with "transformers==4.57.6" \
      python spikes/transcription/eval.py --candidate D3 spikes/transcription/samples/*.wav

    # E / E2: CrisperWhisper 2.0 turbo GGML (f16 / q5_0) via pywhispercpp (Metal wheel). Needs ffmpeg on PATH.
    uv run --with pywhispercpp==1.5.1 --with huggingface_hub --with numpy \
      python spikes/transcription/eval.py --candidate E spikes/transcription/samples/*.wav

    # Ep / E2p: control for E / E2: plain segment decoding, suppression off, print_special=True
    # (same --with line as E; --candidate Ep or E2p; segment-level timestamps only)

    # F: Parakeet TDT 0.6B v2 via parakeet-mlx (0.6.0+ is newer than the cutoff; 0.5.3 used)
    uv run --with "parakeet-mlx==0.5.3" \
      python spikes/transcription/eval.py --candidate F spikes/transcription/samples/*.wav

    # V1: Voxtral Mini 4B Realtime (4-bit MLX) via mlx-audio; text only, no word timestamps
    uv run --with "mlx-audio==0.6.2" \
      python spikes/transcription/eval.py --candidate V1 spikes/transcription/samples/*.wav

    # V2: Voxtral Mini 3B 2507 via transformers transcription mode; text only, no word timestamps
    uv run --with torch --with accelerate --with "transformers==4.57.6" --with "mistral-common[audio]==1.12.0" --with soundfile --with librosa \
      python spikes/transcription/eval.py --candidate V2 spikes/transcription/samples/*.wav

    # Re-score a previous run (WER/recall) without re-running the model
    uv run python spikes/transcription/eval.py --candidate C --score-only

Output: per-sample transcript, filler count, word count, timestamp sanity, RTF (model load
excluded, reported separately), a summary table with filler recall vs `counts.toml`
(`*` = more fillers found than hand-counted; recall is capped at 100% per sample), and
`out/<candidate>.json` (gitignored) with normalised words `{text,start,end,confidence|None}`.

Certain fillers counted: um, uh, er, erm, hmm, ah (case-insensitive, punctuation/brackets
stripped, elongated forms like umm/uhh/hmmm included).

WER: if `samples/<stem>.ref.txt` exists, WER is computed vs that reference (plain word
Levenshtein). Both sides are lowercased, stripped of punctuation, bracketed tokens
(`[UM]`, `[breath]`) and the certain fillers, so it measures words only. No number
normaliser: "30" vs "thirty" counts as an error, so write the reference the way the
transcriber writes numbers (or accept the penalty).
