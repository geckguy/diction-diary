import re
from collections import Counter
from itertools import combinations

from diction_diary.topics.bank import DOMAINS, FORMATS, load_bank

B = load_bank()


def _tokens(prompt: str) -> frozenset[str]:
    return frozenset(re.findall(r"\w+", prompt.lower()))


def test_size():
    assert 680 <= len(B) <= 720


def test_ids():
    assert all(re.fullmatch(r"t\d{4}", t.id) for t in B)
    assert len({t.id for t in B}) == len(B)


def test_enums():
    assert {t.domain for t in B} == set(DOMAINS)
    assert {t.format for t in B} == set(FORMATS)


def test_domain_balance():
    assert min(Counter(t.domain for t in B).values()) >= 40


def test_format_balance():
    assert min(Counter(t.format for t in B).values()) >= 80


def test_familiarity_mix():
    assert 0.35 <= sum(t.familiarity == "new" for t in B) / len(B) <= 0.50


def test_primers():
    for t in B:
        if t.familiarity == "new":
            assert t.primer and len(t.primer) <= 300 and t.primer.count(".") <= 3, t.id
        else:
            assert t.primer is None, t.id


def test_no_duplicates():
    norm = [re.sub(r"\W+", " ", t.prompt.lower()).strip() for t in B]
    assert len(set(norm)) == len(norm)


def test_no_near_duplicates():
    toks = [(t.id, _tokens(t.prompt)) for t in B]
    near = [
        (a_id, b_id)
        for (a_id, a), (b_id, b) in combinations(toks, 2)
        if len(a & b) / len(a | b) > 0.7
    ]
    assert near == []


def test_not_data_science_heavy():
    kw = (
        "machine learning",
        "data science",
        "neural network",
        "statistics",
        "algorithm",
        "dataset",
    )
    assert sum(any(k in t.prompt.lower() for k in kw) for t in B) <= len(B) * 0.02
