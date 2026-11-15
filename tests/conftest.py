import importlib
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
