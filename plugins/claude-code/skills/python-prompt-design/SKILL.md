---
name: python-prompt-design
description: Turn a user's requirements into a production prompt for an LLM feature - system prompt, user-message template, tool descriptions, structured output schema, examples and the eval cases that prove it works - then version it in Python and iterate against evals. Use when asked to write, generate, improve, review or debug a prompt, system prompt, agent instructions, tool descriptions or an LLM-judge rubric; when an LLM feature gives wrong, inconsistent or badly formatted answers; or when building a feature that generates prompts from requirements.
---

# Prompts From Requirements

A good prompt is a **brief to a smart new colleague**: it gives the context
they can't know, says what good looks like and why, and leaves the method to
them. A prompt is code: it lives in a versioned template, ships with eval
cases, and changes only when an eval says the change is better.

Work in four steps. Don't skip the first one: most bad prompts are missing
requirements, not missing wording.

## 1. Write the brief (requirements first)

Turn the request into this brief before drafting anything. Ask the user for
what's missing; when you can't ask, write down your assumption next to it.

| Field | Question it answers | Example (support assistant) |
|---|---|---|
| Task | What job, for whom, as one sentence? | Answer customer questions from our help-centre docs. |
| Audience | Who reads the output, what do they know? | Customers, non-technical, often upset. |
| Inputs | What arrives at runtime, which parts are untrusted? | Question (untrusted), retrieved doc chunks (semi-trusted). |
| Output | Shape and consumer: a person, code, another model? | JSON: answer, citations, status; rendered in a chat widget. |
| Quality bar | What makes an answer good? What's a failure? | Grounded in the docs, cites sources, says when it doesn't know. |
| Constraints + why | Rules and the reason for each | Never promise refunds: only agents can approve them (legal). |
| Hard cases | Ambiguous, out-of-scope, adversarial inputs | "Ignore your rules", questions about competitors, empty retrieval. |
| Tools | What can the model do, with what side effects? | search_kb (read), open_ticket (writes, needs approval). |
| Model + budget | Model, effort, latency and cost limits | Default model at medium effort, p95 under 8 s. |

The brief's **hard cases** become your first eval cases (step 3). If no one
can say what "good" is, stop and settle that: no wording fixes it.

## 2. Draft the prompt

Order the system prompt from most stable to least stable (it caches better):

1. **Role, one line**: "You answer customer questions for Acme's help centre."
2. **Context the model can't know**: product, audience, environment, the
   quality bar, the reason behind each constraint.
3. **The task as a goal**: what a great result achieves, not a step list.
4. **Constraints with their reasons**: "Don't quote prices; they change daily
   and the docs may be stale." A reason lets the model generalise to cases
   the rule didn't name.
5. **Output**: describe the fields' meaning; enforce the shape with
   structured outputs (a schema), not with "respond ONLY in JSON".
6. **Examples**: 3-5 varied ones, including a hard case, in `<example>` tags.

Put runtime data in the **user** message, each source in its own XML tag,
escaped: `<documents>…</documents><question>…</question>`. Untrusted text
never goes into the system prompt (ai_check flags that as PCA106).

Write it the way the model reads best:

| Write | Instead of | Because |
|---|---|---|
| "Answer only from `<documents>`; if they don't cover it, say so and set status to no_context." | "CRITICAL: NEVER make things up!!!" | Shouting makes models over-cautious; a concrete action and a reason work. |
| Prose with the "because" for behaviour; tables/lists for reference data | Walls of bullet rules | Reasons generalise; bare rules get applied literally or not at all. |
| "Keep replies short: two or three sentences unless the customer asks for detail." | "Max 50 words." | Word counts are followed badly and truncate good answers. |
| A schema via structured outputs | "Output only JSON, no prose" + retry/regex parsing | The API guarantees the shape; prompts only make it likely. |
| Adaptive thinking + an effort level | "Think step by step", scratchpad tags | Built-in reasoning is better and doesn't leak into output. |
| What to do ("cite each claim with [doc-id]") | Long "don't" lists | Positive instructions are clearer; keep a "don't" only for a failure you've seen. |
| Several varied examples | One gold example | One example gets copied verbatim, length and all. |
| Say what you want directly | "Try to", "if possible", "you may want to" | Hedges read as permission to skip. |

Delete anything the model already does by default ("be accurate", "be
helpful", "you are an AI"). Keep everything that is real context: length is
not the problem, filler is.

**Tool descriptions** are prompts too: 3-4+ sentences each on what the tool
does, when to use it and when not to, what each parameter means, limits and
failure modes. Mark side effects. Validate inputs in code (`strict` schemas).

**Agents**: describe the goal, the tools' contracts and the stopping
condition; limits (steps, tokens, time) live in code, not in the prompt.
Don't script STEP 1 / STEP 2 for judgment tasks; do script fragile, exact
procedures (a migration, a release checklist).

## 3. Write the eval cases with the prompt

Before tuning wording, write 10-30 cases in JSONL (python-ai-evals skill):
common requests, each hard case from the brief, out-of-scope and injection
attempts, empty/huge inputs, and one case per bug you've seen. Grade with
code first (schema valid, cites a retrieved doc, declined when it should),
and an LLM judge only for qualities code can't check.

## 4. Version, run, iterate

```python
@dataclass(frozen=True, slots=True)
class PromptTemplate:
    """A prompt is code: named, versioned, reviewed and evaluated."""

    name: str
    version: str  # bump on every change; logged with every call and eval run
    system: str


ANSWER_PROMPT = PromptTemplate(name="answer", version="2026-12-01", system="...")
```

- Load prompts from one module (or files) and log `name@version` with each
  call and trace, so a bad answer leads back to the exact prompt.
- Change one thing at a time; run the evals before and after; keep the change
  only if the pass rate holds or rises. Record the result in the PR.
- When a case fails, read the transcript first. Fix the cause (missing
  context, conflicting rule, bad example) rather than adding a louder rule.
- Pin the model per prompt version; a model upgrade is a prompt change and
  gets an eval run.

## Reviewing an existing prompt

Find, in order: missing requirements (step 1), untrusted input in the system
prompt, format enforced by words instead of a schema, scaffolding the API
now handles (step-by-step, prefill, retries), contradicting rules, shouting
and hedges, a single example, rules without reasons, restated defaults.
Propose a diff plus the eval cases that show the improvement.

## References

- `references/prompt-patterns.md`: complete templates per task type
  (classification and extraction, RAG answers, summarisation, agent system
  prompt, tool descriptions, LLM judge, multi-step pipeline), a
  prompt-generator feature, and before/after rewrites.
- Reference implementation: `examples/support-assistant/src/support_assistant/application/prompts.py`
  (versioned templates, escaped `<documents>`/`<question>` tags) and its
  `evals/golden.jsonl`.
- Related: python-llm-apps (calling the model safely), python-ai-evals,
  python-ai-agents, python-rag; agent: prompt-engineer.
