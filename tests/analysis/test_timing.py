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


def test_timing_keys_and_floats():
    m = timing_metrics([w(0, "a", 0.5, 0.8)], duration_s=3.0)
    assert set(m) == {
        "duration_s",
        "speaking_time_s",
        "word_count",
        "wpm",
        "pauses_gt_1s",
        "pauses_gt_2s",
        "longest_pause_s",
        "time_to_first_word_s",
    }
    assert all(type(v) is float for v in m.values())


def test_single_word():
    m = timing_metrics([w(0, "hi", 1.0, 1.3)], duration_s=3.0)
    assert m["speaking_time_s"] == pytest.approx(0.3)
    assert m["wpm"] == pytest.approx(200.0) and m["longest_pause_s"] == 0.0


def test_zero_length_word_has_no_rate():
    m = timing_metrics([w(0, "hi", 1.0, 1.0)], duration_s=3.0)
    assert m["speaking_time_s"] == 0.0 and m["wpm"] == 0.0


def test_empty():
    m = timing_metrics([], duration_s=5.0)
    assert m["duration_s"] == 5.0
    assert all(v == 0.0 for k, v in m.items() if k != "duration_s")
