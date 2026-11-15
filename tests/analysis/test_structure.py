from words import W, w

from diction_diary.analysis.lexicon import load_lexicon
from diction_diary.analysis.structure import split_sentences, structure_findings

LEX = load_lexicon()


def starters(s):
    return [
        (f.kind, f.term, f.start_idx, f.end_idx)
        for f in structure_findings(W(s), LEX)[1]
    ]


def test_starters_need_three():
    assert starters("So a. So b. So c.") == [
        ("starter", "so", 0, 0),
        ("starter", "so", 2, 2),
        ("starter", "so", 4, 4),
    ]
    assert starters("So a. So b.") == []


def test_starter_is_first_token_after_certain_fillers():
    assert starters("So a. [UM] so b. [UH], so c.") == [
        ("starter", "so", 0, 0),
        ("starter", "so", 3, 3),
        ("starter", "so", 6, 6),
    ]
    # a filler opening is not itself a starter; only-filler sentences have none
    assert starters("[UM], a. Um b. UM. c.") == []


def test_starters_case_and_punctuation():
    assert [t for _, t, _, _ in starters("AND a. And, b. and c.")] == ["and"] * 3


def test_sentence_end_on_a_nonspeech_token():
    ws = W("I went home [laughter]. Then I slept.")
    assert split_sentences(ws, LEX) == [(0, 2), (4, 6)]


def test_sentence_end_on_a_bare_punctuation_token():
    ws = W("I went home . Then I slept .")
    assert split_sentences(ws, LEX) == [(0, 2), (4, 6)]
    m, _ = structure_findings(ws, LEX)
    assert m == {"avg_sentence_words": 3.0}


def test_pause_fallback_ignores_nonspeech_tokens():
    # no terminal token anywhere; the [breath] sits in the 0.9 s gap
    ws = [
        w(0, "I", 0.0, 0.2),
        w(1, "went", 0.2, 0.5),
        w(2, "[breath]", 0.8, 0.9),
        w(3, "home", 1.4, 1.8),
    ]
    assert split_sentences(ws, LEX) == [(0, 1), (3, 3)]


def test_starter_mid_sentence_does_not_count():
    assert starters("a so. b so. c so.") == []


def test_sentences_split_on_punctuation_not_pauses():
    # a 0.9 s pause before "home." is not a sentence break
    ws = [
        w(0, "I", 0.0, 0.2),
        w(1, "went", 0.2, 0.5),
        w(2, "home.", 1.4, 1.8),
        w(3, "Then", 1.9, 2.1),
        w(4, "slept.", 2.1, 2.5),
    ]
    assert split_sentences(ws) == [(0, 2), (3, 4)]


def test_sentences_fall_back_to_pauses_without_punctuation():
    assert split_sentences(
        [w(0, "I", 0.0, 0.2), w(1, "went", 0.2, 0.5), w(2, "home", 1.4, 1.8)]
    ) == [(0, 1), (2, 2)]


def test_sentence_end_survives_closing_quote_and_trailing_words():
    assert split_sentences(W('He said "stop." Then? left')) == [(0, 2), (3, 3), (4, 4)]


def test_avg_sentence_words():
    m, _ = structure_findings(W("I went home. Then I slept well."), LEX)
    assert m == {"avg_sentence_words": 3.5}


def test_avg_sentence_words_leaves_out_certain_fillers():
    # sentences: "[UM] I went home." | "Then [UH], um I slept well." | "[UM]."
    # 3 + 4 non-filler words; a filler-only sentence is not a sentence
    m, _ = structure_findings(
        W("[UM] I went home. Then [UH], um I slept well. [UM]."), LEX
    )
    assert m == {"avg_sentence_words": 3.5}
    assert structure_findings([], LEX) == ({"avg_sentence_words": 0.0}, [])
