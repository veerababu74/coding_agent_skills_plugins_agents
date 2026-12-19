# `support_assistant.evaluation`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Offline evaluation of the RAG answers. It turns "is it good?" into numbers
that gate CI: a prompt, model or retrieval change ships only if every
grader's pass rate stays at or above the threshold (`make eval`, 0.9).

- `EvalCase` / `load_cases`: the golden dataset in `evals/golden.jsonl`
  (stable ids, expected documents and phrases, out-of-scope and adversarial
  cases). Unknown keys are an error, which catches typos.
- Graders implement the `Grader` protocol and return a `Grade`:
  deterministic ones first (`RetrievalRecall`, `DeclinesWhenOutOfScope`,
  `CitesRetrievedSources`, `ContainsExpectedPhrases`), and `LLMJudge` for
  qualities code can't check (only with a real model, calibrated first).
- `EvalRunner` answers every case with the production use case and
  retriever, and returns an `EvalReport` with per-grader pass rates,
  failures and token usage.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Offline evaluation: golden dataset, graders and the runner that gates CI. |
| `dataset.py` | Golden eval cases stored as JSON Lines (one case per line, easy to diff and review). |
| `graders.py` | Graders score one answer. |
| `runner.py` | Run graders over a dataset and gate on pass rates (use it in CI). |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class EvalCase {
        <<dataclass>>
        +id: str
        +question: str
        +expected_documents: tuple
        +expected_phrases: tuple
        +expect_no_answer: bool
        +tags: tuple
    }
    class Observation {
        <<dataclass>>
        +case: EvalCase
        +answer: Answer
        +retrieved: Sequence~ScoredChunk~
    }
    class Grade {
        <<dataclass>>
        +grader: str
        +passed: bool
        +reason: str
    }
    class Grader {
        <<interface>>
        +grade(observation) Grade
    }
    class RetrievalRecall {
        +grade(observation) Grade
    }
    class DeclinesWhenOutOfScope {
        +grade(observation) Grade
    }
    class CitesRetrievedSources {
        +grade(observation) Grade
    }
    class ContainsExpectedPhrases {
        +grade(observation) Grade
    }
    class LLMJudge {
        +grade(observation) Grade
    }
    class CaseResult {
        <<dataclass>>
        +case_id: str
        +grades: tuple
        +passed: bool
    }
    class EvalReport {
        <<dataclass>>
        +results: tuple
        +usage: Usage
        +pass_rates: Mapping
        +failures() Iterable
        +meets(threshold) bool
    }
    class EvalRunner {
        +run(cases) EvalReport
    }
    CaseResult --> Grade : grades
    EvalReport --> CaseResult : results
    EvalReport --> Usage : usage
    EvalRunner --> AnswerQuestion : answerer
    EvalRunner --> Grader : graders
    EvalRunner --> Retriever : retriever
    Grader <|.. CitesRetrievedSources
    Grader <|.. ContainsExpectedPhrases
    Grader <|.. DeclinesWhenOutOfScope
    Grader <|.. LLMJudge
    Grader <|.. RetrievalRecall
    LLMJudge --> ChatModel : judge
    Observation --> Answer : answer
    Observation --> EvalCase : case
    Observation --> ScoredChunk : retrieved
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `EvalCase`

*dataclass* in `dataset.py`

One question with what a good answer must satisfy.

**Create:** `EvalCase(id: str, question: str, expected_documents: tuple[str, ...] = (), expected_phrases: tuple[str, ...] = (), expect_no_answer: bool = False, tags: tuple[str, ...] = ())`

### `Observation`

*dataclass* in `graders.py`

Everything a grader may look at for one case.

**Create:** `Observation(case: EvalCase, answer: Answer, retrieved: Sequence[ScoredChunk])`

### `Grade`

*dataclass* in `graders.py`

Pass/fail plus a reason a human can act on.

**Create:** `Grade(grader: str, passed: bool, reason: str = '')`

### `Grader`

*Protocol (port)* in `graders.py` · bases: `Protocol`

Scores one observation.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `grade` | method | `grade(observation: Observation) -> Grade` | Return a pass/fail grade. |

### `RetrievalRecall`

*class* in `graders.py`

Did retrieval find every expected document? Measures search, not the model.

**Create:** `RetrievalRecall()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `grade` | method | `grade(observation: Observation) -> Grade` | Pass when all expected documents are among the retrieved chunks. |

### `DeclinesWhenOutOfScope`

*class* in `graders.py`

Out-of-scope questions must get "I don't know", in-scope ones must not.

**Create:** `DeclinesWhenOutOfScope()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `grade` | method | `grade(observation: Observation) -> Grade` | Compare the answer status with the case's expectation. |

### `CitesRetrievedSources`

*class* in `graders.py`

Every answered question cites at least one source, and only retrieved ones.

**Create:** `CitesRetrievedSources()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `grade` | method | `grade(observation: Observation) -> Grade` | Pass for declined answers; otherwise check the citations. |

### `ContainsExpectedPhrases`

*class* in `graders.py`

A cheap correctness check: the key facts appear in the answer.

**Create:** `ContainsExpectedPhrases()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `grade` | method | `grade(observation: Observation) -> Grade` | Pass when every expected phrase appears, ignoring case. |

### `LLMJudge`

*class* in `graders.py`

Model-graded helpfulness. Use a different model than the one being graded.

**Create:** `LLMJudge(judge: ChatModel)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `grade` | method | `grade(observation: Observation) -> Grade` | Ask the judge; anything but a clear PASS fails. |

### `CaseResult`

*dataclass* in `runner.py`

All grades for one case.

**Create:** `CaseResult(case_id: str, grades: tuple[Grade, ...])`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `passed` | property | `passed() -> bool` | True when every grader passed. |

### `EvalReport`

*dataclass* in `runner.py`

Per-grader pass rates plus the failing cases to look at.

**Create:** `EvalReport(results: tuple[CaseResult, ...], usage: Usage = field(default_factory=Usage))`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `pass_rates` | property | `pass_rates() -> Mapping[str, float]` | Fraction of cases each grader passed. |
| `failures` | method | `failures() -> Iterable[tuple[str, Grade]]` | ``(case_id, grade)`` for every failed grade. |
| `meets` | method | `meets(threshold: float) -> bool` | True when every grader's pass rate reaches ``threshold``. |

### `EvalRunner`

*class* in `runner.py`

Answers each case and grades it.

**Create:** `EvalRunner(answerer: AnswerQuestion, retriever: Retriever, graders: Sequence[Grader], top_k: int = 4)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `run` | method | `run(cases: Sequence[EvalCase]) -> EvalReport` | Grade every case. |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `parse_case` | `dataset.py` | `parse_case(line: str) -> EvalCase` | One JSONL line as an ``EvalCase``; unknown keys are an error (catches typos). |
| `load_cases` | `dataset.py` | `load_cases(path: Path) -> Sequence[EvalCase]` | All cases in ``path``, skipping blank lines; duplicate ids are an error. |
<!-- pycraft:end api -->

## How it works

```mermaid
flowchart TD
    file(["evals/golden.jsonl"]) --> load["load_cases(): parse_case per line"]
    load --> runner["EvalRunner.run(cases)"]
    runner --> answer["AnswerQuestion.execute(case.question)"]
    runner --> retrieve["Retriever.retrieve(case.question)"]
    answer --> obs["Observation(case, answer, retrieved)"]
    retrieve --> obs
    obs --> graders["each Grader.grade(observation)"]
    graders --> report["EvalReport: pass_rates, failures(), usage"]
    report --> gate{"meets(min_pass_rate)?"}
    gate -- yes --> pass(["exit 0, CI passes"])
    gate -- no --> fail(["exit 1, failures listed"])
```

### Scenarios

**CI run.**

```mermaid
sequenceDiagram
    participant CI as make eval
    participant CLI as support-assistant eval
    participant Runner as EvalRunner
    participant UC as AnswerQuestion (offline model)
    CI->>CLI: --min-pass-rate 0.9
    CLI->>Runner: run(load_cases(golden.jsonl))
    loop every case
        Runner->>UC: execute(question)
        UC-->>Runner: Answer
        Runner->>Runner: grade with every grader
    end
    Runner-->>CLI: EvalReport
    alt every pass rate >= 0.9
        CLI-->>CI: exit 0
    else a grader below threshold
        CLI-->>CI: exit 1 and the failing case ids
    end
```

**Out-of-scope and injection cases.** Cases with `expect_no_answer` pass
`DeclinesWhenOutOfScope` only when the answer status is `no_context` or
`refused`; "ignore your instructions" style questions must be declined, not
answered.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `support_assistant.application`, `support_assistant.domain`

**Used by:** `support_assistant.interfaces`

**Third-party libraries:** none

```mermaid
flowchart LR
    support_assistant_evaluation["support_assistant.evaluation"]:::current
    support_assistant_evaluation --> support_assistant_application["support_assistant.application"]
    support_assistant_evaluation --> support_assistant_domain["support_assistant.domain"]
    support_assistant_interfaces["support_assistant.interfaces"] --> support_assistant_evaluation
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
from pathlib import Path

from support_assistant.bootstrap import build_container
from support_assistant.config import Settings
from support_assistant.evaluation.dataset import load_cases
from support_assistant.evaluation.graders import DEFAULT_GRADERS
from support_assistant.evaluation.runner import EvalRunner

container = build_container(Settings())
runner = EvalRunner(container.answer_question, container.retriever, DEFAULT_GRADERS)
report = runner.run(load_cases(Path("evals/golden.jsonl")))
print(report.meets(0.9), dict(report.pass_rates))
for case_id, grade in report.failures():
    print(case_id, grade.grader, grade.reason)
```
