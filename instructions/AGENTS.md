# Engineering Standards: Python

These rules apply to every Python change in this repository. Goal: code any
developer can understand quickly, change safely, and scale without rewrites.
**Clarity over cleverness. Simple over pattern-heavy.**

## Workflow
1. Read surrounding code and `pyproject.toml` first; match existing conventions.
2. For non-trivial work, state the design in a few lines before coding:
   responsibilities, layer of each, Protocols between them, pattern (if any) and why.
3. Write code + tests together.
4. Before finishing, run and fix: `ruff format . && ruff check --fix . && mypy . && pytest -q`,
   `python tools/design_check.py src` and `python tools/security_check.py src`
   (prefix with `uv run` if the project uses uv).
5. Summarise what changed, design decisions, and anything not done.

## Architecture
- `src/` layout; layers `domain` (pure rules, no I/O) <- `application` (use cases)
  <- `infrastructure` (DB/HTTP/files adapters) and `interfaces` (CLI/API).
  Dependencies point inward only. Domain imports no frameworks.
- Abstractions are `typing.Protocol`s in `domain/ports.py`; injected via `__init__`.
- All concrete wiring happens in one composition root (`bootstrap.py`).
- Split large systems by feature first, then by layer.

## Every class and function (the core rule)
Before writing one, answer: (1) its single responsibility, in one sentence without "and";
(2) its layer; (3) what it needs from outside, which it receives as a Protocol via `__init__`;
(4) the **next likely variant** (that's the extension point: a Protocol + registry so the variant
is a new class, not an edit); (5) its kind: value object, entity, port, use case, adapter or
strategy; (6) an intent-revealing name. No realistic next variant means no abstraction (YAGNI).
After writing, the next feature must be an *addition* (new class + one registry/wiring line),
not an edit of working code. Guide: `class-function-design.md` in the python-production-code
skill. Enforced by `design_check.py` (codes PCD1xx-7xx) after every edit and in CI; silence a
finding only with `# design: ignore[PCDxxx] <reason>`.

## SOLID
- **SRP**: one reason to change per class/function; functions <= ~30 lines,
  <= 5 params (else a parameter dataclass), no boolean flag params; modules <= ~300 lines.
- **OCP**: extend via new classes (Strategy + registry), not growing `if/elif` on kinds.
- **LSP**: overrides keep the parent contract; never raise `NotImplementedError` for inherited behaviour.
- **ISP**: small role-based Protocols (`OrderReader`, `OrderWriter`).
- **DIP**: business logic never constructs DB/HTTP clients, reads env vars, or calls `datetime.now()`;
  it receives them.

## Design patterns
Use one only when it solves a problem you can name: Strategy, Factory/Registry,
Repository, Unit of Work, Adapter (wrap vendor SDKs), Decorator (retry/cache/log),
Observer/domain events, Builder, Facade, Command. Prefer composition over
inheritance (max 2 levels). No Singletons, no Service Locator.

## Code style
- Intent-revealing names; booleans as questions (`is_valid`). No abbreviations.
- Full type hints, `mypy --strict` clean; no `Any` without a comment.
- `@dataclass(frozen=True, slots=True)` for value objects, `Enum` for fixed sets,
  `Decimal` for money, timezone-aware `datetime`, `NewType` for IDs.
- Google-style docstrings on public API explaining *why* and the contract.
- Guard clauses; nesting <= 3; cyclomatic complexity <= 10; no magic numbers.
- No mutable defaults, global mutable state, import-time side effects,
  commented-out code, or `utils.py` grab-bags.

## Errors, logging, config
- One `AppError` root; specific subclasses; `raise ... from exc`; catch narrowly;
  never bare `except`. Adapters translate vendor errors; interfaces map errors to HTTP/exit codes.
- `logging.getLogger(__name__)`, never `print`; never log secrets or personal data.
- Typed settings from environment, loaded once; no hard-coded secrets/URLs/paths.
- Timeouts on all external calls; bounded retries only for idempotent operations.

## REST APIs (FastAPI / Flask / Django REST Framework)
- Endpoints are thin adapters: validate input schema -> call one application service -> map to an
  output schema. No business rules, queries or transactions in routes, views or serializers.
- `/v1/<plural-nouns>/{id}`; correct methods and status codes (201 + `Location`, 204, 404, 409, 422).
- Separate input/output schemas; reject unknown fields; never return ORM objects; money as decimal
  strings; timestamps ISO-8601 UTC.
- Errors: map domain errors in ONE place to `application/problem+json` (RFC 9457) with `request_id`;
  generic 500 for unexpected errors.
- Paginate every collection with a capped `limit`; authenticate non-public routes; check
  object-level authorisation on every id; `Idempotency-Key` on create-payment/order POSTs.
- App factory `create_app(...)`; dependencies injected (`Annotated[..., Depends()]`, app extensions,
  Django services/selectors). In FastAPI, `async def` only when all awaited I/O is async.
- Document every endpoint (summary, description, error responses, examples) and test it through the
  framework's test client.

## Logging
- Configure once in the entry point (`logging_config.configure_logging`); JSON in production.
- `getLogger(__name__)`; constant messages with data in `extra`; no f-strings in log calls; no `print`.
- Bind `request_id` via middleware with `log_context`; one access log line per request.
- Log each exception once with `logger.exception` where handled; 4xx are not ERROR.
- Never log secrets, tokens or personal data.

## Comments and docstrings
- Google-style docstrings on all public modules, classes, functions and endpoints: purpose,
  Args/Returns/Raises.
- Comments explain *why* (rules, decisions, workarounds with links), never restate code.
- No commented-out code; `TODO(TICKET-123)` only; every `noqa` / `type: ignore` has a reason.

## Testing
- pytest; most tests are fast unit tests of domain/application using in-memory **fakes**
  (not mocks of our own code, no `patch` of internal modules).
- Integration tests for each adapter against real infrastructure.
- One behaviour per test, AAA layout, `test_<unit>_<behaviour>_<condition>` names.
- Every bug fix starts with a failing test. Coverage floor 85%.
- New or changed modules ship with tests in the same change, even when not asked (the stop gate
  checks).
- Contract tests for every Protocol with several implementations; hypothesis for invariants.
- API tests cover 401/404/422 and the problem+json error body, not only the happy path.

## Dependencies (latest versions, never from memory)
- Before adding or upgrading a library, look up its current release:
  `python3 <hooks-dir>/dependency_check.py --latest <pkg>` or `uv add <pkg>`. Never type a
  version number you remember; training data is out of date.
- Declare floors (`name>=X.Y`), commit `uv.lock`; read the migration guide for major upgrades.
- No known-vulnerable versions: `dependency_check.py` and `pip-audit` must be clean.
- Use the library's current API (e.g. Pydantic v2, SQLAlchemy 2.x, FastAPI `lifespan`).

## Security
- Validate all input at the edge with typed schemas (`extra="forbid"`, limits).
- Authorize every object access (query scoped to the caller); explicit input/output fields.
- Bound SQL parameters; no `shell=True`, `eval`, `pickle`/`yaml.load` on untrusted data.
- Passwords: argon2/bcrypt. Tokens: `secrets`. Compare secrets with `hmac.compare_digest`.
- JWT: verify signature, pin algorithms, check exp/aud/iss.
- Secrets from env/secret manager only; never in code or logs. Errors to clients leak nothing.
- CORS explicit origins; Django `DEBUG=False`, explicit `ALLOWED_HOSTS`, CSRF on.
- Enforced by `security_check.py` (PCS codes) and ruff `S` rules on every edit.

## AI / LLM features (RAG, agents)
- Simplest tier first: single call -> workflow -> agent (only when the steps can't be fixed).
- Business code calls a `ChatModel` Protocol; the SDK (official `anthropic` for Claude) lives
  in one adapter. Model ids, timeouts, effort and prices come from config.
- Explicit `timeout`; the SDK retries (`max_retries`); no hand-written retry loops.
- Check `stop_reason` before content; read blocks by `type`; structured outputs, not `json.loads`.
- Constant system prompt; user input and retrieved text escaped inside tags in user messages.
- Failure layers: SDK retries -> circuit breaker -> fallback chain -> visible degradation;
  transient errors fall back, permanent ones raise. Claude: server-side refusal fallback on.
- Agents: step/token/time budgets, `is_error` tool results, approval + idempotency for side
  effects, capped tool output. RAG: hybrid search, relevance floor, tenant filter, "I don't
  know" without a model call, validated citations.
- Trace every model call, retrieval and agent step (OpenTelemetry); metrics for latency,
  tokens, cost, refusals and fallbacks; prompts and answers not recorded by default.
- Prompts are versioned; change prompts or models only with a passing eval run.
- Enforced by `ai_check.py` (PCA codes) on every edit. Reference: `examples/support-assistant`.

## Prompts
- Start from a brief: task, audience, inputs (untrusted ones marked), output, quality bar,
  constraints with reasons, hard cases. Write the eval cases with the prompt.
- Role line, context the model can't know, the goal, constraints with their "because", 3-5
  varied examples; runtime data escaped in XML tags in the user message.
- Shape via structured outputs, reasoning via adaptive thinking/effort; no shouting, hedges,
  word caps or restated defaults. Versioned `PromptTemplate`; change only with an eval run.

## Module documentation
- Every package with public code gets `docs/modules/<package>.md`; applications get
  `docs/architecture.md`. Run `module_docs.py outline` after code changes (it refreshes the
  generated API tables, class diagram and dependency graph and never touches your text).
- Write the Overview, How it works (flowchart), a sequence diagram per scenario (happy path,
  invalid input, dependency failures, retries/fallbacks, limits), state diagrams for
  lifecycles, and runnable Examples. Enforced by `module_docs.py check` (PDC codes) at stop.

## Data layer (SQLAlchemy 2.x)
- Typed models only: `Mapped[...]` + `mapped_column()`, `class Base(DeclarativeBase)` with a
  naming convention; `Mapped[X | None]` is the only way to say nullable.
- Money is `Numeric` + `Decimal`; datetimes are timezone-aware UTC; constraints, foreign keys
  (`ondelete`) and indexes live in the database too.
- Relationships `lazy="raise"`, eager loading chosen per query (`selectinload`); `select()` API,
  never `session.query()`; keyset pagination for large tables.
- One engine per process (composition root), one session per unit of work
  (`with sessions.begin()`); repositories map rows to domain objects and wrap `SQLAlchemyError`.
- Alembic owns the schema (no `create_all` outside tests); read every autogenerated script; a
  drift test (`alembic check`) in CI; expand/contract for live tables.
- Enforced by `framework_check.py` (PCF1xx). Reference: `examples/order-pricing` (`infrastructure/sql/`).

## Pydantic v2
- Pydantic at the edges (API schemas, settings, messages, LLM output); domain objects mapped in
  one function. `model_config = ConfigDict(...)`, `extra="forbid"` on input, `frozen=True`.
- Constraints in types (`Field`, `Annotated` reusable types, `AwareDatetime`, `Decimal`);
  `field_validator` / `model_validator`; `model_validate_json`, `model_dump(mode="json")`.
- Settings from `pydantic_settings.BaseSettings`, built once, `SecretStr` for secrets.
- No v1 APIs (`class Config`, `@validator`, `parse_obj`, `.dict()`, `orm_mode`): PCF2xx.

## Agent frameworks (LangChain, LangGraph, Google ADK)
- A framework is an adapter behind a port; use cases never import it (import contract).
- One Pydantic schema for structured output; model output validated at the adapter boundary;
  framework errors wrapped once into a domain error so the use case can fall back.
- LangChain 1.x: `init_chat_model` with timeouts, `create_agent` with middleware:
  `ModelCallLimitMiddleware`, `ModelRetryMiddleware(on_failure="error")`, fallback model, PII
  redaction, human approval for side effects. No `LLMChain`, `AgentExecutor`,
  `create_react_agent`, `langchain.memory`.
- LangGraph 1.x: JSON-safe `TypedDict` state, `RetryPolicy` for transient errors, a checkpointer
  and `thread_id` for anything resumable, `interrupt` + `Command(resume=...)` for people.
- ADK 2.x: `output_schema` + `output_key` (read session state), `retry_config`, `timeout`,
  `RunConfig(max_llm_calls=...)`, `Workflow` instead of Sequential/Parallel/Loop agents,
  durable session service in production.
- Test every adapter offline with fake models through the real framework code. Enforced by
  `framework_check.py` (PCF3xx, PCF4xx). Reference: `examples/agent-frameworks`.

## Async and concurrency
- Async only for concurrent I/O (HTTP, DB, LLM calls); plain sync code otherwise. One style per
  call path; `asyncio.run(main())` once at the entry point or let the framework own the loop.
- No blocking calls in `async def` (`time.sleep`, `requests`, `subprocess.run`, sync DB
  drivers): async clients or `await asyncio.to_thread(...)` (PCF501).
- Concurrent work in `async with asyncio.TaskGroup()`; never drop the task from
  `create_task` (PCF502). Bound fan-out with `asyncio.Semaphore` or a sized `asyncio.Queue`.
- A deadline on every network await (`asyncio.timeout`, client timeouts, `timeout=` on
  `requests`, PCF505). `CancelledError` is always re-raised; cleanup in `finally` (PCF503).
- `get_running_loop()` inside coroutines, never `get_event_loop()` (PCF504). Shared clients
  and engines created in the lifespan; one `AsyncSession` per task.
- Test timeouts, cancellation and failure paths. Enforced by `framework_check.py` (PCF5xx).

## Fixing existing code
Code that isn't written properly is fixed with the `python-fix` workflow: run
`quality_report.py`, add characterisation tests, fix in order security -> dependencies ->
tests -> missing tests -> AI -> frameworks -> design -> types -> style -> docs, re-run until green, report
before/after.

## Skills and agents
Detailed guidance lives in the skills `python-production-code` (references on SOLID,
patterns, architecture, testing), `python-rest-api` (FastAPI, Flask and Django guides),
`python-logging`, `python-docs-comments`, `python-testing`, `python-security`,
`python-dependencies`, `python-code-review`, `python-refactor`, `python-fix`,
`python-scaffold`, and for AI features `python-llm-apps`, `python-rag`, `python-ai-agents`,
`python-ai-observability`, `python-ai-evals` and `python-prompt-design`, for frameworks
`python-sqlalchemy`, `python-pydantic`, `python-langchain-langgraph` and `python-google-adk`,
for concurrency `python-async`, and for documentation `python-module-docs`. Load the relevant one for any substantial task.

Sub-agents (where supported): `python-architect` and `api-designer` (design first),
`test-engineer`, `docs-writer`, `debugger`, `quality-fixer` (fixes existing code end to
end), `ai-architect` (LLM/RAG/agent design and review), `eval-engineer` (AI evals) and
`prompt-engineer` (prompts from requirements), `data-architect` (SQLAlchemy models,
queries and migrations), and
the reviewers `python-reviewer`, `api-reviewer` and `security-auditor`.
