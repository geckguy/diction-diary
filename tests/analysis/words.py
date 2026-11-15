"""Test helper shared by the analysis tests: build Words from a string."""

from diction_diary.models import Word


def W(s: str, spacing: float = 0.3) -> list[Word]:
    """One Word per space-separated token, `spacing` seconds apart, 0.2 s long."""
    return [
        Word(index=i, text=t, start=i * spacing, end=i * spacing + 0.2, confidence=None)
        for i, t in enumerate(s.split())
    ]
