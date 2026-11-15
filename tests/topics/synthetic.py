from diction_diary.topics.bank import DOMAINS, FORMATS, Topic


def synthetic_bank() -> list[Topic]:
    """420 topics: every domain x format combination, 2 known + 2 new each."""
    topics: list[Topic] = []
    n = 0
    for domain in DOMAINS:
        for fmt in FORMATS:
            for familiarity in ("known", "known", "new", "new"):
                n += 1
                topics.append(
                    Topic(
                        id=f"t{n:04d}",
                        prompt=f"Synthetic {fmt} prompt {n} about {domain}",
                        domain=domain,
                        format=fmt,
                        familiarity=familiarity,
                        primer=f"Primer for topic {n}."
                        if familiarity == "new"
                        else None,
                    )
                )
    return topics
