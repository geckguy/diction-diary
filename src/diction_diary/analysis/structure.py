"""Sentence splitting, average sentence length and repeated starters.

Input is speech words only (see `phrases.speech_words`).
"""

from collections import defaultdict
from itertools import pairwise

from diction_diary.analysis.lexicon import Lexicon, normalize_token
from diction_diary.models import Finding, Word

FALLBACK_GAP_S = 0.7
MIN_STARTER_SENTENCES = 3
_CLOSERS = "\"'”’)]»"


def _ends_sentence(text: str) -> bool:
    return text.rstrip().rstrip(_CLOSERS).endswith((".", "?", "!"))


def _sentence_ranges(words: list[Word]) -> list[tuple[int, int]]:
    """Inclusive (first, last) positions into `words`."""
    if any(_ends_sentence(w.text) for w in words):
        breaks = [i for i, w in enumerate(words[:-1]) if _ends_sentence(w.text)]
    else:  # only for a transcriber that doesn't punctuate
        breaks = [
            i
            for i, (a, b) in enumerate(pairwise(words))
            if b.start - a.end > FALLBACK_GAP_S
        ]
    starts = [0] + [i + 1 for i in breaks]
    ends = breaks + [len(words) - 1]
    return list(zip(starts, ends)) if words else []


def split_sentences(words: list[Word]) -> list[tuple[int, int]]:
    """Split after tokens ending in .?! (closing quotes allowed); only when
    there is no such token, split before gaps > 0.7 s. Spans are inclusive
    Word.index pairs."""
    return [(words[s].index, words[e].index) for s, e in _sentence_ranges(words)]


def structure_findings(
    words: list[Word], lex: Lexicon
) -> tuple[dict[str, float], list[Finding]]:
    ranges = _sentence_ranges(words)
    tokens = [normalize_token(w.text) for w in words]

    # Sentence length leaves out certain fillers (as the vocabulary metrics
    # do), and a sentence of nothing but fillers ("[UM].") is not counted.
    certain = {p[0] for p in lex.fillers_certain if len(p) == 1}
    lengths = [sum(t not in certain for t in tokens[s : e + 1]) for s, e in ranges]
    lengths = [n for n in lengths if n]
    avg = sum(lengths) / len(lengths) if lengths else 0.0
    longest_first = sorted(lex.starters, key=len, reverse=True)
    openings: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for s, e in ranges:
        for p in longest_first:
            if len(p) <= e - s + 1 and tuple(tokens[s : s + len(p)]) == p:
                openings[" ".join(p)].append((s, s + len(p) - 1))
                break

    findings = [
        Finding(
            kind="starter",
            term=term,
            start_idx=words[i].index,
            end_idx=words[j].index,
            source="python",
        )
        for term, spans in openings.items()
        if len(spans) >= MIN_STARTER_SENTENCES
        for i, j in spans
    ]
    findings.sort(key=lambda f: f.start_idx)
    return {"avg_sentence_words": float(avg)}, findings
