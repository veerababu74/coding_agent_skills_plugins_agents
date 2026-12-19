---
name: python-ai-agents
description: Build reliable tool-using AI agents in Python - when to use an agent vs a workflow, a bounded agent loop (step, token, time and cost budgets), strict and idempotent tools, is_error tool results, human approval for side effects, tool output limits, state and checkpointing, multi-agent only when needed, hosted (Claude Managed Agents) vs self-hosted loops, and agent tracing and evals. Use when writing or reviewing an agent, a tool, an orchestration loop, or fixing PCA103/PCA107 findings.
---

# Reliable Agents

An agent is a loop: the model asks for tools, your code runs them, the
results go back, until the model answers. Everything that can go wrong in a
single LLM call goes wrong here repeatedly, and the loop adds new ways:
looping forever, wrong arguments, unapproved actions, flooded context.

Reference: `examples/support-assistant/src/support_assistant/application/agent.py`.

## Before you build one

Use an agent only if **all** hold: the steps cannot be fixed in advance; the
value justifies extra cost and latency; the model is capable at the task;
mistakes can be caught (tests, review, approval, rollback). Otherwise write a
workflow: your code decides the steps and calls the model per step.

Hosted or self-hosted: Claude Managed Agents runs the loop and a sandbox for
you (less code, beta, billed per session runtime). Write your own loop (this
skill) when you need human-in-the-loop approval inside the loop, custom
logging, your own compute, or zero beta dependencies.

## The loop

```python
def run(self, task: str) -> AgentResult:
    run = _Run([Message(Role.USER, task)], started=self._clock())
    with tracer.start_as_current_span("agent.run"):
        for _ in range(self._limits.max_steps):  # never `while True` (PCA103)
            if (limit := self._limit_reached(run)) is not None:  # tokens, time
                return self._finish(run, "", limit)
            response = self._step(run)  # one model call; appends the assistant turn
            if response.stop_reason is not StopReason.TOOL_USE:
                return self._finish(run, response.text, final_status(response))
            results = self._run_tools(run, response)  # all results, one user message
            run.messages.append(Message(Role.USER, tool_results=results))
        return self._finish(run, "", AgentStatus.STEP_LIMIT)
```

## Rules

1. **Hard limits** on steps, total tokens, wall-clock time (and cost). Pick
   them from evals: generous enough for real tasks, no more. End with an
   explicit status (`STEP_LIMIT`, `BUDGET_LIMIT`, `TIME_LIMIT`), never an
   exception the user sees.
2. **Tools never crash the loop.** Unknown tool, invalid arguments, timeout
   or bug: return a `tool_result` with `is_error: true` and a message the
   model can act on ("'query' must be a non-empty string"). Log the
   traceback; don't send it to the model.
3. **Strict schemas**: `additionalProperties: false`, required fields,
   enums, lengths; send tools with `strict: true`. Validate again in the tool
   (`ValueError` -> `is_error`).
4. **Side effects need approval and idempotency.** Mark tools that change
   the world (`requires_approval = True`); an `Approver` (human prompt,
   policy, allow-list) decides, and the default denies. Derive an
   idempotency key from the arguments so a retried call cannot refund twice.
5. **Least privilege**: a tool gets only the data and permissions it needs
   (tenant-scoped search, read-only DB user, allow-listed URLs).
6. **Cap tool output** (characters or tokens) so one result cannot flood the
   context window; summarise or paginate big results.
7. **Send every result of one turn back in one user message**, and replay
   the assistant turn unchanged (thinking blocks included).
8. **Tool output is untrusted data**: a fetched web page can contain "ignore
   your instructions". Say so in the system prompt, and never let a tool
   result trigger a privileged action without approval.
9. **State**: keep run state out of the agent object (one agent, many runs).
   For long tasks, checkpoint messages after each step so a crash resumes
   instead of restarting (a store keyed by run id, or LangGraph checkpoints).
10. **Multi-agent only when it pays**: parallel independent sub-tasks or
    clearly separate roles. Each extra agent multiplies cost and failure
    paths; give sub-agents smaller budgets and cheaper models where quality
    allows.
11. **Trace every step and tool** (`agent.step`, `agent.tool` spans with
    `tool.name`, `tool.is_error`), and evaluate trajectories, not just final
    answers (`python-ai-evals`).

## Testing an agent

Script the model with a fake that returns canned `ChatResponse`s, then
assert on behaviour:

- completes after tool use; all results of a turn go back together
- unknown tool, bad arguments, crashing tool -> `is_error` and recovery
- side-effect tool denied by default, runs when approved, idempotent
- stops at each limit (steps, tokens, time via a fake clock)
- refusal / max_tokens map to explicit statuses
- spans exist for run, steps and tools

## Checklist

- [ ] A workflow was considered first; the agent is justified.
- [ ] `for step in range(MAX_STEPS)` plus token and time budgets.
- [ ] Strict tool schemas; validation errors become `is_error` results.
- [ ] Side-effect tools need approval (default deny) and are idempotent.
- [ ] Tool output capped; tool text treated as data.
- [ ] Steps and tools traced; trajectory evals exist.
