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

Output: per-sample transcript, filler count, word count, timestamp sanity, RTF (model load
excluded, reported separately), a summary table with filler recall vs `counts.toml`
(`*` = more fillers found than hand-counted; recall is capped at 100% per sample), and
`out/<candidate>.json` (gitignored) with normalised words `{text,start,end,confidence|None}`.

Certain fillers counted: um, uh, er, erm, hmm, ah (case-insensitive, punctuation/brackets
stripped, elongated forms like umm/uhh/hmmm included).
