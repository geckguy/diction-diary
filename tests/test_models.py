from diction_diary.models import SessionStatus, Transcript, Word


def test_session_status_values():
    assert [s.value for s in SessionStatus] == [
        "recorded",
        "transcribing",
        "analysing",
        "done",
        "coach_pending",
        "failed",
    ]


def test_transcripts_compare_by_value():
    def make():
        return Transcript("Hi.", [Word(0, "Hi.", 0.0, 0.4, None)], "en")

    assert make() == make()


def test_counts_as_usage_unless_rejected():
    from diction_diary.models import Finding, counts_as_usage

    for verdict, expected in [
        ("confirmed", True),
        ("added", True),
        (None, True),
        ("rejected", False),
    ]:
        assert (
            counts_as_usage(Finding("filler", "um", 0, 0, "python", verdict=verdict))
            is expected
        )
