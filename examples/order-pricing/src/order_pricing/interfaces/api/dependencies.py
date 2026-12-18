"""FastAPI dependency providers. Tests override these instead of patching modules."""

from typing import Annotated, cast

from fastapi import Depends, Request

from order_pricing.application.place_order import PlaceOrder
from order_pricing.application.queries import OrderQueries
from order_pricing.bootstrap import Container


def get_container(request: Request) -> Container:
    """Return the container attached to the app by ``create_app``."""
    return cast(Container, request.app.state.container)


ContainerDep = Annotated[Container, Depends(get_container)]


def get_place_order(container: ContainerDep) -> PlaceOrder:
    """Provide the place-order use case."""
    return container.place_order


def get_order_queries(container: ContainerDep) -> OrderQueries:
    """Provide read-side order queries."""
    return container.order_queries


PlaceOrderDep = Annotated[PlaceOrder, Depends(get_place_order)]
OrderQueriesDep = Annotated[OrderQueries, Depends(get_order_queries)]
