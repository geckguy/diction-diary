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
REPO_D = "nyralabs/CrisperWhisper2.0_turbo"
REPO_D2 = "nyralabs/CrisperWhisper2.0_medium"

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


def wer_words(text):
    """Words only: lowercase, no bracketed tokens, punctuation or certain fillers."""
    text = re.sub(r"\[[^\]]*\]", " ", text.lower())
    text = text.replace("\u2019", "'").replace("\u2018", "'")  # curly quotes
    text = re.sub(r"[\u2014\u2013]|-(?=\w)", " ", text)  # dashes/hyphens split words
    # a trailing "th-" truncation keeps its stem "th" (the hyphen is stripped below)
    words = (re.sub(r"[^a-z0-9']", "", w) for w in text.split())
    return [w for w in words if w and not FILLER_RE.match(w)]


def wer(ref, hyp):
    """Plain word-level Levenshtein distance / len(ref)."""
    r, h = wer_words(ref), wer_words(hyp)
    prev = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        cur = [i]
        for j, hw in enumerate(h, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rw != hw)))
        prev = cur
    return prev[-1] / len(r) if r else None, prev[-1], len(r)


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


def load_crisper(repo):
    """Official `crisperwhisper` PyPI package (model card recipe), transformers backend on MPS."""
    import torch
    from crisperwhisper import CrisperWhisperModel

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model = CrisperWhisperModel(
        repo, backend="transformers", device=device, compute_type="float16"
    )

    def run(path):
        res = model.transcribe(str(path), language="en", word_timestamps=True)
        if device == "mps":
            gc.collect()
            torch.mps.empty_cache()
        return [word(w.word, w.start, w.end, w.probability) for w in res.words]

    return run


CANDIDATES = {
    "A": load_a,
    "B": load_b,
    "C": load_c,
    "D": lambda: load_crisper(REPO_D),
    "D2": lambda: load_crisper(REPO_D2),
}


def run_candidate(cand, wavs):
    t0 = time.perf_counter()
    run = CANDIDATES[cand]()
    load_s = time.perf_counter() - t0
    print(f"[{cand}] model load: {load_s:.1f}s (excluded from RTF)")

    # untimed warm-up on the first ~2 s of the first sample (steady-state RTF)
    with tempfile.TemporaryDirectory() as tmp:
        warm = Path(tmp) / "warmup.wav"
        with wave.open(str(wavs[0])) as src, wave.open(str(warm), "wb") as dst:
            dst.setparams(src.getparams())
            dst.writeframes(src.readframes(2 * src.getframerate()))
        t0 = time.perf_counter()
        run(warm)
        print(f"[{cand}] warm-up: {time.perf_counter() - t0:.1f}s (untimed)")

    results = []
    for path in wavs:
        dur = audio_seconds(path)
        t0 = time.perf_counter()
        words = run(path)
        proc_s = time.perf_counter() - t0
        transcript = " ".join(w["text"] for w in words)
        problem = timestamp_problem(words)
        results.append(
            {
                "sample": path.stem,
                "audio_s": dur,
                "process_s": proc_s,
                "rtf": proc_s / dur,
                "word_count": len(words),
                "filler_count": count_fillers(words),
                "timestamp_problem": problem,
                "transcript": transcript,
                "words": words,
            }
        )
        print(f"\n--- {path.name} ({dur:.1f}s) ---\n{transcript}")
        print(
            f"fillers={results[-1]['filler_count']} words={len(words)} "
            f"RTF={results[-1]['rtf']:.3f} "
            f"timestamps={'OK' if problem is None else 'BAD: ' + problem}"
        )
    return load_s, results


def summarize(cand, load_s, results):
    samples = HERE / "samples"
    counts_path = samples / "counts.toml"
    counts = tomllib.loads(counts_path.read_text()) if counts_path.exists() else {}

    print(f"\n=== Candidate {cand} summary (load {load_s:.1f}s) ===")
    print(
        f"{'sample':<12}{'audio_s':>8}{'words':>7}{'fillers':>8}{'hand':>6}"
        f"{'recall':>8}{'WER':>7}{'RTF':>7}  ts"
    )
    tot_found = tot_hand = tot_err = tot_ref = 0
    for r in results:
        hand = r["hand_count"] = counts.get(r["sample"])
        recall = ""
        if hand is not None:
            # cap at hand count so over-counts don't inflate recall
            found = min(r["filler_count"], hand)
            tot_found += found
            tot_hand += hand
            recall = f"{found / hand:.0%}" if hand else "n/a"
            if r["filler_count"] > hand:
                recall += "*"  # over-count: more fillers found than hand count
        ref = samples / f"{r['sample']}.ref.txt"
        r["wer"] = None
        if ref.exists():
            r["wer"], errs, nref = wer(ref.read_text(), r["transcript"])
            if nref:  # an empty normalised reference is skipped, not counted
                tot_err += errs
                tot_ref += nref
        wer_s = f"{r['wer']:.1%}" if r["wer"] is not None else "-"
        print(
            f"{r['sample']:<12}{r['audio_s']:>8.1f}{r['word_count']:>7}"
            f"{r['filler_count']:>8}{hand if hand is not None else '-':>6}"
            f"{recall:>8}{wer_s:>7}{r['rtf']:>7.3f}  "
            f"{'OK' if not r['timestamp_problem'] else 'BAD'}"
        )
    tot_audio = sum(r["audio_s"] for r in results)
    overall_rtf = sum(r["process_s"] for r in results) / tot_audio
    overall_wer = tot_err / tot_ref if tot_ref else None
    wer_s = f"{overall_wer:.1%}" if overall_wer is not None else "-"
    print(f"{'ALL':<12}{tot_audio:>8.1f}{'':>29}{wer_s:>7}{overall_rtf:>7.3f}")
    overall = tot_found / tot_hand if tot_hand else None
    if overall is not None:
        print(
            f"overall filler recall: {overall:.0%} ({tot_found}/{tot_hand}); * = over-count"
        )

    out = HERE / "out"
    out.mkdir(exist_ok=True)
    (out / f"{cand}.json").write_text(
        json.dumps(
            {
                "candidate": cand,
                "load_s": load_s,
                "overall_recall": overall,
                "overall_wer": overall_wer,
                "overall_rtf": overall_rtf,
                "results": results,
            },
            indent=2,
        )
    )
    (out / f"{cand}_transcripts.txt").write_text(
        "\n\n".join(f"--- {r['sample']} ---\n{r['transcript']}" for r in results)
    )
    print(f"wrote {out / (cand + '.json')}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True, choices=sorted(CANDIDATES))
    ap.add_argument(
        "--score-only",
        action="store_true",
        help="re-score existing out/<candidate>.json (no model run)",
    )
    ap.add_argument("wavs", nargs="*", type=Path)
    args = ap.parse_args()

    if args.score_only:
        prev = json.loads((HERE / "out" / f"{args.candidate}.json").read_text())
        summarize(args.candidate, prev["load_s"], prev["results"])
    else:
        if not args.wavs:
            ap.error("wav files required unless --score-only")
        summarize(args.candidate, *run_candidate(args.candidate, args.wavs))


if __name__ == "__main__":
    sys.exit(main())
