---
name: python-llm-apps
description: Build production-grade LLM features in Python - Claude/Anthropic SDK (or any provider) behind a ChatModel port, config-driven models, timeouts and SDK retries, fallback chains, circuit breakers, graceful degradation, server-side refusal fallbacks, stop_reason handling, structured outputs, versioned prompts, prompt-injection defence, token and cost budgets, and choosing between the raw SDK and AI frameworks (LangChain, LangGraph, Google ADK, LlamaIndex, Pydantic AI, DSPy). Use when adding or changing any code that calls an LLM, choosing an AI framework, or fixing ai_check findings (PCA codes).
---

# Production LLM Features

LLM calls fail in more ways than normal APIs: they are slow, rate limited,
sometimes down, sometimes refuse, sometimes stop mid-sentence, and their text
is untrusted. Design for that from the first line. The hooks check the
mechanical rules after every edit (`ai_check`, PCA codes).

Working reference: `examples/support-assistant` (RAG + agent, tested offline
against the real Anthropic SDK with a mock transport).

## 1. Pick the simplest tier that works

| Need | Tier | Shape |
|---|---|---|
| Classify, extract, summarise, answer | **Single call** | one request, structured output |
| Fixed multi-step pipeline | **Workflow** | your code calls the model per step |
| Steps unknown in advance | **Agent** | model picks tools in a bounded loop (`python-ai-agents`) |

An agent costs more, is slower and fails in more ways. Use one only when a
workflow cannot express the task.

## 2. Architecture: one port, stacked decorators

```
application  ->  ChatModel (Protocol in domain/ports.py)
                     ^
infrastructure:  FallbackChatModel        next model when one is unavailable
                   CircuitBreakerChatModel  stop calling a model that keeps failing
                     InstrumentedChatModel  span + latency/tokens/cost metrics
                       AnthropicChatModel   SDK call, error mapping, stop_reason
```

Business code sees only `ChatModel.complete(ChatRequest) -> ChatResponse`.
A new provider is one adapter class plus one line in the composition root's
provider registry. Import-linter enforces that `domain`/`application` never
import the SDK.

## 3. The rules

1. **Model ids, timeouts, effort and prices live in config** (PCA102). The
   fallback chain is a list in settings, not `if model == ...` code.
2. **Always an explicit timeout; let the SDK retry** (PCA101, PCA107).
   `anthropic.Anthropic(timeout=60.0, max_retries=2)` retries 408/409/429/5xx
   and connection errors with backoff. Never wrap it in your own retry loop:
   3 x 3 attempts is how one slow minute becomes nine paid calls.
3. **Check `stop_reason` before reading content; read blocks by `type`**
   (PCA105). `content[0]` may be a thinking or tool_use block, or absent.
   Handle `refusal`, `max_tokens` (truncated), `tool_use`, `end_turn`.
4. **Structured output, not `json.loads(text)`** (PCA104): see below.
5. **The system prompt is constant and trusted** (PCA106). User input and
   retrieved documents go in user messages, escaped, inside tags
   (`<question>`, `<documents>`), and the prompt says tag content is data.
6. **Map errors to two domain types**: `LLMUnavailableError` (transient: try
   the next model) and `LLMRequestError` (permanent: bad request or key; a
   fallback would fail the same way, so raise).
7. **Replay the model's own content blocks unchanged** on the next turn of a
   conversation (thinking blocks must round-trip). Keep them opaque in the
   domain message (`provider_state`).
8. **Prompts are versioned code**: name + version on every span; change only
   with an eval run (`python-ai-evals`).
9. **Budgets everywhere**: `max_tokens` per call, token/cost/step/time limits
   per task, cost metrics per model (`python-ai-observability`).
10. **Privacy**: never log prompts or answers by default; traces record
    metadata only unless explicitly switched to content mode.

## 4. Failure will happen: layered defences

| Failure | Defence | Where |
|---|---|---|
| Blip, 429, 5xx, timeout | SDK retries with backoff | client `max_retries` |
| Model keeps failing | circuit breaker opens, skips it for N seconds | `CircuitBreakerChatModel` |
| Model down / overloaded | next model in the chain | `FallbackChatModel` |
| Model refuses (Claude) | server-side refusal fallback | `fallbacks="default"` |
| Every model down | degrade: cached answer, extractive passages, or a clear "try later" | use case |
| Bad key / bad request | fail fast, alert; no fallback | `LLMRequestError` -> 502 |
| Truncated output | status `TRUNCATED`, raise `max_tokens` or stream | `stop_reason` |
| Runaway agent | step/token/time budgets | `python-ai-agents` |
| Hallucination | retrieval + citations + "I don't know" | `python-rag` |

Server-side refusal fallback is on by default for Claude Opus 5.5 in the
reference adapter: the request goes to `client.beta.messages.create(...,
betas=["server-side-fallback-2026-07-01"], fallbacks="default")`, and a
`fallback_message` entry in `response.usage.iterations` tells you which
model served it. Turn it off in config if you don't want it.

## 5. Claude defaults (official `anthropic` SDK)

```python
import anthropic

client = anthropic.Anthropic(timeout=60.0, max_retries=2)  # one per process
response = client.messages.create(
    model=settings.model,  # "claude-opus-5-5" in config.py
    max_tokens=1024,
    system=SYSTEM_PROMPT,
    messages=[{"role": "user", "content": user_message}],
)
if response.stop_reason == "refusal":
    ...
text = "".join(block.text for block in response.content if block.type == "text")
```

- Default model `claude-opus-5-5`; thinking is adaptive (omit `thinking`);
  tune depth and cost with `output_config={"effort": "low" | ... | "max"}`.
- Stream long outputs: `with client.messages.stream(...) as stream:` then
  `stream.get_final_message()`; long non-streamed calls hit timeouts.
- Forced `tool_choice` is rejected on Opus 5.5: use `auto` + `strict: True`.
- Credentials: `ant auth login` (or set `ANTHROPIC_API_KEY`); never in code.
- For anything not shown here, use the `claude-api` skill; don't guess SDK APIs.

Structured output, validated against a Pydantic model:

```python
from pydantic import BaseModel


class Ticket(BaseModel):
    category: str
    urgent: bool


response = client.messages.parse(
    model=settings.model,
    max_tokens=512,
    messages=[{"role": "user", "content": text}],
    output_format=Ticket,
)
ticket = response.parsed_output  # a Ticket instance
```

## 6. AI frameworks: when and how

Start with the raw SDK behind your port: least magic, easiest to debug and
trace. Add a framework when it removes real work you would otherwise build:

| Framework | Worth it for |
|---|---|
| LangChain `create_agent` | tool-calling agents with ready-made middleware (limits, retries, fallbacks, PII, approvals): `python-langchain-langgraph` skill |
| LangGraph | durable, resumable multi-step agent graphs with checkpoints: `python-langchain-langgraph` skill |
| Google ADK | Gemini-first agents, `Workflow` graphs, managed sessions: `python-google-adk` skill |
| LlamaIndex / Haystack | many document loaders and index types for RAG |
| Pydantic AI | typed agents and tool schemas from Python types |
| DSPy | optimising prompts against a metric |
| LiteLLM | one interface over many providers (still wrap it in your port) |

Rules: keep framework types out of `domain` and `application` (wrap them in
an adapter that implements your port); pin and update versions
(`dependency_check.py --latest <pkg>`); check the framework's current docs
before writing its API (they change fast); keep your own evals and
telemetry, which outlive any framework.

## Checklist

- [ ] Calls go through a port; SDK imports only in `infrastructure`.
- [ ] Model ids and timeouts in config; one client per process.
- [ ] `stop_reason` checked; blocks read by type; structured outputs.
- [ ] Transient vs permanent errors; fallback chain + breaker + degradation.
- [ ] Constant system prompt; user/retrieved text escaped in user messages.
- [ ] Prompt versioned; evals pass; spans and cost metrics emitted.
- [ ] `ai_check` clean (PCA101-PCA107).

Recipes with tested code: [references/resilience-recipes.md](references/resilience-recipes.md).
