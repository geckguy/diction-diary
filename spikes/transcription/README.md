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
