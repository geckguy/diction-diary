import itertools
import subprocess
import sys

import pytest

from diction_diary.config import Config, ConfigError
from diction_diary.models import Transcript, Word
from diction_diary.transcribe import FakeTranscriber, fake_transcript, make_transcriber


def test_fake_transcript_follows_the_real_conventions():
    t = fake_transcript()
    texts = [w.text for w in t.words]
    assert 50 <= len(texts) <= 70
    assert "[UM]" in texts
    assert any(w.strip(".,").lower() == "like" for w in texts)
    lowered = [w.strip(".,").lower() for w in texts]
    assert any(a == "i" and b == "think" for a, b in itertools.pairwise(lowered))
    assert [w.index for w in t.words] == list(range(len(texts)))
    starts = [w.start for w in t.words]
    assert all(b - a == pytest.approx(0.3) for a, b in itertools.pairwise(starts))
    assert all(w.end > w.start and w.confidence is None for w in t.words)
    assert t.text == " ".join(texts)
    assert t.language == "en"


def test_fake_transcriber_is_ready_and_returns_a_copy(tmp_path):
    fake = FakeTranscriber()
    assert fake.name == "fake"
    assert fake.is_ready() and fake.status().state == "ready"
    calls = []
    fake.ensure_model(calls.append)
    a = fake.transcribe(tmp_path / "any.wav")
    a.words[0].text = "changed"
    b = fake.transcribe(tmp_path / "any.wav")
    assert b.words[0].text != "changed"


def test_fake_transcriber_uses_a_given_transcript(tmp_path):
    given = Transcript("hi", [Word(0, "hi", 0.0, 0.2, None)], "en")
    out = FakeTranscriber(given).transcribe(tmp_path / "x.wav")
    assert out == given and out is not given


def test_make_transcriber_picks_crisper_turbo_without_loading():
    t = make_transcriber(Config())
    assert t.name == "crisper_turbo"
    assert not t.is_ready()
    assert t.status().state == "checking"  # nothing is touched until ensure_model
    assert "torch" not in sys.modules


def test_make_transcriber_unknown_key():
    with pytest.raises(ConfigError, match="transcriber"):
        make_transcriber(Config(transcriber="nope"))


def test_default_paths_never_import_torch(tmp_path):
    """--dev-fakes and the default suite must not pay torch's import cost."""
    code = """
import sys
db, sys.argv = sys.argv[1], sys.argv[:1]  # Robyn parses argv on import
from datetime import date
from pathlib import Path
from diction_diary.app import AppDeps, build_app
from diction_diary.config import Config
from diction_diary.store.db import connect, migrate
from diction_diary.store.repo import Repo
from diction_diary.transcribe import FakeTranscriber, make_transcriber
conn = connect(Path(db))
migrate(conn)
fake = FakeTranscriber()
build_app(AppDeps(Config(), Repo(conn), date.today, fake.status, dev_fakes=True))
real = make_transcriber(Config())
real.status(); real.is_ready()
heavy = [m for m in ("torch", "transformers", "crisperwhisper") if m in sys.modules]
assert not heavy, heavy
"""
    proc = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / "t.db")],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
