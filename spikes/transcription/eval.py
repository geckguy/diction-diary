"""M0 spike: evaluate local verbatim transcribers. Throwaway; does not ship.

Run one candidate per invocation (each has its own deps), see README.md:
    uv run --with <deps> python spikes/transcription/eval.py --candidate A samples/*.wav

Every candidate is normalised to words: {"text", "start", "end", "confidence"|None}.
"""

import argparse
import gc
import json
import re
import sys
import tempfile
import time
import tomllib
import wave
from pathlib import Path

HERE = Path(__file__).parent
PROMPT = "Umm, let me think, like, hmm... uh, so, you know, I mean—"
REPO_A = "nyrahealth/CrisperWhisper"
REPO_B = "amal-david/CrisperWhisper2.0_small-MLX"
REPO_C = "mlx-community/whisper-large-v3-turbo"

# um, uh, er, erm, hmm, ah, including elongated forms (umm, uhh, hmmm, ...)
FILLER_RE = re.compile(r"^(?:u+h*m+|u+h+|e+r+m*|h+m+|a+h+)$")


def norm_word(text):
    return re.sub(r"[^a-z]", "", text.lower())


def count_fillers(words):
    return sum(1 for w in words if FILLER_RE.match(norm_word(w["text"])))


def word(text, start, end, conf=None):
    return {"text": text.strip(), "start": start, "end": end, "confidence": conf}


def audio_seconds(path):
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def timestamp_problem(words):
    """First violation of: starts non-decreasing, end >= start. None if sane."""
    prev = None
    for i, w in enumerate(words):
        s, e = w["start"], w["end"]
        if s is None or e is None:
            return f"word {i} {w['text']!r}: missing timestamp (start={s}, end={e})"
        if e < s:
            return f"word {i} {w['text']!r}: end {e:.2f} < start {s:.2f}"
        if prev is not None and s < prev:
            return f"word {i} {w['text']!r}: start {s:.2f} < previous start {prev:.2f}"
        prev = s
    return None


# ---- candidates: each returns (transcribe_fn(path) -> words, model_label) ----


def load_a():
    import torch
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor, pipeline

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    dtype = torch.float16 if device == "mps" else torch.float32
    model = AutoModelForSpeechSeq2Seq.from_pretrained(
        REPO_A, torch_dtype=dtype, low_cpu_mem_usage=True, use_safetensors=True
    ).to(device)
    proc = AutoProcessor.from_pretrained(REPO_A)
    pipe = pipeline(
        "automatic-speech-recognition",
        model=model,
        tokenizer=proc.tokenizer,
        feature_extractor=proc.feature_extractor,
        chunk_length_s=30,
        batch_size=1,
        return_timestamps="word",
        torch_dtype=dtype,
        device=device,
    )

    def run(path):
        out = pipe(
            str(path),
            generate_kwargs={"language": "en", "task": "transcribe", "num_beams": 1},
        )
        if device == "mps":
            gc.collect()
            torch.mps.empty_cache()
        return [
            word(c["text"], c["timestamp"][0], c["timestamp"][1]) for c in out["chunks"]
        ]

    return run


def load_b():
    from crisperwhisper_mlx import CrisperWhisperMLX
    from huggingface_hub import snapshot_download

    # Gated repo: needs a prior `hf auth login` + accepted license (user's job).
    model = CrisperWhisperMLX(snapshot_download(REPO_B))

    def run(path):
        res = model.transcribe(
            str(path), mode="verbatim", word_timestamps=True, language="en"
        )
        return [
            word(w.word, w.start, w.end, getattr(w, "probability", None))
            for w in (res.words or [])
        ]

    return run


def load_c():
    import mlx.core as mx
    import mlx_whisper
    from mlx_whisper.transcribe import ModelHolder

    ModelHolder.get_model(REPO_C, mx.float16)  # force load now, excluded from RTF

    def run(path):
        res = mlx_whisper.transcribe(
            str(path),
            path_or_hf_repo=REPO_C,
            word_timestamps=True,
            initial_prompt=PROMPT,
            language="en",
        )
        return [
            word(w["word"], w["start"], w["end"], w.get("probability"))
            for seg in res["segments"]
            for w in seg.get("words", [])
        ]

    return run


CANDIDATES = {"A": load_a, "B": load_b, "C": load_c}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True, choices=sorted(CANDIDATES))
    ap.add_argument("wavs", nargs="+", type=Path)
    args = ap.parse_args()

    counts_path = HERE / "samples" / "counts.toml"
    counts = tomllib.loads(counts_path.read_text()) if counts_path.exists() else {}

    t0 = time.perf_counter()
    run = CANDIDATES[args.candidate]()
    load_s = time.perf_counter() - t0
    print(f"[{args.candidate}] model load: {load_s:.1f}s (excluded from RTF)")

    # untimed warm-up on the first ~2 s of the first sample (steady-state RTF)
    with tempfile.TemporaryDirectory() as tmp:
        warm = Path(tmp) / "warmup.wav"
        with wave.open(str(args.wavs[0])) as src, wave.open(str(warm), "wb") as dst:
            dst.setparams(src.getparams())
            dst.writeframes(src.readframes(2 * src.getframerate()))
        t0 = time.perf_counter()
        run(warm)
        print(f"[{args.candidate}] warm-up: {time.perf_counter() - t0:.1f}s (untimed)")

    results = []
    for path in args.wavs:
        dur = audio_seconds(path)
        t0 = time.perf_counter()
        words = run(path)
        proc_s = time.perf_counter() - t0
        transcript = " ".join(w["text"] for w in words)
        fillers = count_fillers(words)
        problem = timestamp_problem(words)
        r = {
            "sample": path.stem,
            "audio_s": dur,
            "process_s": proc_s,
            "rtf": proc_s / dur,
            "word_count": len(words),
            "filler_count": fillers,
            "hand_count": counts.get(path.stem),
            "timestamp_problem": problem,
            "transcript": transcript,
            "words": words,
        }
        results.append(r)
        print(f"\n--- {path.name} ({dur:.1f}s) ---\n{transcript}")
        print(
            f"fillers={fillers} words={len(words)} RTF={r['rtf']:.3f} "
            f"timestamps={'OK' if problem is None else 'BAD: ' + problem}"
        )

    print(f"\n=== Candidate {args.candidate} summary (load {load_s:.1f}s) ===")
    print(
        f"{'sample':<12}{'audio_s':>8}{'words':>7}{'fillers':>8}{'hand':>6}{'recall':>8}{'RTF':>7}  ts"
    )
    tot_found = tot_hand = 0
    for r in results:
        hand = r["hand_count"]
        recall = ""
        if hand is not None:
            # cap at hand count so over-counts don't inflate recall
            found = min(r["filler_count"], hand)
            tot_found += found
            tot_hand += hand
            recall = f"{found / hand:.0%}" if hand else "n/a"
            if r["filler_count"] > hand:
                recall += "*"  # over-count: more fillers found than hand count
        print(
            f"{r['sample']:<12}{r['audio_s']:>8.1f}{r['word_count']:>7}"
            f"{r['filler_count']:>8}{hand if hand is not None else '-':>6}"
            f"{recall:>8}{r['rtf']:>7.3f}  {'OK' if not r['timestamp_problem'] else 'BAD'}"
        )
    tot_audio = sum(r["audio_s"] for r in results)
    overall_rtf = sum(r["process_s"] for r in results) / tot_audio
    print(f"{'ALL':<12}{tot_audio:>8.1f}{'':>35}{overall_rtf:>7.3f}")
    overall = tot_found / tot_hand if tot_hand else None
    if overall is not None:
        print(
            f"overall filler recall: {overall:.0%} ({tot_found}/{tot_hand}); * = over-count"
        )

    out = HERE / "out"
    out.mkdir(exist_ok=True)
    (out / f"{args.candidate}.json").write_text(
        json.dumps(
            {
                "candidate": args.candidate,
                "load_s": load_s,
                "overall_recall": overall,
                "overall_rtf": overall_rtf,
                "results": results,
            },
            indent=2,
        )
    )
    (out / f"{args.candidate}_transcripts.txt").write_text(
        "\n\n".join(f"--- {r['sample']} ---\n{r['transcript']}" for r in results)
    )
    print(f"wrote {out / (args.candidate + '.json')}")


if __name__ == "__main__":
    sys.exit(main())
