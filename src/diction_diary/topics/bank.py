import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

DOMAINS: tuple[str, ...] = (
    "philosophy",
    "sports",
    "technology",
    "science",
    "history",
    "food",
    "travel",
    "arts_culture",
    "music",
    "business_economics",
    "psychology",
    "nature_environment",
    "everyday_life",
    "society",
    "language",
)
FORMATS: tuple[str, ...] = (
    "opinion",
    "story",
    "explain",
    "describe",
    "argue",
    "compare",
    "hypothetical",
)
FAMILIARITIES: tuple[str, ...] = ("known", "new")

_KEYS = ("id", "prompt", "domain", "format", "familiarity", "primer")


@dataclass(frozen=True)
class Topic:
    id: str
    prompt: str
    domain: str
    format: str
    familiarity: str
    primer: str | None


def _parse(raw: object, index: int) -> Topic:
    if not isinstance(raw, dict):
        raise ValueError(f"entry #{index}: expected an object")  # noqa: TRY004
    tid = raw.get("id")
    label = tid if isinstance(tid, str) and tid else f"entry #{index}"
    missing = [k for k in _KEYS if k not in raw]
    if missing:
        raise ValueError(f"{label}: missing keys {missing}")
    for k in ("id", "prompt", "domain", "format", "familiarity"):
        if not isinstance(raw[k], str) or not raw[k].strip():
            raise ValueError(f"{label}: {k} must be a non-empty string")
    if raw["domain"] not in DOMAINS:
        raise ValueError(f"{label}: unknown domain {raw['domain']!r}")
    if raw["format"] not in FORMATS:
        raise ValueError(f"{label}: unknown format {raw['format']!r}")
    if raw["familiarity"] not in FAMILIARITIES:
        raise ValueError(f"{label}: unknown familiarity {raw['familiarity']!r}")
    primer = raw["primer"]
    if primer is not None and not isinstance(primer, str):
        raise ValueError(f"{label}: primer must be a string or null")
    if raw["familiarity"] == "new" and not (primer and primer.strip()):
        raise ValueError(f"{label}: 'new' topics require a non-empty primer")
    if raw["familiarity"] == "known" and primer is not None:
        raise ValueError(f"{label}: 'known' topics must not have a primer")
    return Topic(
        id=raw["id"],
        prompt=raw["prompt"],
        domain=raw["domain"],
        format=raw["format"],
        familiarity=raw["familiarity"],
        primer=primer,
    )


def load_bank(path: Path | None = None) -> list[Topic]:
    if path is None:
        text = (
            resources.files("diction_diary.topics")
            .joinpath("topics.json")
            .read_text("utf-8")
        )
    else:
        text = Path(path).read_text("utf-8")
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("topic bank must be a JSON list")  # noqa: TRY004
    topics: list[Topic] = []
    seen: set[str] = set()
    for i, raw in enumerate(data):
        topic = _parse(raw, i)
        if topic.id in seen:
            raise ValueError(f"{topic.id}: duplicate id")
        seen.add(topic.id)
        topics.append(topic)
    return topics
