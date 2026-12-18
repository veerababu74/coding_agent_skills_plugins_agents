"""``/v1/orders`` resource. Handlers only translate HTTP <-> use cases."""

from http import HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response

from order_pricing.application.queries import MAX_PAGE_SIZE
from order_pricing.domain.models import OrderId
from order_pricing.interfaces.api.dependencies import OrderQueriesDep, PlaceOrderDep
from order_pricing.interfaces.api.schemas import OrderCreate, OrderOut, OrderPage, Problem

DEFAULT_PAGE_SIZE = 20

router = APIRouter(prefix="/v1/orders", tags=["orders"])

_NOT_FOUND: dict[int | str, dict[str, Any]] = {
    HTTPStatus.NOT_FOUND: {"model": Problem, "description": "No such order"}
}
_INVALID: dict[int | str, dict[str, Any]] = {
    HTTPStatus.UNPROCESSABLE_ENTITY: {
        "model": Problem,
        "description": "Invalid fields or a violated business rule",
    }
}


@router.post(
    "",
    status_code=HTTPStatus.CREATED,
    summary="Place an order",
    description="Prices the lines, applies the discount and stores the order. "
    "Returns the order with a `Location` header pointing to it.",
    responses=_INVALID,
)
def place_order(
    payload: OrderCreate, request: Request, response: Response, use_case: PlaceOrderDep
) -> OrderOut:
    """Create an order from the request body."""
    order = use_case.execute(payload.to_command())
    response.headers["Location"] = str(request.url_for("get_order", order_id=order.id))
    return OrderOut.from_domain(order)


@router.get("/{order_id}", summary="Get an order", responses=_NOT_FOUND)
def get_order(order_id: str, queries: OrderQueriesDep) -> OrderOut:
    """Return one order by id."""
    return OrderOut.from_domain(queries.get(OrderId(order_id)))


@router.get("", summary="List orders", description="Offset-paginated, oldest first.")
def list_orders(
    queries: OrderQueriesDep,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> OrderPage:
    """Return a page of orders."""
    return OrderPage.from_page(queries.page(limit=limit, offset=offset))
