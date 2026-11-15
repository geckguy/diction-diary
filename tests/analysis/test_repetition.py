from words import W

from diction_diary.analysis.lexicon import load_lexicon
from diction_diary.analysis.phrases import speech_words
from diction_diary.analysis.repetition import find_repetition

LEX = load_lexicon()


def found(s):
    return [
        (f.kind, f.term, f.start_idx, f.end_idx)
        for f in find_repetition(speech_words(W(s), LEX), LEX)
    ]


def test_immediate_repeat_and_restart():
    # tokens: 0 I, 1 I, 2 went, 3 to, 4 I, 5 went, 6 to, 7 the, 8 shop — restart span = the abandoned first run
    k = [(kind, s, e) for kind, _, s, e in found("I I went to I went to the shop")]
    assert ("repetition", 0, 1) in k and ("restart", 1, 3) in k
    # longest (3-token) match wins over "went to"
    assert not any(kind == "restart" and s == 2 for kind, s, _ in k)


def test_repeat_ignores_case_and_punctuation():
    assert found("The, the cat") == [("repetition", "the", 0, 1)]


def test_run_of_repeats_is_one_finding():
    # and is not also a 2-token restart ("I I" "I I")
    assert found("I I I I went") == [("repetition", "i", 0, 3)]


def test_certain_fillers_are_not_repetition():
    assert found("[UM] um [UH] uh") == []


def test_certain_fillers_and_nonspeech_do_not_break_adjacency():
    assert found("the um the") == [("repetition", "the", 0, 2)]
    assert found("the, [UH], the cat") == [("repetition", "the", 0, 2)]
    assert found("the [breath] the") == [("repetition", "the", 0, 2)]


def test_filler_between_repeats_is_repetition_not_restart():
    assert found("I um I um went") == [("repetition", "i", 0, 2)]


def test_restart_across_a_filler():
    assert found("we should [UH] we should go") == [("restart", "we should", 0, 1)]


def test_two_token_restart():
    assert found("we should we should go") == [("restart", "we should", 0, 1)]


def test_overused_word_every_occurrence():
    s = "my garden is green and the garden is big and a garden needs care"
    assert [f for f in found(s) if f[0] == "overused"] == [
        ("overused", "garden", 1, 1),
        ("overused", "garden", 6, 6),
        ("overused", "garden", 11, 11),
    ]


def test_overused_threshold_scales_with_length():
    # 3 occurrences in 200 words is below 2% (4), so not overused
    s = " ".join(["garden"] * 3 + [f"w{i}" for i in range(197)])
    assert not [f for f in found(s) if f[0] == "overused"]


def test_overused_skips_stopwords_and_certain_fillers():
    assert not [f for f in found("the um the um the um a b c") if f[0] == "overused"]


def test_overused_bigram_needs_two_content_words():
    s = "machine learning helps; machine learning scales; machine learning wins"
    over = [f for f in found(s) if f[0] == "overused"]
    assert ("overused", "machine learning", 0, 1) in over
    assert ("overused", "machine learning", 6, 7) in over
    # "the city" thrice is not a content bigram (the unigram "city" is overused)
    assert not [
        f
        for f in found("the city and the city and the city")
        if f[0] == "overused" and " " in f[1]
    ]


def test_all_python_sourced():
    assert {f.source for f in find_repetition(W("I I went"), LEX)} == {"python"}


def test_overused_skips_filler_and_hedge_terms():
    # "like", "basically", "maybe" are flagged as fillers/hedges, never as overused
    s = "like cats like dogs like birds basically basically maybe a maybe b maybe"
    assert not [f for f in found(s) if f[0] == "overused"]
    # a frequent content word still is
    s = "like cats like cats like cats"
    assert [f[1:] for f in found(s) if f[0] == "overused"] == [
        ("cats", 1, 1),
        ("cats", 3, 3),
        ("cats", 5, 5),
    ]


def test_overused_bigram_skips_terms_and_filler_tokens():
    # neither the hedge bigram nor a bigram containing a filler is overused
    s = "sort of good, sort of bad, sort of fine; like pizza like pizza like pizza"
    assert not [f for f in found(s) if f[0] == "overused" and " " in f[1]]
