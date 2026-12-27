"""How often the search finds the right answer, on questions it has never seen.

It asks no model, so it costs nothing. The least numbers are a little under what was
measured: a change of the answers may move a few questions, a worse search moves many.
"""

from collections import Counter
from pathlib import Path

from sqlalchemy.orm import Session
from test_knowledge import db, filled, pytestmark

from tori.assistant_ai import CLOSE, FAR
from tori.knowledge import asked, folder, search

__all__ = ["db", "filled", "pytestmark"]
here = Path(__file__).parent


def questions() -> list[tuple[str, str, str]]:
    """How it is written (vi, plain, typo or en), the words, and what should be found."""
    return [
        (kind, words, source)
        for source, line in asked((here / "knowledge_questions.txt").read_text())
        for kind, _, words in [line.partition(": ")]
    ]


def test_the_questions_are_not_among_the_stored_examples() -> None:
    stored = asked((folder / "questions.txt").read_text(encoding="utf-8"))
    known = {line.casefold() for _, line in stored}
    assert not [words for _, words, _ in questions() if words.casefold() in known]


def test_the_right_answer_is_found_however_the_question_is_typed(db: Session) -> None:
    count: Counter[str] = Counter()
    first: Counter[str] = Counter()
    given: Counter[str] = Counter()
    misled = astray = 0
    for kind, words, source in questions():
        found = search(db, words, "en" if kind == "en" else "vi")
        if source == "answer:none":
            astray += bool(found) and found[0].score >= CLOSE
            continue
        count[kind] += 1
        first[kind] += bool(found) and found[0].source == source
        given[kind] += any(one.source == source and one.score > FAR for one in found)
        misled += bool(found) and found[0].score >= CLOSE and found[0].source != source
    share = {kind: round(100 * given[kind] / count[kind]) for kind in count}
    best = {kind: round(100 * first[kind] / count[kind]) for kind in count}
    # Measured 82, 94, 96 and 94. With the accents kept only 65 without them were found.
    least = {"vi": 78, "plain": 88, "typo": 88, "en": 90}
    assert not {kind for kind in least if share[kind] < least[kind]}, share
    assert sum(first.values()) >= 0.66 * count.total(), best
    # Told as it is when no model answers: 4 wrong ones, and 1 about something else.
    assert misled <= 5 and astray <= 2
