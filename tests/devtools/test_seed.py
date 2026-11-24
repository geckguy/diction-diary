import json
from datetime import date
from statistics import fmean

import pytest

from diction_diary.__main__ import main
from diction_diary.coach.schema import ReviewResponse
from diction_diary.devtools.seed import SeedRefused, seed_history
from diction_diary.models import SessionStatus
from diction_diary.stats.build import build_stats
from diction_diary.store.db import connect, migrate
from diction_diary.store.repo import Repo
from diction_diary.topics.bank import load_bank
from diction_diary.topics.today import compute_streak

END = date(2026, 11, 23)


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    conn = connect(tmp_path_factory.mktemp("seed") / "test.db")
    migrate(conn)
    repo = Repo(conn)
    bank = load_bank()
    n = seed_history(repo, bank, END)
    yield repo, bank, n
    conn.close()


def test_seed_history_round_trip(seeded):
    repo, bank, n = seeded
    stats = build_stats(repo, {t.id: t for t in bank}, END, "all")
    assert json.loads(json.dumps(stats, allow_nan=False)) == stats
    assert stats["overview"]["total_sessions"] == n >= 40
    assert stats["overview"]["current_streak"] >= 3
    assert stats["fillers"]["retired"]
    assert stats["focus"]["items"] and stats["focus"]["rate"] is not None
    assert stats["vocabulary"]["suggestions"]
    assert any(s["adopted_count"] > 0 for s in stats["vocabulary"]["suggestions"])
    assert stats["vocabulary"]["first_time_words"]
    assert stats["vocabulary"]["overused"]
    assert stats["retry_uplift"]["pairs"] >= 3
    assert stats["by_format"] and stats["by_domain"]
    # the trends the stats page is meant to show
    change = stats["trends"]["change"]
    assert (
        change["fillers_candidate_per_min"]["last"]
        < change["fillers_candidate_per_min"]["first"]
    )
    assert change["mtld"]["last"] > change["mtld"]["first"]
    assert set(change) == set(stats["trends"]["series"])


def test_seed_sessions_are_complete(seeded):
    repo, _, n = seeded
    sessions = repo.sessions_with_status([SessionStatus.DONE])
    assert len(sessions) == n
    assert len(repo.sessions_with_status(list(SessionStatus))) == n
    streak = compute_streak(repo.completed_dates(), END)
    assert streak.current >= 3
    per_day: dict[date, int] = {}
    for s in sessions:
        per_day[s.date] = per_day.get(s.date, 0) + 1
    assert set(per_day.values()) <= {1, 2}
    assert len(per_day) < 42  # there are gaps
    retries = [s for s in sessions if s.attempt == 2]
    assert len(retries) >= 3
    by_id = {s.id: s for s in sessions}
    for r in retries:
        parent = by_id[r.parent_session_id]
        assert parent.date == r.date and parent.topic_id == r.topic_id

    for s in sessions:
        t = repo.get_transcript(s.id)
        assert "[UM]" in t.text or "[breath]" in t.text
        ReviewResponse.model_validate_json(repo.get_review_json(s.id))
        findings = repo.get_findings(s.id)
        python = [f for f in findings if f.source == "python"]
        llm = [f for f in findings if f.source == "llm"]
        assert any(f.verdict is None for f in python)
        assert any(f.verdict == "rejected" for f in python)
        assert any(f.verdict == "added" for f in llm)
        metrics = repo.metrics_by_source(s.id)
        assert "mtld" in metrics["python"] and "rubric_clarity" in metrics["llm"]
        assert s.duration_s and s.duration_s > 0
    all_text = " ".join(repo.get_transcript(s.id).text for s in sessions)
    assert "[UM]" in all_text and "[breath]" in all_text
    noted = {sid for _, sid, _ in repo.notebook_versions()}
    assert noted == set(by_id)
    assert repo.latest_notebook()


def test_seed_metrics_trend(seeded):
    repo, _, _ = seeded
    rows = repo.list_sessions(status=SessionStatus.DONE)
    rows.sort(key=lambda r: (r[0].date, r[0].id))
    py = [m["python"] for _, m in rows]
    early, late = py[:10], py[-10:]
    assert fmean(m["fillers_candidate_per_min"] for m in late) < fmean(
        m["fillers_candidate_per_min"] for m in early
    )
    assert fmean(m["mtld"] for m in late) > fmean(m["mtld"] for m in early)


def test_seed_is_deterministic(tmp_path):
    def texts(path):
        conn = connect(path)
        migrate(conn)
        repo = Repo(conn)
        seed_history(repo, load_bank(), END, days=10)
        out = [
            repo.get_transcript(s.id).text
            for s in repo.sessions_with_status([SessionStatus.DONE])
        ]
        conn.close()
        return out

    assert texts(tmp_path / "a.db") == texts(tmp_path / "b.db")


def test_seed_history_refuses_non_empty(repo):
    repo.create_session(END, "t0001", 1, None, "")
    with pytest.raises(SeedRefused):
        seed_history(repo, load_bank(), END)


def _config(tmp_path):
    data = tmp_path / "data"
    cfg = tmp_path / "config.toml"
    cfg.write_text(f'data_dir = "{data}"\n')
    return cfg, data


def test_seed_command_writes_and_prints_data_dir(tmp_path, capsys):
    cfg, data = _config(tmp_path)
    main(["seed", "--days", "7", "--config", str(cfg)])
    out = capsys.readouterr().out
    assert str(data) in out
    conn = connect(data / "diction.db")
    assert Repo(conn).has_sessions()
    conn.close()
    assert (data / "notebook.md").is_file()


def test_seed_refuses_non_empty(tmp_path, capsys):
    cfg, data = _config(tmp_path)
    main(["seed", "--days", "3", "--config", str(cfg)])
    capsys.readouterr()
    conn = connect(data / "diction.db")
    before = len(Repo(conn).sessions_with_status(list(SessionStatus)))
    conn.close()
    with pytest.raises(SystemExit) as e:
        main(["seed", "--config", str(cfg)])
    assert e.value.code == 1
    err = capsys.readouterr().err
    assert "already has sessions" in err and str(data) in err
    conn = connect(data / "diction.db")
    assert len(Repo(conn).sessions_with_status(list(SessionStatus))) == before
    conn.close()


@pytest.mark.parametrize("days", ["0", "-2", "x"])
def test_seed_command_rejects_bad_days(tmp_path, days, capsys):
    cfg, data = _config(tmp_path)
    with pytest.raises(SystemExit):
        main(["seed", "--days", days, "--config", str(cfg)])
    assert not (data / "diction.db").exists()


def test_days_only_for_seed(tmp_path, capsys):
    cfg, data = _config(tmp_path)
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFF")  # real, so the audio check passes and --days is reached
    with pytest.raises(SystemExit) as e:
        main(["process", str(audio), "--days", "3", "--config", str(cfg)])
    assert e.value.code == 1
    assert "--days is only for `seed`" in capsys.readouterr().err
    assert not (data / "diction.db").exists()


def test_seed_without_config_fails_and_creates_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.toml").write_text('data_dir = "data"\n')
    with pytest.raises(SystemExit) as e:
        main(["seed"])
    assert e.value.code == 1
    assert "--config" in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["config.toml"]


@pytest.mark.parametrize("data_dir", ["data", "./data", "{cwd}/data"])
def test_seed_refuses_default_data_dir(tmp_path, monkeypatch, capsys, data_dir):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    cfg = tmp_path / "scratch.toml"
    cfg.write_text(f'data_dir = "{data_dir.format(cwd=work)}"\n')
    with pytest.raises(SystemExit) as e:
        main(["seed", "--config", str(cfg)])
    assert e.value.code == 1
    assert "default data_dir" in capsys.readouterr().err
    assert list(work.iterdir()) == []
