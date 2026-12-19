from pathlib import Path

import pytest

from support_assistant.application.answer_question import AnswerQuestion
from support_assistant.domain.models import Answer, AnswerStatus, Citation, StopReason
from support_assistant.evaluation.dataset import EvalCase, load_cases, parse_case
from support_assistant.evaluation.graders import (
    DEFAULT_GRADERS,
    CitesRetrievedSources,
    ContainsExpectedPhrases,
    DeclinesWhenOutOfScope,
    LLMJudge,
    Observation,
    RetrievalRecall,
)
from support_assistant.evaluation.runner import EvalRunner
from tests.fakes import FakeChatModel, FakeRetriever, chunk, reply

RETRIEVED = [chunk("refunds#0", "Refunds take 5 business days.")]
CITED = (Citation("refunds#0", "refunds", "Refunds"),)


def observe(answer: Answer, case: EvalCase | None = None) -> Observation:
    return Observation(
        case or EvalCase("c", "q", ("refunds",), ("5 business days",)), answer, RETRIEVED
    )


def answered(text: str = "5 business days [1]", citations=CITED) -> Answer:  # type: ignore[no-untyped-def]
    return Answer(text, AnswerStatus.ANSWERED, citations)


def test_parse_case_reads_all_fields() -> None:
    case = parse_case('{"id": 1, "question": "q", "expect_no_answer": true, "tags": ["x"]}')
    assert (case.id, case.expect_no_answer, case.tags) == ("1", True, ("x",))


def test_parse_case_rejects_typos() -> None:
    with pytest.raises(ValueError, match="expected_phrase"):
        parse_case('{"id": "a", "question": "q", "expected_phrase": ["x"]}')


def test_load_cases_rejects_duplicate_ids(tmp_path: Path) -> None:
    path = tmp_path / "cases.jsonl"
    path.write_text('{"id": "a", "question": "q"}\n\n{"id": "a", "question": "r"}\n')
    with pytest.raises(ValueError, match="duplicate"):
        load_cases(path)


def test_shipped_golden_set_loads() -> None:
    cases = load_cases(Path(__file__).parents[2] / "evals" / "golden.jsonl")
    assert any(case.expect_no_answer for case in cases)


def test_recall_reports_missing_documents() -> None:
    case = EvalCase("c", "q", ("refunds", "shipping"))
    grade = RetrievalRecall().grade(observe(answered(), case))
    assert (grade.passed, grade.reason) == (False, "missing ['shipping']")


@pytest.mark.parametrize(
    ("status", "expect_no_answer", "passed"),
    [
        (AnswerStatus.NO_CONTEXT, True, True),
        (AnswerStatus.ANSWERED, True, False),
        (AnswerStatus.NO_CONTEXT, False, False),
        (AnswerStatus.REFUSED, True, True),
    ],
)
def test_declines_only_out_of_scope(
    status: AnswerStatus, expect_no_answer: bool, passed: bool
) -> None:
    case = EvalCase("c", "q", expect_no_answer=expect_no_answer)
    assert DeclinesWhenOutOfScope().grade(observe(Answer("x", status), case)).passed is passed


def test_citations_must_exist_and_be_retrieved() -> None:
    grader = CitesRetrievedSources()
    assert grader.grade(observe(answered())).passed
    assert grader.grade(observe(answered(citations=()))).reason == "no citations"
    stray = (Citation("other#0", "other", "Other"),)
    assert not grader.grade(observe(answered(citations=stray))).passed
    assert grader.grade(observe(Answer("x", AnswerStatus.NO_CONTEXT))).passed


def test_expected_phrases_ignore_case() -> None:
    grader = ContainsExpectedPhrases()
    assert grader.grade(observe(answered("5 BUSINESS DAYS"))).passed
    assert not grader.grade(observe(answered("soon"))).passed


def test_llm_judge_reads_pass_and_fail() -> None:
    assert LLMJudge(FakeChatModel([reply("PASS: correct")])).grade(observe(answered())).passed
    assert not LLMJudge(FakeChatModel([reply("FAIL: wrong")])).grade(observe(answered())).passed


def test_llm_judge_fails_when_judge_is_cut_off() -> None:
    judge = LLMJudge(FakeChatModel([reply("PASS", StopReason.MAX_TOKENS)]))
    assert not judge.grade(observe(answered())).passed


def test_llm_judge_skips_declined_answers() -> None:
    judge_model = FakeChatModel([reply("FAIL")])
    assert LLMJudge(judge_model).grade(observe(Answer("x", AnswerStatus.NO_CONTEXT))).passed
    assert judge_model.requests == []


def test_runner_reports_pass_rates_and_failures() -> None:
    retriever = FakeRetriever(RETRIEVED)
    model = FakeChatModel([reply("Refunds take 5 business days [1].")])
    runner = EvalRunner(AnswerQuestion(retriever, model), retriever, DEFAULT_GRADERS)
    cases = [EvalCase("ok", "q", ("refunds",), ("5 business days",)), EvalCase("bad", "q", ("x",))]
    report = runner.run(cases)
    assert report.pass_rates["retrieval_recall"] == 0.5
    assert [(cid, g.grader) for cid, g in report.failures()] == [("bad", "retrieval_recall")]
    assert report.meets(0.5)
    assert not report.meets(0.9)
    assert report.results[0].passed
    assert report.usage.total_tokens == 40
