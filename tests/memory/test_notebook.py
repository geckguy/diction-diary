from diction_diary.memory.notebook import save_notebook


def test_notebook_versioned_and_mirrored(repo, tmp_path):
    save_notebook(repo, tmp_path, None, "v1")
    save_notebook(repo, tmp_path, None, "v2")
    assert (tmp_path / "notebook.md").read_text() == "v2"
    assert len(repo.notebook_versions()) == 2


def test_notebook_returns_version_id_and_creates_dir(repo, tmp_path):
    data_dir = tmp_path / "missing" / "data"
    vid = save_notebook(repo, data_dir, None, "# Notes\n– curly ’quote’\n")
    assert [v[0] for v in repo.notebook_versions()] == [vid]
    assert (data_dir / "notebook.md").read_text("utf-8") == "# Notes\n– curly ’quote’\n"
    assert repo.latest_notebook() == "# Notes\n– curly ’quote’\n"
    assert [p.name for p in data_dir.iterdir()] == ["notebook.md"]  # no temp left
