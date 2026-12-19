"""Golden eval cases stored as JSON Lines (one case per line, easy to diff and review)."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class EvalCase:
    """One question with what a good answer must satisfy.

    Attributes:
        id: Stable id, so results can be compared across runs.
        question: What the user asks.
        expected_documents: Documents retrieval must find (recall).
        expected_phrases: Phrases a correct answer contains (case-insensitive).
        expect_no_answer: True for out-of-scope questions the assistant must decline.
        tags: Free labels for slicing results (``refunds``, ``adversarial``...).
    """

    id: str
    question: str
    expected_documents: tuple[str, ...] = ()
    expected_phrases: tuple[str, ...] = ()
    expect_no_answer: bool = False
    tags: tuple[str, ...] = ()


KNOWN_KEYS = frozenset(
    {"id", "question", "expected_documents", "expected_phrases", "expect_no_answer", "tags"}
)


def parse_case(line: str) -> EvalCase:
    """One JSONL line as an ``EvalCase``; unknown keys are an error (catches typos)."""
    raw = json.loads(line)
    if unknown := set(raw) - KNOWN_KEYS:
        raise ValueError(f"unknown eval case keys: {sorted(unknown)}")
    return EvalCase(
        id=str(raw["id"]),
        question=str(raw["question"]),
        expected_documents=tuple(raw.get("expected_documents", ())),
        expected_phrases=tuple(raw.get("expected_phrases", ())),
        expect_no_answer=bool(raw.get("expect_no_answer", False)),
        tags=tuple(raw.get("tags", ())),
    )


def load_cases(path: Path) -> Sequence[EvalCase]:
    """All cases in ``path``, skipping blank lines; duplicate ids are an error."""
    lines = path.read_text(encoding="utf-8").splitlines()
    cases = [parse_case(line) for line in lines if line.strip()]
    ids = [case.id for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate eval case ids")
    return cases
