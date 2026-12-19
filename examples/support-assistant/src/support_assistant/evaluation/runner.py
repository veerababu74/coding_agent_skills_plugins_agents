"""Run graders over a dataset and gate on pass rates (use it in CI).

A prompt, model or retrieval change ships only if every grader's pass rate
stays at or above its threshold. Keep a held-out split you never tune on, so
the number you report is not overfitted.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from support_assistant.application.answer_question import AnswerQuestion
from support_assistant.domain.models import Usage
from support_assistant.domain.ports import Retriever
from support_assistant.evaluation.dataset import EvalCase
from support_assistant.evaluation.graders import Grade, Grader, Observation


@dataclass(frozen=True, slots=True)
class CaseResult:
    """All grades for one case."""

    case_id: str
    grades: tuple[Grade, ...]

    @property
    def passed(self) -> bool:
        """True when every grader passed."""
        return all(grade.passed for grade in self.grades)


@dataclass(frozen=True, slots=True)
class EvalReport:
    """Per-grader pass rates plus the failing cases to look at."""

    results: tuple[CaseResult, ...]
    usage: Usage = field(default_factory=Usage)

    @property
    def pass_rates(self) -> Mapping[str, float]:
        """Fraction of cases each grader passed."""
        totals: dict[str, list[bool]] = defaultdict(list)
        for result in self.results:
            for grade in result.grades:
                totals[grade.grader].append(grade.passed)
        return {name: sum(marks) / len(marks) for name, marks in totals.items()}

    def failures(self) -> Iterable[tuple[str, Grade]]:
        """``(case_id, grade)`` for every failed grade."""
        for result in self.results:
            for grade in result.grades:
                if not grade.passed:
                    yield result.case_id, grade

    def meets(self, threshold: float) -> bool:
        """True when every grader's pass rate reaches ``threshold``."""
        return all(rate >= threshold for rate in self.pass_rates.values())


class EvalRunner:
    """Answers each case and grades it."""

    def __init__(
        self,
        answerer: AnswerQuestion,
        retriever: Retriever,
        graders: Sequence[Grader],
        top_k: int = 4,
    ) -> None:
        """Use the same retriever and ``top_k`` as production, or results lie."""
        self._answerer = answerer
        self._retriever = retriever
        self._graders = tuple(graders)
        self._top_k = top_k

    def run(self, cases: Sequence[EvalCase]) -> EvalReport:
        """Grade every case."""
        results, usage = [], Usage()
        for case in cases:
            answer = self._answerer.execute(case.question)
            usage += answer.usage
            observation = Observation(
                case, answer, self._retriever.retrieve(case.question, self._top_k, "public")
            )
            grades = tuple(grader.grade(observation) for grader in self._graders)
            results.append(CaseResult(case.id, grades))
        return EvalReport(tuple(results), usage)
