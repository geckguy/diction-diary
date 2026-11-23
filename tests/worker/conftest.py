import shutil
import subprocess
from datetime import date

import pytest

from diction_diary.coach.fake import FakeCoachProvider
from diction_diary.config import Config
from diction_diary.topics.bank import Topic
from diction_diary.transcribe import FakeTranscriber
from diction_diary.worker.pipeline import Pipeline

D = date(2026, 11, 9)
TOPIC = Topic("t0001", "Describe a trip.", "travel", "describe", "known", None)


@pytest.fixture(scope="session")
def tone(tmp_path_factory):
    """A 1 s synthetic tone; the fake transcriber ignores what it hears."""
    path = tmp_path_factory.mktemp("audio") / "tone.webm"
    subprocess.run(
        ["ffmpeg", "-f", "lavfi", "-i", "sine=f=440:d=1", "-c:a", "libopus",
         str(path), "-y"],
        check=True,
        capture_output=True,
    )  # fmt: skip
    return path


@pytest.fixture
def make_session(repo, tone, tmp_path):
    # Each test gets its own copy: the pipeline remuxes a webm in place.
    audio = tmp_path / "tone.webm"
    shutil.copyfile(tone, audio)

    def make(attempt=1, parent=None, d=D):
        return repo.create_session(d, TOPIC.id, attempt, parent, str(audio))

    return make


@pytest.fixture
def sid(make_session):
    return make_session()


@pytest.fixture
def coach():
    return FakeCoachProvider()


@pytest.fixture
def make_pipe(repo, tmp_path):
    def make(transcriber=None, coach=None):
        return Pipeline(
            repo,
            transcriber or FakeTranscriber(),
            coach or FakeCoachProvider(),
            {TOPIC.id: TOPIC},
            Config(data_dir=tmp_path / "data"),
            lambda: D,
        )

    return make


@pytest.fixture
def pipe(make_pipe, coach):
    return make_pipe(coach=coach)
