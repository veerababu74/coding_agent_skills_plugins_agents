import pytest
from fastapi.testclient import TestClient

from support_assistant.bootstrap import Container
from support_assistant.domain.errors import LLMRequestError
from support_assistant.interfaces.api.app import create_app
from tests.fakes import FakeChatModel


@pytest.fixture
def client(offline_container: Container) -> TestClient:
    return TestClient(create_app(offline_container))


def test_answers_with_citations(client: TestClient) -> None:
    response = client.post("/v1/answers", json={"question": "How much does express shipping cost?"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["citations"][0]["document_id"] == "shipping"


def test_out_of_scope_is_a_normal_answer(client: TestClient) -> None:
    body = client.post("/v1/answers", json={"question": "Will it rain tomorrow?"}).json()
    assert body["status"] == "no_context"


@pytest.mark.parametrize("payload", [{}, {"question": ""}, {"question": "x" * 2001}])
def test_validates_input(client: TestClient, payload: dict[str, object]) -> None:
    assert client.post("/v1/answers", json=payload).status_code == 422


def test_permanent_llm_errors_are_502_without_details(offline_container: Container) -> None:
    broken = FakeChatModel([LLMRequestError("invalid x-api-key sk-secret")])
    container = Container(
        offline_container.settings,
        broken,
        offline_container.retriever,
        type(offline_container.answer_question)(offline_container.retriever, broken),
        offline_container.ingest,
        offline_container.tickets,
    )
    response = TestClient(create_app(container)).post(
        "/v1/answers", json={"question": "refund time"}
    )
    assert response.status_code == 502
    assert "sk-secret" not in response.text


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
