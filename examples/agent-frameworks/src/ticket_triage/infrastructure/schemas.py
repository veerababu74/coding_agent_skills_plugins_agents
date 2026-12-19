"""The structured-output contract every framework fills: a Pydantic v2 model.

One schema, shared by LangChain (``response_format``), LangGraph
(``with_structured_output``) and ADK (``output_schema``). Field descriptions
are sent to the model, so they are written for it. Validation happens here,
at the boundary; the domain receives a plain ``Triage``.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Category, Priority, ReviewStatus, Ticket, Triage

ORDER_ID_PATTERN = r"^[A-Z]{2}-\d{4,}$"

Summary = Annotated[
    str,
    Field(min_length=1, max_length=280, description="One sentence a support agent can act on."),
]


class TriageOutput(BaseModel):
    """Triage decision for one support ticket."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    category: Category = Field(description="Team that owns the ticket.")
    priority: Priority = Field(description="How fast the team must answer.")
    summary: Summary
    order_id: str | None = Field(
        default=None,
        pattern=ORDER_ID_PATTERN,
        description="Order id from the ticket, like AB-1234; null when there is none.",
    )

    @field_validator("order_id", mode="before")
    @classmethod
    def normalise_order_id(cls, value: object) -> object:
        """Models write ``ab-1234`` or an empty string; accept both forms."""
        if isinstance(value, str):
            return value.strip().upper() or None
        return value

    def to_domain(self, ticket: Ticket, *, decided_by: str) -> Triage:
        """Map to the domain value (the only place that knows both shapes)."""
        return Triage(
            ticket_id=ticket.id,
            category=self.category,
            priority=self.priority,
            summary=self.summary,
            order_id=self.order_id,
            review=ReviewStatus.AUTOMATIC,
            decided_by=decided_by,
        )


def parse_triage(raw: object, ticket: Ticket, *, decided_by: str) -> Triage:
    """Validate untrusted model output (dict, JSON text or model) into a ``Triage``.

    Raises:
        TriageUnavailableError: The output does not match ``TriageOutput``.
    """
    try:
        if isinstance(raw, TriageOutput):
            output = raw
        elif isinstance(raw, str | bytes):
            output = TriageOutput.model_validate_json(raw)
        else:
            output = TriageOutput.model_validate(raw)
    except ValidationError as exc:
        raise TriageUnavailableError(
            f"{decided_by} returned invalid triage: {exc.error_count()} error(s)"
        ) from exc
    return output.to_domain(ticket, decided_by=decided_by)
