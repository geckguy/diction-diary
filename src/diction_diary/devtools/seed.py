"""Seeded practice history for working on the stats page and other screens.

The transcripts are made-up speech, but everything after them is the real code:
`analyse()` produces the python metrics and findings, the coach's review is a
validated `ReviewResponse`, the llm metrics come from the pipeline's
`llm_metrics()`, and suggestion adoption comes from `update_adoption()`. Over
the history fillers and hedges fall, vocabulary widens (so MTLD rises), rubric
scores climb, "basically" is retired and "literally" creeps in.
"""

import random
from dataclasses import dataclass
from datetime import date, timedelta

from diction_diary.analysis.analyse import analyse
from diction_diary.analysis.lexicon import load_lexicon, normalize_token
from diction_diary.coach.schema import (
    AddedFinding,
    FindingVerdict,
    Issue,
    NextFocus,
    ReviewResponse,
    Rubric,
    Strength,
    Suggestion,
)
from diction_diary.memory.suggestions import update_adoption
from diction_diary.models import (
    RUBRIC_DIMENSIONS,
    Finding,
    SessionStatus,
    Transcript,
    Word,
)
from diction_diary.store.repo import Repo
from diction_diary.topics.bank import Topic
from diction_diary.worker.pipeline import llm_metrics

SEED_NAME = "seed"  # stored as the transcriber, provider and model

# Plain, repetitive sentences: early sessions lean on these (low MTLD).
_BASIC = [
    "it was really good and it was really nice",
    "i liked it a lot and it was fun",
    "the thing is it was good for me",
    "it is a good thing for a lot of people",
    "we did a lot of things and it was nice",
    "it was a good time and a good place",
    "people like it because it is good",
    "that was the main thing for me",
    "it was nice to see a lot of people",
    "the place was good and the people were nice",
]
# Varied sentences: later sessions draw more of these (higher MTLD).
_RICH = [
    "the morning light turned the hills a deep shade of gold",
    "my grandmother kept every letter in a battered tin box",
    "a good argument starts with the claim and then earns it",
    "cities feel different once you walk them before dawn",
    "the market smelled of cardamom, diesel and wet stone",
    "every craft rewards patience more than raw talent",
    "we argued about it for hours and nobody changed their mind",
    "the experiment failed twice before anyone checked the wiring",
    "boredom pushes children to invent their own games",
    "the river had carved a canyon over millions of years",
    "a single clear example beats three vague ones",
    "her answer was short, specific and impossible to forget",
    "trains give you time to watch a country unfold",
    "the recipe only works if you toast the spices first",
    "most decisions get easier once you name the trade-off",
    "the orchestra tuned while the audience settled into silence",
    "old maps show what people feared as much as what they knew",
    "my first job taught me to listen before answering",
    "the bridge swayed slightly whenever a truck crossed",
    "good teachers ask questions they cannot answer themselves",
    "the festival filled every street with drums and lanterns",
    "a budget tells you what someone actually values",
    "the storm cleared and left the air cold and bright",
    "language shapes which details we even notice",
]
# Rare words (zipf < 4), introduced a few per session as vocabulary widens.
_RARE = [
    "serendipitous", "ubiquitous", "meticulous", "ephemeral", "nuanced", "eloquent",
    "pragmatic", "succinct", "lucid", "poignant", "frugal", "wistful", "brisk",
    "mellow", "sprawling", "arduous", "tenacious", "whimsical", "austere",
    "luminous", "verdant", "placid", "gregarious", "laconic", "cogent", "salient",
    "astute", "fervent", "jovial", "pensive", "somber", "stoic", "zealous",
    "plethora", "myriad", "quaint", "idyllic", "bustling", "savory", "tranquil",
]  # fmt: skip
_SUGGESTIONS = [
    ("really important", "pivotal"),
    ("very big", "vast"),
    ("very clear", "vivid"),
    ("a lot of", "abundant"),
    ("good fit", "apt"),
    ("really interesting", "compelling"),
    ("very careful", "rigorous"),
    ("short", "concise"),
]
_FOCI = [
    ("Start on the point", "Make your first sentence the claim, with no filler."),
    ("Pause instead of um", "When you need a moment, stay silent instead of saying um."),
    ("One concrete example", "Back your main point with one specific example."),
    ("Land the ending", "Finish with a one-sentence summary, then stop."),
    ("Cut the hedges", "Say 'I think' at most once; state the rest plainly."),
    ("Signpost the structure", "Say how many points you have, then number them."),
]  # fmt: skip
_FOCUS_WEIGHTS = {"yes": 0.4, "partly": 0.35, "no": 0.25}


class SeedRefused(Exception):
    """The database already has sessions; seeding would mix fake and real data."""


@dataclass
class _Plan:
    day: date
    topic: Topic
    retry_of: int | None  # index into the plan list


def _schedule(
    rng: random.Random, bank: list[Topic], end: date, days: int
) -> list[_Plan]:
    """About 1–2 sessions a day with a few gap days; the last 5 days are never
    skipped, so the current streak is at least 3 (when days >= 3)."""
    plans: list[_Plan] = []
    retry_next = True
    for k in range(days):
        day = end - timedelta(days=days - 1 - k)
        if days - k > 5 and rng.random() < 0.12:
            continue
        plans.append(_Plan(day, rng.choice(bank), None))
        if rng.random() < 0.4:
            first = len(plans) - 1
            if retry_next:
                plans.append(_Plan(day, plans[first].topic, first))
            else:
                plans.append(_Plan(day, rng.choice(bank), None))
            retry_next = not retry_next
    return plans


class _Speech:
    """Builds timed words: ~2.6 words a second, with pauses between sentences."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.words: list[Word] = []
        self.t = 0.6

    def say(self, text: str) -> int:
        """Append the words of `text`; return the index of the first one."""
        first = len(self.words)
        for token in text.split():
            dur = 0.25 + 0.15 * self.rng.random()
            self.words.append(
                Word(
                    len(self.words),
                    token,
                    round(self.t, 2),
                    round(self.t + dur, 2),
                    0.9,
                )
            )
            self.t += dur + 0.06
        return first

    def pause(self, seconds: float) -> None:
        self.t += seconds

    def first_index(self, token: str) -> int | None:
        for w in self.words:
            if normalize_token(w.text) == token:
                return w.index
        return None


def _transcript(
    rng: random.Random,
    progress: float,
    seen_rare: list[str],
    new_rare: list[str],
    adoptable: list[str],
) -> tuple[Transcript, float, int]:
    """A transcript, its duration, and the index of the added "well" filler."""
    sp = _Speech(rng)
    filler_p = 0.45 * (1 - progress) + 0.05
    hedge_p = 0.25 * (1 - progress) + 0.05
    rich_p = 0.1 + 0.85 * progress

    sp.say("[breath]")
    sp.say("[UM]")  # every session opens with at least one hesitation
    sp.say("so the main point is this")
    sp.say("i think")
    well = sp.say("well,")
    sentences = [
        rng.choice(_RICH) if rng.random() < rich_p else rng.choice(_BASIC)
        for _ in range(26)
    ]
    rare = list(new_rare) + rng.sample(seen_rare, min(len(seen_rare), 2))
    if adoptable and rng.random() < 0.45:
        rare.append(rng.choice(adoptable))
    for word in rare:
        sentences.insert(rng.randrange(len(sentences) + 1), f"it felt {word} to me")
    if progress < 0.3:
        sentences.insert(rng.randrange(len(sentences) + 1), "basically it was fine")
    if progress > 0.8:
        sentences.insert(rng.randrange(len(sentences) + 1), "it was literally perfect")

    for sentence in sentences:
        if rng.random() < filler_p:
            sp.say(rng.choice(["[UM]", "um,", "uh,", "like,", "you know,"]))
        if rng.random() < hedge_p:
            sp.say(rng.choice(["maybe", "kind of", "i guess"]))
        sp.say(sentence + ".")
        long_pause = rng.random() < 0.35 * (1 - progress) + 0.05
        if rng.random() < 0.2:
            sp.say("[breath]")
        sp.pause(1.1 + rng.random() if long_pause else 0.25 + 0.2 * rng.random())
    duration = round(sp.t + 0.8, 2)
    text = " ".join(w.text for w in sp.words)
    return Transcript(text, sp.words, "en"), duration, well


def _score(rng: random.Random, progress: float, bonus: float) -> int:
    raw = 2.3 + 2.0 * progress + bonus + rng.uniform(-0.6, 0.6)
    return max(1, min(5, round(raw)))


def _review(
    rng: random.Random,
    python: list[Finding],
    transcript: Transcript,
    well: int,
    progress: float,
    first: bool,
    retry: bool,
    focus_idx: int,
    suggestions: list[tuple[str, str]],
) -> ReviewResponse:
    # One candidate filler rejected; certain fillers confirmed; the rest
    # (hedges, starters, repetition) left unreviewed, as a real coach might.
    rejectable = [
        f for f in python
        if f.kind == "filler" and f.confidence == "candidate"
        and f.term not in ("basically", "literally")
    ]  # fmt: skip
    rejected = rejectable[0].id if rejectable else None
    verdicts = [
        FindingVerdict(
            finding_id=f.id,
            verdict="rejected" if f.id == rejected else "confirmed",
            note="Starts the sentence on purpose." if f.id == rejected else None,
        )
        for f in python
        if f.kind == "filler"
    ]
    added = [
        AddedFinding(
            kind="filler",
            term="well",
            start_idx=well,
            end_idx=well,
            note="'Well' buys time here.",
        )
    ]
    tokens = [normalize_token(w.text) for w in transcript.words]
    if tokens.count("really") >= 2:
        i = tokens.index("really")
        added.append(
            AddedFinding(
                kind="overused",
                term="really",
                start_idx=i,
                end_idx=i,
                note="'Really' carries most of the emphasis today.",
            )
        )
    bonus = 0.4 if retry else 0.0
    title, instruction = _FOCI[focus_idx % len(_FOCI)]
    followed = "n/a" if first else rng.choices(
        list(_FOCUS_WEIGHTS),
        [_FOCUS_WEIGHTS["yes"] + 0.4 * progress, _FOCUS_WEIGHTS["partly"],
         _FOCUS_WEIGHTS["no"] * (1 - progress) + 0.05],
    )[0]  # fmt: skip
    return ReviewResponse(
        finding_verdicts=verdicts,
        added_findings=added,
        gist="A clear main idea that gets steadier as the talk goes on.",
        issues=[
            Issue(
                title="Hesitant opening",
                quote="um so the main point is this",
                start_idx=1,
                end_idx=7,
                why="The first seconds set the listener's trust.",
                better_version="The main point is this.",
            ),
            Issue(
                title="Hedge before the claim",
                quote="i think well",
                start_idx=None,
                end_idx=None,
                why="The hedge undercuts a claim you clearly hold.",
                better_version="State it, then give the reason.",
            ),
        ],
        strengths=[Strength(title="Concrete detail", note="One image made it vivid.")],
        progress="Fewer fillers than last week, and longer stretches without one.",
        focus_followed=followed,
        focus_next=NextFocus(title=title, instruction=instruction),
        suggestions=[Suggestion(original=o, suggested=s) for o, s in suggestions],
        rubric=Rubric(**{d: _score(rng, progress, bonus) for d in RUBRIC_DIMENSIONS}),
        notebook=(
            "## Habits (first seen)\n- Opens with um before the first idea.\n\n"
            f"## Current focus\n- {title}: {instruction}\n"
        ),
    )


def seed_history(
    repo: Repo, bank: list[Topic], end: date, days: int = 42, seed: int = 7
) -> int:
    """Write `days` days of done sessions ending on `end`; return the count.

    Refuses (SeedRefused) when the database already has any session.
    """
    if days < 1:
        raise ValueError("days must be at least 1")
    if repo.has_sessions():
        raise SeedRefused("the database already has sessions")
    rng = random.Random(seed)
    lex = load_lexicon()
    plans = _schedule(rng, bank, end, days)
    ids: list[int] = []
    seen_rare: list[str] = []
    suggested: list[str] = []
    with repo.transaction():
        if repo.has_sessions():  # re-checked under the lock
            raise SeedRefused("the database already has sessions")
        for n, plan in enumerate(plans):
            progress = n / (len(plans) - 1) if len(plans) > 1 else 1.0
            new_rare = _RARE[(2 * n) % len(_RARE) : (2 * n) % len(_RARE) + 2]
            transcript, duration, well = _transcript(
                rng, progress, seen_rare, new_rare, suggested
            )
            seen_rare.extend(w for w in new_rare if w not in seen_rare)
            pairs = rng.sample(_SUGGESTIONS, 1 + (rng.random() < 0.4))
            sid = _write_session(
                repo,
                rng,
                lex,
                plan,
                ids,
                transcript,
                duration,
                well,
                progress,
                n,
                pairs,
            )
            suggested.extend(s for _, s in pairs if s not in suggested)
            ids.append(sid)
    return len(ids)


def _write_session(
    repo, rng, lex, plan: _Plan, ids, transcript, duration, well, progress, n, pairs
) -> int:
    retry = plan.retry_of is not None
    parent = ids[plan.retry_of] if retry else None
    repo.log_topic(plan.day, plan.topic.id, "shown")
    sid = repo.create_session(plan.day, plan.topic.id, 2 if retry else 1, parent, "")
    repo.save_transcript(sid, transcript)
    repo.set_session_meta(
        sid, duration_s=duration, transcriber=SEED_NAME, provider=SEED_NAME,
        model=SEED_NAME,
    )  # fmt: skip

    result = analyse(transcript, duration, lex)
    finding_ids = repo.replace_findings(sid, "python", result.findings)
    for f, fid in zip(result.findings, finding_ids, strict=True):
        f.id = fid
    repo.replace_metrics(sid, "python", result.metrics)

    review = _review(
        rng, result.findings, transcript, well, progress, n == 0, retry, n, pairs
    )
    for v in review.finding_verdicts:
        repo.set_verdict(v.finding_id, v.verdict, v.note)
    repo.replace_findings(
        sid,
        "llm",
        [
            Finding(a.kind, a.term, a.start_idx, a.end_idx, "llm", verdict="added",
                    note=a.note)
            for a in review.added_findings
        ],
    )  # fmt: skip
    repo.replace_metrics(
        sid,
        "llm",
        llm_metrics(review, result.findings, result.metrics["speaking_time_s"]),
    )
    repo.save_review(
        sid,
        review.model_dump_json(),
        review.focus_next.title,
        review.focus_next.instruction,
        review.focus_followed,
    )
    repo.save_suggestions(sid, [(s.original, s.suggested) for s in review.suggestions])
    repo.save_notebook_version(sid, review.notebook)
    update_adoption(repo, sid, transcript)
    repo.log_topic(plan.day, plan.topic.id, "done")
    repo.set_status(sid, SessionStatus.DONE)
    return sid
