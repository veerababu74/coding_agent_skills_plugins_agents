"""FastAPI application factory."""

from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from support_assistant.application.answer_question import AnswerQuestion
from support_assistant.bootstrap import Container, build_container
from support_assistant.domain.errors import LLMRequestError
from support_assistant.interfaces.api.schemas import AnswerOut, AskRequest


def answer_use_case(request: Request) -> AnswerQuestion:
    """The container's ``AnswerQuestion``."""
    container: Container = request.app.state.container
    return container.answer_question


def current_tenant() -> str:
    """Tenant of the caller. Replace with your auth: never trust a tenant from the body."""
    return "public"


async def llm_misconfigured(_: Request, exc: Exception) -> JSONResponse:
    """A permanent LLM error is our bug or config, not the user's: 502, no details leaked."""
    del exc
    return JSONResponse(
        {"type": "about:blank", "title": "Upstream model error", "status": 502},
        status_code=502,
        media_type="application/problem+json",
    )


def create_app(container: Container | None = None) -> FastAPI:
    """Build an isolated app; tests pass their own container."""
    app = FastAPI(title="Support Assistant API", version="1.0.0")
    app.state.container = container or build_container()
    app.add_exception_handler(LLMRequestError, llm_misconfigured)

    @app.post("/v1/answers")
    def ask(
        body: AskRequest,
        use_case: Annotated[AnswerQuestion, Depends(answer_use_case)],
        tenant: Annotated[str, Depends(current_tenant)],
    ) -> AnswerOut:
        """Answer a question from the help center, with citations."""
        return AnswerOut.from_domain(use_case.execute(body.question, tenant))

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness probe; does not call the model."""
        return {"status": "ok"}

    return app
