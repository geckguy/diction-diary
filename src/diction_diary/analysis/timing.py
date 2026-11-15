"""Timing metrics: speaking time, rate and pauses.

Input is speech words only (see `phrases.speech_words`), so a pause is
measured across any non-speech token such as `[breath]` inside it.
"""

from itertools import pairwise

from diction_diary.models import Word


def timing_metrics(words: list[Word], duration_s: float) -> dict[str, float]:
    gaps = [b.start - a.end for a, b in pairwise(words)]
    speaking = words[-1].end - words[0].start if words else 0.0
    return {
        "duration_s": float(duration_s),
        "speaking_time_s": float(speaking),
        "word_count": float(len(words)),
        "wpm": len(words) / (speaking / 60) if speaking > 0 else 0.0,
        "pauses_gt_1s": float(sum(g > 1.0 for g in gaps)),
        "pauses_gt_2s": float(sum(g > 2.0 for g in gaps)),
        "longest_pause_s": float(max(gaps, default=0.0)),
        "time_to_first_word_s": float(words[0].start) if words else 0.0,
    }
