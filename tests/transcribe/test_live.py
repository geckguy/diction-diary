import time
from pathlib import Path

import pytest

from diction_diary.config import load_config
from diction_diary.transcribe import make_transcriber

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.mark.live
def test_real_transcriber_keeps_fillers():
    t = make_transcriber(load_config(None))
    t0 = time.perf_counter()
    t.ensure_model()
    load_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    out = t.transcribe(FIXTURES / "audio/fillers_say.wav")
    transcribe_s = time.perf_counter() - t0
    print(
        f"\nensure_model {load_s:.1f}s ({t.timings}), transcribe {transcribe_s:.1f}s"
        f"\n{out.text}"
    )
    words = [w.text for w in out.words]
    # fillers arrive as bracketed tokens, passed through unchanged
    assert "[UM]" in words and "[UH]" in words
    assert all(w == w.strip() for w in words)
    assert [w.index for w in out.words] == list(range(len(words)))
    assert all(
        b.start >= a.start and b.end >= b.start
        for a, b in zip(out.words, out.words[1:])
    )
    assert out.language == "en" and out.text == " ".join(words)
    assert all(w.confidence is None for w in out.words)
    assert t.status().state == "ready"
