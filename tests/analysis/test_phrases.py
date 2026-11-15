from words import W

from diction_diary.analysis.lexicon import is_nonspeech, load_lexicon, normalize_token
from diction_diary.analysis.phrases import find_fillers_and_hedges, speech_words

LEX = load_lexicon()


def kinds(s):
    return [
        (f.kind, f.term, f.start_idx, f.end_idx, f.confidence)
        for f in find_fillers_and_hedges(W(s), LEX)
    ]


def test_mixed_sentence():
    assert kinds("Um, so I think, like, it's basically fine") == [
        ("filler", "um", 0, 0, "high"),
        ("filler", "so", 1, 1, "candidate"),
        ("hedge", "i think", 2, 3, None),
        ("filler", "like", 4, 4, "candidate"),
        ("filler", "basically", 6, 6, "candidate"),
    ]


def test_curly_apostrophe_exclusion():
    assert kinds("I’d like to go") == []


def test_so_far_so_good():
    assert kinds("so far so good") == []


def test_multiword_candidates():
    assert kinds("you know what I mean") == [
        ("filler", "you know", 0, 1, "candidate"),
        ("filler", "i mean", 3, 4, "candidate"),
    ]


def test_just_in_time_vs_hedge():
    assert kinds("just in time") == []
    assert kinds("it's just hard") == [("hedge", "just", 1, 1, None)]


def test_case_and_punctuation():
    assert kinds("UM. Uh…") == [
        ("filler", "um", 0, 0, "high"),
        ("filler", "uh", 1, 1, "high"),
    ]


def test_empty():
    assert kinds("") == []


def test_bracketed_filler_tokens():
    assert kinds("[UM] so [UH]") == [
        ("filler", "um", 0, 0, "high"),
        ("filler", "so", 1, 1, "candidate"),
        ("filler", "uh", 2, 2, "high"),
    ]


def test_nonspeech_rule():
    assert [
        is_nonspeech(t, LEX) for t in ("[breath]", "[laughter]", "[UM]", "breath")
    ] == [True, True, False, False]


def test_spans_use_word_index():
    # the breath is dropped, but indices still point into the stored transcript
    ws = speech_words(W("I [breath] um think"), LEX)
    assert [w.index for w in ws] == [0, 2, 3]
    assert [
        (f.term, f.start_idx, f.end_idx) for f in find_fillers_and_hedges(ws, LEX)
    ] == [("um", 2, 2)]


def test_normalize_token():
    assert [
        normalize_token(t) for t in ("[UM]", "th-", "I’d", "'quoted'", "LIKE.", "…")
    ] == ["um", "th", "i'd", "quoted", "like", ""]


def test_all_findings_are_python_sourced():
    assert {f.source for f in find_fillers_and_hedges(W("um like maybe"), LEX)} == {
        "python"
    }


def test_shared_exclusion_suppresses_both_terms():
    # "just like" is an exclusion under both `just` and `like`
    assert kinds("just like that") == []


def test_nonspeech_with_attached_punctuation():
    assert [
        is_nonspeech(t, LEX)
        for t in ("[breath],", "[laughter].", " [breath]? ", "[UM].")
    ] == [True, True, True, False]


def test_speech_words_drops_empty_tokens():
    ws = speech_words(W("I — went … [breath], home"), LEX)
    assert [(w.index, w.text) for w in ws] == [(0, "I"), (2, "went"), (5, "home")]
