"""The analyser's term lists (from lexicon.toml) and token normalisation."""

import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

type Phrase = tuple[str, ...]


@dataclass(frozen=True)
class Lexicon:
    """Term lists; every phrase is a tuple of normalised tokens."""

    fillers_certain: list[Phrase]
    fillers_candidate: list[Phrase]
    hedges: list[Phrase]
    starters: list[Phrase]
    stopwords: frozenset[str]
    exclusions: dict[str, list[Phrase]]


def normalize_token(text: str) -> str:
    """Lowercase, straighten curly apostrophes, strip edge punctuation.

    Anything that is not a letter or digit counts as punctuation at the
    edges (brackets, hyphens, ellipses, quotes); internal apostrophes stay.
    """
    text = text.lower().replace("’", "'").replace("‘", "'")
    start, end = 0, len(text)
    while start < end and not text[start].isalnum():
        start += 1
    while end > start and not text[end - 1].isalnum():
        end -= 1
    return text[start:end]


def phrase(text: str) -> Phrase:
    """Split a phrase into normalised tokens, dropping empty ones."""
    return tuple(t for t in (normalize_token(p) for p in text.split()) if t)


def is_nonspeech(text: str, lex: Lexicon) -> bool:
    """A fully bracketed token whose inner text is not a certain filler.

    Punctuation attached outside the brackets is ignored, so `[breath],`
    is non-speech while `[UM].` is still the filler "um".
    """
    text = text.strip()
    start, end = 0, len(text)
    while start < end and not (text[start].isalnum() or text[start] in "[]"):
        start += 1
    while end > start and not (text[end - 1].isalnum() or text[end - 1] in "[]"):
        end -= 1
    text = text[start:end]
    if len(text) < 2 or text[0] != "[" or text[-1] != "]":
        return False
    return phrase(text[1:-1]) not in lex.fillers_certain


def load_lexicon(path: Path | None = None) -> Lexicon:
    """Load the lexicon from `path`, or the packaged lexicon.toml."""
    if path is None:
        raw = resources.files(__package__).joinpath("lexicon.toml").read_text("utf-8")
    else:
        raw = path.read_text("utf-8")
    data = tomllib.loads(raw)

    def phrases(terms: list[str]) -> list[Phrase]:
        return [phrase(t) for t in terms]

    return Lexicon(
        fillers_certain=phrases(data["fillers"]["certain"]),
        fillers_candidate=phrases(data["fillers"]["candidate"]),
        hedges=phrases(data["hedges"]["terms"]),
        starters=phrases(data["starters"]["terms"]),
        stopwords=frozenset(normalize_token(t) for t in data["stopwords"]["terms"]),
        exclusions={
            " ".join(phrase(term)): phrases(excl)
            for term, excl in data["exclusions"].items()
        },
    )
