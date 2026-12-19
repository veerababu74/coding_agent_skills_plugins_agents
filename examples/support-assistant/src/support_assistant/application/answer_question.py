"""Use case: answer a question from the knowledge base, with citations (RAG).

Failure handling, in order:

1. Nothing relevant retrieved  -> say "I don't know" without calling the model.
2. Model says it isn't in the documents -> the same honest "I don't know".
3. Model refuses (safety)      -> a polite refusal, status ``REFUSED``.
4. Every model is unavailable  -> degrade: return the best passages, status ``DEGRADED``.
5. Output hit ``max_tokens``   -> return it, marked ``TRUNCATED``.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass

from opentelemetry import trace

from support_assistant.application.prompts import (
    ANSWER_PROMPT,
    NOT_IN_DOCUMENTS,
    PromptTemplate,
    render_question,
)
from support_assistant.domain.errors import LLMUnavailableError
from support_assistant.domain.models import (
    Answer,
    AnswerStatus,
    ChatRequest,
    ChatResponse,
    Citation,
    Message,
    Role,
    ScoredChunk,
    StopReason,
)
from support_assistant.domain.ports import ChatModel, Retriever

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

NO_CONTEXT_TEXT = (
    "I couldn't find this in our help center, so I don't want to guess. "
    "A support agent can help you with it."
)
REFUSED_TEXT = "Sorry, I can't help with that request."
DEGRADED_TEXT = "Our assistant is busy right now. These help-center passages look relevant:"
CITATION = re.compile(r"\[(\d+)\]")
SNIPPET_CHARS = 240


@dataclass(frozen=True, slots=True)
class AnswerConfig:
    """Tuning knobs, set from ``Settings`` in the composition root."""

    top_k: int = 4
    max_tokens: int = 1024
    max_question_chars: int = 2000
    prompt: PromptTemplate = ANSWER_PROMPT


class AnswerQuestion:
    """Retrieve, then generate a grounded answer with citations."""

    def __init__(
        self, retriever: Retriever, model: ChatModel, config: AnswerConfig | None = None
    ) -> None:
        """Inject the ports; the composition root picks the adapters."""
        self._retriever = retriever
        self._model = model
        self._config = config or AnswerConfig()

    def execute(self, question: str, tenant: str = "public") -> Answer:
        """Answer ``question`` using only ``tenant``'s documents."""
        question = self._validate(question)
        with tracer.start_as_current_span("rag.answer") as span:
            span.set_attribute("prompt.name", self._config.prompt.name)
            span.set_attribute("prompt.version", self._config.prompt.version)
            chunks = self._retrieve(question, tenant)
            if not chunks:
                span.set_attribute("rag.status", AnswerStatus.NO_CONTEXT)
                return Answer(NO_CONTEXT_TEXT, AnswerStatus.NO_CONTEXT)
            answer = self._generate(question, chunks)
            span.set_attribute("rag.status", answer.status)
            return answer

    def _validate(self, question: str) -> str:
        cleaned = question.strip()
        if not cleaned:
            raise ValueError("question must not be empty")
        if len(cleaned) > self._config.max_question_chars:
            raise ValueError(f"question is longer than {self._config.max_question_chars} chars")
        return cleaned

    def _retrieve(self, question: str, tenant: str) -> list[ScoredChunk]:
        with tracer.start_as_current_span("rag.retrieve") as span:
            chunks = self._retriever.retrieve(question, self._config.top_k, tenant)
            span.set_attribute("rag.chunks", len(chunks))
            span.set_attribute("rag.chunk_ids", [c.chunk.id for c in chunks])
            return chunks

    def _generate(self, question: str, chunks: Sequence[ScoredChunk]) -> Answer:
        request = ChatRequest(
            system=self._config.prompt.system,
            messages=(Message(Role.USER, render_question(question, chunks)),),
            max_tokens=self._config.max_tokens,
        )
        try:
            response = self._model.complete(request)
        except LLMUnavailableError:
            logger.warning("all models unavailable, degrading to passages", exc_info=True)
            return degraded_answer(chunks)
        return to_answer(response, chunks)


def to_answer(response: ChatResponse, chunks: Sequence[ScoredChunk]) -> Answer:
    """Turn a model reply into an ``Answer``, checking ``stop_reason`` first."""
    text = response.text.strip()
    status = answer_status(response.stop_reason, text)
    canned = {AnswerStatus.NO_CONTEXT: NO_CONTEXT_TEXT, AnswerStatus.REFUSED: REFUSED_TEXT}
    citations = () if status in canned else cited(text, chunks)
    return Answer(
        canned.get(status, text),
        status,
        citations,
        model=response.model,
        fallback_used=response.fallback_used,
        usage=response.usage,
    )


def answer_status(stop_reason: StopReason, text: str) -> AnswerStatus:
    """Classify a reply. Refusal wins over everything; empty text means no answer."""
    if stop_reason is StopReason.REFUSAL:
        return AnswerStatus.REFUSED
    if text in {NOT_IN_DOCUMENTS, ""}:
        return AnswerStatus.NO_CONTEXT
    if stop_reason is StopReason.MAX_TOKENS:
        return AnswerStatus.TRUNCATED
    return AnswerStatus.ANSWERED


def cited(text: str, chunks: Sequence[ScoredChunk]) -> tuple[Citation, ...]:
    """Citations the text actually uses; invented numbers are dropped."""
    numbers = dict.fromkeys(int(n) for n in CITATION.findall(text))
    return tuple(to_citation(chunks[n - 1]) for n in numbers if 1 <= n <= len(chunks))


def to_citation(item: ScoredChunk) -> Citation:
    """Citation for one retrieved chunk."""
    return Citation(item.chunk.id, item.chunk.document_id, item.chunk.title)


def degraded_answer(chunks: Sequence[ScoredChunk]) -> Answer:
    """Best-effort answer without a model: the top passages, clearly labelled."""
    lines = [DEGRADED_TEXT]
    for number, item in enumerate(chunks, start=1):
        snippet = item.chunk.text[:SNIPPET_CHARS].rstrip()
        lines.append(f"[{number}] {item.chunk.title}: {snippet}")
    return Answer("\n".join(lines), AnswerStatus.DEGRADED, tuple(to_citation(c) for c in chunks))
