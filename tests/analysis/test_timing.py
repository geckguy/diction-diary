import pytest
from words import w

from diction_diary.analysis.timing import timing_metrics


def test_timing_basic():
    m = timing_metrics(
        [w(0, "a", 0.5, 0.8), w(1, "b", 2.0, 2.3), w(2, "c", 4.6, 5.0)], duration_s=6.0
    )
    assert m["speaking_time_s"] == pytest.approx(4.5) and m["wpm"] == pytest.approx(
        40.0
    )
    assert (
        m["pauses_gt_1s"],
        m["pauses_gt_2s"],
        m["longest_pause_s"],
        m["time_to_first_word_s"],
    ) == (2, 1, pytest.approx(2.3), 0.5)
