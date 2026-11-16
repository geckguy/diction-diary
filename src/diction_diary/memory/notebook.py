"""The coach notebook: every version in the database, the latest mirrored to disk."""

import os
import tempfile
from pathlib import Path

from diction_diary.store.repo import Repo

NOTEBOOK_FILE = "notebook.md"


def save_notebook(
    repo: Repo, data_dir: Path, session_id: int | None, content: str
) -> int:
    """Store a new version, then atomically rewrite data_dir/notebook.md. Returns its id."""
    version_id = repo.save_notebook_version(session_id, content)
    write_notebook_file(data_dir, content)
    return version_id


def write_notebook_file(data_dir: Path, content: str) -> None:
    """Atomically rewrite data_dir/notebook.md, the mirror of the latest version."""
    data_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=data_dir, prefix=".notebook-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, data_dir / NOTEBOOK_FILE)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
