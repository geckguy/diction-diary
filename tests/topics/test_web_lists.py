import re
from pathlib import Path

from diction_diary.topics import bank

TOPICS_TS = Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "topics.ts"


def _array(source: str, name: str) -> list[str]:
    body = re.search(rf"export const {name}\b[^=]*=\s*\[(.*?)\]", source, re.DOTALL)
    assert body, f"{name} array literal not found"
    return re.findall(r"'([^']*)'", body.group(1))


def test_web_topic_lists_match_the_bank():
    source = TOPICS_TS.read_text()
    assert _array(source, "FORMATS") == list(bank.FORMATS)
    assert _array(source, "DOMAINS") == list(bank.DOMAINS)
