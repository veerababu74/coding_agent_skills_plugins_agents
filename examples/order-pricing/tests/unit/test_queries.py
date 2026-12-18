import pytest

from order_pricing.application.queries import OrderQueries
from order_pricing.infrastructure.repositories import InMemoryOrderRepository


@pytest.mark.parametrize(("limit", "offset"), [(0, 0), (101, 0), (10, -1)])
def test_page_rejects_invalid_window(limit: int, offset: int) -> None:
    queries = OrderQueries(InMemoryOrderRepository())

    with pytest.raises(ValueError, match="invalid page window"):
        queries.page(limit=limit, offset=offset)


def test_page_of_empty_collection_has_no_next_offset() -> None:
    page = OrderQueries(InMemoryOrderRepository()).page(limit=10, offset=0)

    assert page.items == ()
    assert page.next_offset is None
