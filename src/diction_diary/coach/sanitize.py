"""Drop or null coach output that points at findings or words that don't exist."""

from diction_diary.coach.schema import ReviewResponse


def _valid_span(start: int | None, end: int | None, word_count: int) -> bool:
    return start is not None and end is not None and 0 <= start <= end < word_count


def sanitize_review(
    r: ReviewResponse, finding_ids: set[int], word_count: int
) -> ReviewResponse:
    """A cleaned copy of `r`; the input is not modified.

    - verdicts for ids not in `finding_ids` are dropped
    - added findings whose span is outside [0, word_count) or reversed are dropped
    - an issue with such a span (or one missing end) keeps its text but both
      start_idx and end_idx become None
    `word_count` is len(transcript.words): all stored tokens, not just speech.
    """
    issues = [
        i
        if _valid_span(i.start_idx, i.end_idx, word_count)
        or (i.start_idx is None and i.end_idx is None)
        else i.model_copy(update={"start_idx": None, "end_idx": None})
        for i in r.issues
    ]
    return r.model_copy(
        update={
            "finding_verdicts": [
                v for v in r.finding_verdicts if v.finding_id in finding_ids
            ],
            "added_findings": [
                a
                for a in r.added_findings
                if _valid_span(a.start_idx, a.end_idx, word_count)
            ],
            "issues": issues,
        },
        deep=True,
    )
