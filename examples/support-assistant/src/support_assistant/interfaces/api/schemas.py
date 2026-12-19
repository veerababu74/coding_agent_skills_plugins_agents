"""HTTP request and response bodies."""

from pydantic import BaseModel, Field

from support_assistant.domain.models import Answer, AnswerStatus


class AskRequest(BaseModel):
    """A question for the assistant."""

    question: str = Field(min_length=1, max_length=2000)


class CitationOut(BaseModel):
    """A source the answer used."""

    document_id: str
    chunk_id: str
    title: str


class AnswerOut(BaseModel):
    """The assistant's answer. ``status`` tells clients how to present it."""

    answer: str
    status: AnswerStatus
    citations: list[CitationOut]
    model: str | None
    fallback_used: bool

    @classmethod
    def from_domain(cls, answer: Answer) -> "AnswerOut":
        """Map the domain answer to the response body."""
        return cls(
            answer=answer.text,
            status=answer.status,
            citations=[
                CitationOut(document_id=c.document_id, chunk_id=c.chunk_id, title=c.title)
                for c in answer.citations
            ],
            model=answer.model,
            fallback_used=answer.fallback_used,
        )
