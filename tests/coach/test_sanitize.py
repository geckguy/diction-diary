from diction_diary.coach.fake import fake_review
from diction_diary.coach.sanitize import sanitize_review
from diction_diary.coach.schema import AddedFinding, FindingVerdict, Issue


def issue(start: int | None, end: int | None) -> Issue:
    return Issue(
        title="t",
        quote="q",
        start_idx=start,
        end_idx=end,
        why="w",
        better_version="b",
    )


def added(start: int, end: int, term: str = "x") -> AddedFinding:
    return AddedFinding(kind="filler", term=term, start_idx=start, end_idx=end, note="")


def test_sanitize_drops_unknown_and_out_of_range():
    r = fake_review().model_copy(
        update={
            "finding_verdicts": [
                FindingVerdict(finding_id=1, verdict="confirmed", note=None),
                FindingVerdict(finding_id=999, verdict="rejected", note=None),
            ],
            "added_findings": [
                AddedFinding(kind="filler", term="so", start_idx=3, end_idx=3, note=""),
                AddedFinding(
                    kind="filler", term="x", start_idx=40, end_idx=41, note=""
                ),
            ],
            "issues": [issue(5, 6), issue(80, 90)],
        }
    )
    s = sanitize_review(r, finding_ids={1}, word_count=20)
    assert [v.finding_id for v in s.finding_verdicts] == [1]
    assert [a.term for a in s.added_findings] == ["so"]
    assert (s.issues[0].start_idx, s.issues[1].start_idx) == (5, None)


def test_sanitize_edges():
    r = fake_review().model_copy(
        update={
            "added_findings": [
                added(0, 19, "ok"),
                added(5, 4, "reversed"),
                added(-1, 2, "negative"),
                added(19, 20, "end_eq_count"),
            ],
            "issues": [
                issue(7, 3),
                issue(-1, 2),
                issue(None, 4),
                issue(19, 20),
                issue(0, 19),
            ],
        }
    )
    # issues are 2–3 in the schema; model_copy skips validation, sanitize must not care
    s = sanitize_review(r, finding_ids=set(), word_count=20)
    assert [a.term for a in s.added_findings] == ["ok"]
    spans = [(i.start_idx, i.end_idx) for i in s.issues]
    assert spans == [(None, None), (None, None), (None, None), (None, None), (0, 19)]
    assert s.finding_verdicts == []


def test_sanitize_does_not_mutate_input():
    r = fake_review().model_copy(update={"issues": [issue(5, 6), issue(80, 90)]})
    before = r.model_dump()
    s = sanitize_review(r, finding_ids=set(), word_count=20)
    assert r.model_dump() == before
    assert s is not r
    assert r.issues[1].start_idx == 80


def test_sanitize_keeps_valid_review_unchanged():
    r = fake_review()
    ids = {v.finding_id for v in r.finding_verdicts}
    assert sanitize_review(r, finding_ids=ids, word_count=62) == r
