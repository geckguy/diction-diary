import importlib
import subprocess
import sys

import pytest

from diction_diary.store.db import connect, migrate
from diction_diary.store.repo import Repo

# Robyn parses sys.argv when first imported, and misreads pytest's own flags
# (`--co` looks like its `--compile-rust-path`). Import it with a clean argv.
_argv, sys.argv = sys.argv, sys.argv[:1]
importlib.import_module("robyn")
sys.argv = _argv


@pytest.fixture
def repo(tmp_path):
    conn = connect(tmp_path / "test.db")
    migrate(conn)
    yield Repo(conn)
    conn.close()


@pytest.fixture(scope="session")
def live_webm(tmp_path_factory):
    """A 2 s WebM written the way Chrome's MediaRecorder writes one: as a live
    stream with no Duration element, so ffprobe reports `N/A` for its duration."""
    path = tmp_path_factory.mktemp("live") / "live.webm"
    subprocess.run(
        ["ffmpeg", "-f", "lavfi", "-i", "sine=f=440:d=2", "-c:a", "libopus",
         "-f", "webm", "-live", "1", str(path), "-y"],
        check=True,
        capture_output=True,
    )  # fmt: skip
    return path
