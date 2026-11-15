"""Vocabulary metrics: unique words, MTLD and uncommon-word share.

Input is speech words only (see `phrases.speech_words`). Certain fillers
are left out, so saying "um" less does not look like a richer vocabulary.
"""

from wordfreq import zipf_frequency

from diction_diary.analysis.lexicon import Lexicon, normalize_token
from diction_diary.models import Word

UNCOMMON_ZIPF = 3.5


def _mtld_pass(tokens: list[str], threshold: float) -> float:
    factors = 0.0
    types: set[str] = set()
    count = 0
    for t in tokens:
        types.add(t)
        count += 1
        if len(types) / count <= threshold:
            factors += 1
            types, count = set(), 0
    if count:
        factors += (1 - len(types) / count) / (1 - threshold)
    # A text that never falls to the threshold scores its own length
    # (instead of dividing by zero or by a tiny partial factor).
    return len(tokens) / max(factors, 1.0)


def mtld(tokens: list[str], threshold: float = 0.72) -> float:
    """Bidirectional MTLD (McCarthy & Jarvis 2010); 0.0 under 10 tokens.

    Each pass counts a factor whenever the running type-token ratio falls
    to `threshold`, credits the remainder with a partial factor, and
    divides the token count by the factors; the result is the mean of
    the forward and backward passes.

    Departure from standard MTLD: each pass floors its factor count at 1,
    so a pass that totals less than one factor (short or all-unique text)
    scores its own token count instead of dividing by zero or by a tiny
    partial factor. Passes with at least one full factor are unaffected.
    """
    if len(tokens) < 10:
        return 0.0
    return (_mtld_pass(tokens, threshold) + _mtld_pass(tokens[::-1], threshold)) / 2


def vocabulary_metrics(words: list[Word], lex: Lexicon) -> dict[str, float]:
    certain = {p[0] for p in lex.fillers_certain if len(p) == 1}
    tokens = [t for t in (normalize_token(w.text) for w in words) if t not in certain]
    content = [t for t in tokens if t not in lex.stopwords]
    uncommon = sum(zipf_frequency(t, "en") < UNCOMMON_ZIPF for t in content)
    return {
        "unique_words": float(len(set(tokens))),
        "mtld": float(mtld(tokens)),
        "uncommon_word_ratio": uncommon / len(content) if content else 0.0,
    }
