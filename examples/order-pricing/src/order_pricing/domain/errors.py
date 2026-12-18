"""Error hierarchy: every intentional error derives from ``AppError``."""


class AppError(Exception):
    """Root of all errors this application raises on purpose."""


class DomainError(AppError):
    """A business rule was violated."""


class InvalidOrderLineError(DomainError):
    """An order line has an invalid price or quantity."""


class EmptyOrderError(DomainError):
    """An order must contain at least one line."""

    def __init__(self) -> None:
        """Create the error with a fixed, user-safe message."""
        super().__init__("An order must contain at least one line")


class OrderNotFoundError(DomainError):
    """No order exists with the requested id."""

    def __init__(self, order_id: str) -> None:
        """Remember which order was missing."""
        super().__init__(f"Order {order_id!r} not found")
        self.order_id = order_id


class UnknownDiscountError(DomainError):
    """The requested discount kind is not registered."""

    def __init__(self, kind: str) -> None:
        """Remember the unknown kind for diagnostics."""
        super().__init__(f"Unknown discount kind {kind!r}")
        self.kind = kind


class InvalidDiscountError(DomainError):
    """Discount parameters are missing or out of range."""


class InfrastructureError(AppError):
    """An external system (DB, network, filesystem) failed."""
