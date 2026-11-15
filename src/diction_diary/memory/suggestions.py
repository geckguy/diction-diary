"""Suggestion adoption: did the user later say a word the coach suggested?"""

from functools import cache

from diction_diary.analysis.lexicon import load_lexicon, normalize_token, phrase
from diction_diary.analysis.phrases import speech_words
from diction_diary.models import Transcript
from diction_diary.store.repo import Repo

_SUFFIXES = ("ing", "ed", "es", "s")


@cache
def _lexicon():
    return load_lexicon()


def stem(token: str) -> str:
    """Strip one of ing/ed/es/s when len > 4, then a trailing e if 3+ letters remain.

    leverage/leveraging -> leverag, like/liked/likes -> lik, the -> the.
    """
    if len(token) > 4:
        for suffix in _SUFFIXES:
            if token.endswith(suffix):
                token = token[: -len(suffix)]
                break
    if token.endswith("e") and len(token) - 1 >= 3:
        token = token[:-1]
    return token


def _contains_run(tokens: list[str], run: list[str]) -> bool:
    n = len(run)
    return any(tokens[i : i + n] == run for i in range(len(tokens) - n + 1))


def update_adoption(repo: Repo, session_id: int, transcript: Transcript) -> int:
    """Record each earlier suggestion whose stemmed tokens appear as a contiguous run
    in this transcript's speech words (at most once per suggestion per session).

    Returns the number of suggestions matched.
    """
    tokens = [
        stem(normalize_token(w.text))
        for w in speech_words(transcript.words, _lexicon())
    ]
    matched = 0
    for suggestion_id, suggested in repo.open_suggestions(session_id):
        run = [stem(t) for t in phrase(suggested)]
        if run and _contains_run(tokens, run):
            repo.record_adoption(suggestion_id, session_id)
            matched += 1
    return matched
