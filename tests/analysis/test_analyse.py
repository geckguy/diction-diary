import json
from collections import Counter
from pathlib import Path

import pytest
from words import W, w

from diction_diary.analysis.analyse import analyse
from diction_diary.models import Transcript, Word

PY_METRICS = [
    "duration_s",
    "speaking_time_s",
    "word_count",
    "wpm",
    "pauses_gt_1s",
    "pauses_gt_2s",
    "longest_pause_s",
    "time_to_first_word_s",
    "fillers_certain_per_min",
    "fillers_candidate_per_min",
    "hedges_per_min",
    "repetition_count",
    "unique_words",
    "mtld",
    "uncommon_word_ratio",
    "avg_sentence_words",
]

FIXTURES = Path(__file__).parent.parent / "fixtures" / "transcripts"


def tr(words):
    return Transcript(" ".join(x.text for x in words), words, "en")


def counts(findings):
    return Counter(
        f"{f.kind}_{f.confidence}" if f.kind == "filler" else f.kind for f in findings
    )


def test_nonspeech_is_silence_not_a_word():  # timings taken from the M0 recording
    ws = [
        w(0, "up", 31.9, 32.16),
        w(1, "[breath]", 32.48, 32.58),
        w(2, "we", 33.54, 33.7),
    ]
    m = analyse(Transcript("up [breath] we", ws, "en"), duration_s=40.0).metrics
    assert m["word_count"] == 2 and m["pauses_gt_1s"] == 1
    assert m["longest_pause_s"] == pytest.approx(1.38)


def test_empty_transcript_all_zero():
    r = analyse(Transcript("", [], "en"), duration_s=12.0)
    assert set(r.metrics) == set(PY_METRICS) and r.findings == []
    assert all(v == 0.0 for k, v in r.metrics.items() if k != "duration_s")
    assert r.metrics["duration_s"] == 12.0


def test_only_nonspeech_is_same_as_empty():
    ws = [w(0, "[breath]", 1.0, 1.2), w(1, "[laughter].", 3.0, 3.5), w(2, "—", 4, 4)]
    r = analyse(tr(ws), duration_s=12.0)
    assert r == analyse(Transcript("", [], "en"), duration_s=12.0)


def test_single_word_and_zero_length_word():
    m = analyse(tr([w(0, "Hello.", 1.0, 1.4)]), duration_s=5.0).metrics
    assert m["word_count"] == 1 and m["wpm"] == pytest.approx(150.0)
    z = analyse(tr([Word(0, "um", 1.0, 1.0, None)]), duration_s=5.0)
    assert z.metrics["speaking_time_s"] == 0.0
    assert z.metrics["fillers_certain_per_min"] == 0.0 and z.metrics["wpm"] == 0.0


def test_metrics_exact_names_and_floats():
    m = analyse(tr(W("So I I think um it works. So yes.")), duration_s=5.0).metrics
    assert list(m) == PY_METRICS
    assert all(type(v) is float for v in m.values())


def test_findings_merged_sorted_and_counted():
    r = analyse(tr(W("Um so I I think. Um so yes. Uh, so no.")), duration_s=5.0)
    assert [f.start_idx for f in r.findings] == sorted(f.start_idx for f in r.findings)
    assert {f.source for f in r.findings} == {"python"}
    c = counts(r.findings)
    assert c["filler_high"] == 3 and c["repetition"] == 1 and c["starter"] == 3
    assert c["hedge"] == 1 and c["filler_candidate"] == 3  # "i think"; "so" x3
    assert r.metrics["repetition_count"] == 1.0


def test_sentence_end_on_nonspeech_reaches_analyse():
    m = analyse(tr(W("I went home [laughter]. Then I slept.")), duration_s=5.0).metrics
    assert m["avg_sentence_words"] == 3.0 and m["word_count"] == 6


def test_fixture_vocabulary_ordering():
    m = {n: fixture_metrics(n) for n in ("fluent", "filler_heavy", "rambling")}
    assert m["fluent"]["mtld"] > m["filler_heavy"]["mtld"] > m["rambling"]["mtld"]
    assert m["fluent"]["uncommon_word_ratio"] > m["rambling"]["uncommon_word_ratio"]


def fixture_metrics(name):
    data = json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))
    words = [Word(**x) for x in data["words"]]
    return analyse(tr(words), duration_s=data["duration_s"]).metrics


def test_rates_per_minute():
    # 2 certain fillers over a 30 s speaking span -> 4/min
    ws = [w(0, "um", 0.0, 0.2), w(1, "fine", 10.0, 10.2), w(2, "uh", 29.8, 30.0)]
    m = analyse(tr(ws), duration_s=31.0).metrics
    assert m["fillers_certain_per_min"] == pytest.approx(4.0)


@pytest.mark.parametrize("name", ["fluent", "filler_heavy", "rambling"])
def test_fixture_expectations(name):
    data = json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))
    words = [Word(**x) for x in data["words"]]
    r = analyse(tr(words), duration_s=data["duration_s"])
    for metric, (lo, hi) in data["expected"]["metrics"].items():
        assert lo - 1e-9 <= r.metrics[metric] <= hi + 1e-9, (metric, r.metrics[metric])
    c = counts(r.findings)
    for kind, n in data["expected"]["findings"].items():
        assert c[kind] == n, (kind, c[kind])
