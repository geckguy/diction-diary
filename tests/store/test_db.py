from diction_diary.store.db import connect, migrate


def test_migrate_from_empty_creates_all_tables(tmp_path):
    conn = connect(tmp_path / "d.db")
    assert migrate(conn) == 2
    names = {
        r[0] for r in conn.execute("select name from sqlite_master where type='table'")
    }
    assert {
        "topic_log",
        "sessions",
        "transcripts",
        "findings",
        "metrics",
        "reviews",
        "suggestions",
        "notebook_versions",
        "settings",
        "schema_migrations",
    } <= names


def test_migrate_is_idempotent(tmp_path):
    conn = connect(tmp_path / "d.db")
    migrate(conn)
    assert migrate(conn) == 2


def test_connect_pragmas(tmp_path):
    conn = connect(tmp_path / "d.db")
    assert conn.execute("pragma journal_mode").fetchone()[0] == "wal"
    assert conn.execute("pragma foreign_keys").fetchone()[0] == 1
