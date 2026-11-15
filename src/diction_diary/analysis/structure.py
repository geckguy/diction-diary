"""Sentence splitting, average sentence length and repeated starters.

Unlike the other analysers, these take the transcript's full word list:
a sentence end can be carried by a token that is not a speech word
(`[laughter].`, a bare `.`). Sentences themselves hold speech words only.
"""

from collections import defaultdict
from itertools import pairwise

from diction_diary.analysis.lexicon import Lexicon, load_lexicon, normalize_token
from diction_diary.analysis.phrases import speech_words
from diction_diary.models import Finding, Word

FALLBACK_GAP_S = 0.7
MIN_STARTER_SENTENCES = 3
_CLOSERS = "\"'”’)]»"


def _ends_sentence(text: str) -> bool:
    return text.rstrip().rstrip(_CLOSERS).endswith((".", "?", "!"))


def _sentences(words: list[Word], lex: Lexicon) -> list[list[Word]]:
    """Speech words grouped into sentences (non-empty lists)."""
    speech = speech_words(words, lex)
    sentences: list[list[Word]] = []
    if any(_ends_sentence(w.text) for w in words):
        speech_ids = {id(w) for w in speech}
        current: list[Word] = []
        for w in words:
            if id(w) in speech_ids:
                current.append(w)
            if _ends_sentence(w.text) and current:
                sentences.append(current)
                current = []
        if current:
            sentences.append(current)
    elif speech:  # only for a transcriber that doesn't punctuate
        sentences.append([speech[0]])
        for a, b in pairwise(speech):
            if b.start - a.end > FALLBACK_GAP_S:
                sentences.append([])
            sentences[-1].append(b)
    return sentences


def split_sentences(
    words: list[Word], lex: Lexicon | None = None
) -> list[tuple[int, int]]:
    """Split after any token ending in .?! (closing quotes allowed), speech
    or not; only when no token at all ends so, split before gaps > 0.7 s
    between speech words. Spans are inclusive Word.index pairs of speech
    words."""
    lex = lex or load_lexicon()
    return [(s[0].index, s[-1].index) for s in _sentences(words, lex)]


def structure_findings(
    words: list[Word], lex: Lexicon
) -> tuple[dict[str, float], list[Finding]]:
    """`avg_sentence_words` and starter findings.

    Sentence length and starters skip certain fillers: a sentence's starter
    is its first word that is not a certain filler, and a sentence of
    nothing but fillers ("[UM].") is not counted.
    """
    certain = {p[0] for p in lex.fillers_certain if len(p) == 1}
    longest_first = sorted(lex.starters, key=len, reverse=True)
    lengths: list[int] = []
    openings: dict[str, list[tuple[Word, Word]]] = defaultdict(list)
    for sentence in _sentences(words, lex):
        body = [w for w in sentence if normalize_token(w.text) not in certain]
        if not body:
            continue
        lengths.append(len(body))
        tokens = tuple(normalize_token(w.text) for w in body)
        for p in longest_first:
            if tokens[: len(p)] == p:
                openings[" ".join(p)].append((body[0], body[len(p) - 1]))
                break

    findings = [
        Finding(
            kind="starter",
            term=term,
            start_idx=first.index,
            end_idx=last.index,
            source="python",
        )
        for term, spans in openings.items()
        if len(spans) >= MIN_STARTER_SENTENCES
        for first, last in spans
    ]
    findings.sort(key=lambda f: f.start_idx)
    avg = sum(lengths) / len(lengths) if lengths else 0.0
    return {"avg_sentence_words": float(avg)}, findings
