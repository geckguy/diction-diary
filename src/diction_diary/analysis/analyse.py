"""The deterministic analyser's entry point: metrics and findings."""

from diction_diary.analysis.lexicon import Lexicon, load_lexicon
from diction_diary.analysis.phrases import find_fillers_and_hedges, speech_words
from diction_diary.analysis.repetition import find_repetition
from diction_diary.analysis.structure import structure_findings
from diction_diary.analysis.timing import timing_metrics
from diction_diary.analysis.vocabulary import vocabulary_metrics
from diction_diary.models import AnalysisResult, Transcript

METRIC_NAMES = (
    "duration_s",
    "speaking_time_s",
    "word_count",
    "wpm",
    "pauses_gt_1s",
    "pauses_gt_2s",
    "longest_pause_s",
    "time_to_first_word_s",
    "fillers_certain_per_min",
    "fillers_candidate_per_min",
    "hedges_per_min",
    "repetition_count",
    "unique_words",
    "mtld",
    "uncommon_word_ratio",
    "avg_sentence_words",
)


def analyse(
    transcript: Transcript, duration_s: float, lex: Lexicon | None = None
) -> AnalysisResult:
    """Metrics and findings from the transcript's speech words only.

    Non-speech tokens ([breath], [laughter], bare punctuation) are silence:
    they are not counted as words and do not split pauses.
    """
    lex = lex or load_lexicon()
    words = speech_words(transcript.words, lex)

    fillers = find_fillers_and_hedges(words, lex)
    repeats = find_repetition(words, lex)
    # sentence ends may sit on non-speech tokens, so structure sees them all
    structure, starters = structure_findings(transcript.words, lex)
    timing = timing_metrics(words, duration_s)

    minutes = timing["speaking_time_s"] / 60

    def per_min(n: int) -> float:
        return n / minutes if minutes > 0 else 0.0

    metrics = {
        **timing,
        "fillers_certain_per_min": per_min(
            sum(f.kind == "filler" and f.confidence == "high" for f in fillers)
        ),
        "fillers_candidate_per_min": per_min(
            sum(f.kind == "filler" and f.confidence == "candidate" for f in fillers)
        ),
        "hedges_per_min": per_min(sum(f.kind == "hedge" for f in fillers)),
        "repetition_count": float(
            sum(f.kind in ("repetition", "restart") for f in repeats)
        ),
        **vocabulary_metrics(words, lex),
        **structure,
    }
    findings = sorted(fillers + repeats + starters, key=lambda f: f.start_idx)
    return AnalysisResult(
        metrics={k: float(metrics[k]) for k in METRIC_NAMES}, findings=findings
    )
