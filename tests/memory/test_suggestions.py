from datetime import date

from diction_diary.memory.suggestions import stem, update_adoption
from diction_diary.models import Transcript, Word

D = date(2026, 11, 15)


def T(text: str) -> Transcript:
    words = [
        Word(i, tok, i * 0.5, i * 0.5 + 0.4, None) for i, tok in enumerate(text.split())
    ]
    return Transcript(text, words, "en")


def _sessions(repo, n):
    return [repo.create_session(D, "t0001", 1, None, "a.webm") for _ in range(n)]


def _adoption(repo, suggestion_id):
    row = repo.conn.execute(
        "select adopted_count, first_adopted_session_id from suggestions where id=?",
        (suggestion_id,),
    ).fetchone()
    return tuple(row)


def test_adoption_matching(repo):
    _sessions(repo, 2)
    repo.save_suggestions(
        1, [("key", "pivotal"), ("use", "leverage"), ("turn", "pivot")]
    )
    assert update_adoption(repo, 2, T("It was Pivotal, leveraging the data")) == 2
    assert [_adoption(repo, i) for i in (1, 2, 3)] == [(1, 2), (1, 2), (0, None)]


def test_adoption_ignores_same_session(repo):
    _sessions(repo, 2)
    repo.save_suggestions(2, [("key", "pivotal")])
    assert update_adoption(repo, 2, T("It was pivotal")) == 0
    assert _adoption(repo, 1) == (0, None)


def test_adoption_multiword_needs_contiguous_run(repo):
    _sessions(repo, 3)
    repo.save_suggestions(1, [("x", "take stock"), ("y", "in short")])
    assert update_adoption(repo, 2, T("Let me take [breath] stock, in the short")) == 1
    assert _adoption(repo, 1) == (1, 2)  # [breath] is not a word
    assert _adoption(repo, 2) == (0, None)


def test_adoption_counts_once_per_session_and_accumulates(repo):
    _sessions(repo, 3)
    repo.save_suggestions(1, [("big", "huge")])
    assert update_adoption(repo, 2, T("huge huge HUGE")) == 1
    assert update_adoption(repo, 3, T("a huge deal")) == 1
    assert _adoption(repo, 1) == (2, 2)


def test_adoption_skips_empty_suggestion(repo):
    _sessions(repo, 2)
    repo.save_suggestions(1, [("x", " ... "), ("y", "")])
    assert update_adoption(repo, 2, T("anything at all")) == 0


def test_stem():
    assert stem("leverage") == stem("leveraging") == "leverag"
    assert stem("liked") == stem("likes") == stem("like") == "lik"
    assert stem("pivot") != stem("pivotal") and stem("data") == "data"
    assert stem("the") == "the" and stem("pivots") == "pivot"
