"""Immediate repeats, restarts and overused words.

Input is speech words only (see `phrases.speech_words`); "immediately"
means adjacent in that list. Certain fillers are never repeats, and no
filler or hedge term is ever an overused word, since the filler and
hedge findings already cover them.
"""

from collections import Counter
from itertools import pairwise

from diction_diary.analysis.lexicon import Lexicon, normalize_token
from diction_diary.models import Finding, Word


def _finding(kind: str, term: str, words: list[Word], i: int, j: int) -> Finding:
    """A finding over words[i..j] inclusive."""
    return Finding(
        kind=kind,
        term=term,
        start_idx=words[i].index,
        end_idx=words[j].index,
        source="python",
    )


def find_repetition(words: list[Word], lex: Lexicon) -> list[Finding]:
    tokens = [normalize_token(w.text) for w in words]
    certain = {p[0] for p in lex.fillers_certain if len(p) == 1}
    findings: list[Finding] = []

    # repetition: one finding per run of an identical token ("I I I")
    i = 0
    while i < len(tokens):
        j = i
        while j + 1 < len(tokens) and tokens[j + 1] == tokens[i]:
            j += 1
        if j > i and tokens[i] not in certain:
            findings.append(_finding("repetition", tokens[i], words, i, j))
        i = j + 1

    # restart: a 2–3 token sequence immediately repeated; the span is the
    # abandoned first copy, and the longer match wins
    i = 0
    while i < len(tokens):
        for n in (3, 2):
            seq = tokens[i : i + n]
            if (
                len(tokens[i + n : i + 2 * n]) == n
                and seq == tokens[i + n : i + 2 * n]
                and len(set(seq)) > 1  # "I I I I" is a repetition run
                and not set(seq) <= certain
            ):
                findings.append(_finding("restart", " ".join(seq), words, i, i + n - 1))
                i += n
                break
        else:
            i += 1

    # overused: every occurrence of a frequent content word or content bigram.
    # Filler and hedge terms are already flagged as such, so they are left
    # out here (as single tokens, as bigrams, and inside bigrams).
    terms = set(lex.fillers_certain + lex.fillers_candidate + lex.hedges)

    def content(t: str) -> bool:
        return t not in lex.stopwords and (t,) not in terms

    unigrams = Counter(t for t in tokens if content(t))
    limit = max(3, 0.02 * len(tokens))
    bigrams = Counter(
        (a, b)
        for a, b in pairwise(tokens)
        if content(a) and content(b) and (a, b) not in terms
    )
    for i, t in enumerate(tokens):
        if content(t) and unigrams[t] >= limit:
            findings.append(_finding("overused", t, words, i, i))
        pair = tuple(tokens[i : i + 2])
        if len(pair) == 2 and bigrams.get(pair, 0) >= 3:
            findings.append(_finding("overused", " ".join(pair), words, i, i + 1))

    return sorted(findings, key=lambda f: (f.start_idx, f.end_idx))
