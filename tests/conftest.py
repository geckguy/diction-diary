import pytest

from diction_diary.store.db import connect, migrate
from diction_diary.store.repo import Repo


@pytest.fixture
def repo(tmp_path):
    conn = connect(tmp_path / "test.db")
    migrate(conn)
    yield Repo(conn)
    conn.close()
