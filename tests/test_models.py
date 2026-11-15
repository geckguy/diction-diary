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
