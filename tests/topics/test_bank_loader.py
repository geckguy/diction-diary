import json

import pytest
from synthetic import synthetic_bank

from diction_diary.topics.bank import DOMAINS, FORMATS, Topic, load_bank


def entry(**over):
    base = {
        "id": "t0001",
        "prompt": "Why do we find ruins beautiful?",
        "domain": "philosophy",
        "format": "opinion",
        "familiarity": "known",
        "primer": None,
    }
    base.update(over)
    return base


def write(tmp_path, entries):
    p = tmp_path / "topics.json"
    p.write_text(json.dumps(entries))
    return p


def test_loads_valid_entries(tmp_path):
    new = entry(
        id="t0002",
        prompt="What is a tontine?",
        domain="business_economics",
        format="explain",
        familiarity="new",
        primer="A pooled annuity.",
    )
    topics = load_bank(write(tmp_path, [entry(), new]))
    assert topics == [
        Topic(
            "t0001",
            "Why do we find ruins beautiful?",
            "philosophy",
            "opinion",
            "known",
            None,
        ),
        Topic(
            "t0002",
            "What is a tontine?",
            "business_economics",
            "explain",
            "new",
            "A pooled annuity.",
        ),
    ]


@pytest.mark.parametrize(
    "bad, key",
    [
        (entry(id="t0009", domain="cooking"), "domain"),
        (entry(id="t0009", format="rant"), "format"),
        (entry(id="t0009", familiarity="maybe"), "familiarity"),
        (entry(id="t0009", familiarity="new", primer=None), "primer"),
        (entry(id="t0009", familiarity="new", primer=""), "primer"),
        (entry(id="t0009", primer="should not be here"), "primer"),
    ],
)
def test_rejects_invalid_entry_naming_id(tmp_path, bad, key):
    with pytest.raises(ValueError, match="t0009"):
        load_bank(write(tmp_path, [entry(), bad]))


def test_rejects_unknown_domain(tmp_path):
    with pytest.raises(ValueError, match="t0007"):
        load_bank(write(tmp_path, [entry(id="t0007", domain="cooking")]))


def test_rejects_unknown_format(tmp_path):
    with pytest.raises(ValueError, match="t0007"):
        load_bank(write(tmp_path, [entry(id="t0007", format="rant")]))


def test_new_requires_primer(tmp_path):
    with pytest.raises(ValueError, match="t0007"):
        load_bank(write(tmp_path, [entry(id="t0007", familiarity="new", primer=None)]))


def test_known_forbids_primer(tmp_path):
    with pytest.raises(ValueError, match="t0007"):
        load_bank(write(tmp_path, [entry(id="t0007", primer="nope")]))


def test_rejects_missing_key(tmp_path):
    bad = entry(id="t0007")
    del bad["prompt"]
    with pytest.raises(ValueError, match="t0007"):
        load_bank(write(tmp_path, [bad]))


def test_rejects_duplicate_ids(tmp_path):
    with pytest.raises(ValueError, match="t0001"):
        load_bank(write(tmp_path, [entry(), entry(prompt="other")]))


def test_synthetic_bank_shape():
    b = synthetic_bank()
    assert len(b) == 420
    assert {t.domain for t in b} == set(DOMAINS)
    assert {t.format for t in b} == set(FORMATS)
    assert len({t.id for t in b}) == 420 and len({t.prompt for t in b}) == 420
    assert b[0].id == "t0001" and b[-1].id == "t0420"
    assert sum(t.familiarity == "new" and bool(t.primer) for t in b) == 210
    assert all(t.primer is None for t in b if t.familiarity == "known")
