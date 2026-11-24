import pytest
from words import W

from diction_diary.analysis.lexicon import load_lexicon
from diction_diary.analysis.vocabulary import mtld, vocabulary_metrics

LEX = load_lexicon()


def test_mtld_short_is_zero():
    assert mtld(["a", "b", "c"]) == 0.0


def test_mtld_known_value():
    # "a b c" x4, forward: TTR falls to 3/5 at "a b c a b" (factor 1), again at
    # "c a b c a" (factor 2); the remainder "b c" has TTR 1, so partial 0.
    # 12 tokens / 2 factors = 6, and the backward pass is symmetric.
    toks = "a b c " * 4
    assert mtld(toks.split()) == pytest.approx(6.0)


def test_mtld_all_unique_does_not_divide_by_zero():
    assert mtld([f"w{i}" for i in range(20)]) == pytest.approx(20.0)


def test_vocabulary_excludes_certain_fillers():
    plain = vocabulary_metrics(W("the elephant walked home"), LEX)
    filled = vocabulary_metrics(W("[UM] the um elephant [UH] walked uh home"), LEX)
    assert plain == filled
    assert plain["unique_words"] == 4.0


def test_uncommon_ratio():
    # non-stopwords: elephant (common), walked, home, sesquipedalian (rare)
    m = vocabulary_metrics(W("the elephant walked home sesquipedalian"), LEX)
    assert m["uncommon_word_ratio"] == pytest.approx(0.25)


def test_uncommon_ratio_no_content_words():
    assert vocabulary_metrics(W("the and of"), LEX)["uncommon_word_ratio"] == 0.0
    assert vocabulary_metrics([], LEX) == {
        "unique_words": 0.0,
        "mtld": 0.0,
        "uncommon_word_ratio": 0.0,
    }
