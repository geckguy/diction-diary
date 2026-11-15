"""Filler and hedge detection over speech words."""

from diction_diary.analysis.lexicon import (
    Lexicon,
    Phrase,
    is_nonspeech,
    normalize_token,
)
from diction_diary.models import Finding, Word


def speech_words(words: list[Word], lex: Lexicon) -> list[Word]:
    """Drop non-speech tokens and bare punctuation (tokens that normalise to "").

    The remaining Word.index values are unchanged. Idempotent.
    """
    return [
        w for w in words if normalize_token(w.text) and not is_nonspeech(w.text, lex)
    ]


def _occurs_around(tokens: list[str], i: int, n: int, excl: Phrase) -> bool:
    """True if an occurrence of `excl` in `tokens` covers tokens[i:i+n]."""
    for s in range(max(0, i + n - len(excl)), i + 1):
        if tuple(tokens[s : s + len(excl)]) == excl:
            return True
    return False


def find_fillers_and_hedges(words: list[Word], lex: Lexicon) -> list[Finding]:
    """Greedy longest match, left to right, with no overlapping spans.

    An occurrence is skipped when it lies inside one of its term's
    exclusion phrases, in which case a shorter term may still match.
    """
    words = speech_words(words, lex)
    tokens = [normalize_token(w.text) for w in words]
    terms: dict[Phrase, tuple[str, str | None]] = {}
    for group, kind, confidence in (
        (lex.fillers_certain, "filler", "high"),
        (lex.fillers_candidate, "filler", "candidate"),
        (lex.hedges, "hedge", None),
    ):
        for p in group:
            terms.setdefault(p, (kind, confidence))
    lengths = sorted({len(p) for p in terms}, reverse=True)

    findings: list[Finding] = []
    i = 0
    while i < len(tokens):
        matched = 0
        for n in lengths:
            p = tuple(tokens[i : i + n])
            if len(p) < n or p not in terms:
                continue
            term = " ".join(p)
            if any(
                _occurs_around(tokens, i, n, e) for e in lex.exclusions.get(term, [])
            ):
                continue
            kind, confidence = terms[p]
            findings.append(
                Finding(
                    kind=kind,
                    term=term,
                    start_idx=words[i].index,
                    end_idx=words[i + n - 1].index,
                    source="python",
                    confidence=confidence,
                )
            )
            matched = n
            break
        i += matched or 1
    return findings
