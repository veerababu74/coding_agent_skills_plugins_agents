"""Domain errors. Adapters translate provider exceptions into these.

The split that matters for resilience is *transient* (try again later or try
another model) versus *permanent* (the request itself is wrong; retrying or
falling back only wastes money).
"""


class AssistantError(Exception):
    """Base class for every error this package raises on purpose."""


class LLMError(AssistantError):
    """A chat model call failed."""


class LLMUnavailableError(LLMError):
    """Transient failure: rate limit, overload, 5xx, timeout or network.

    Safe to send to the next model in a fallback chain.
    """


class CircuitOpenError(LLMUnavailableError):
    """The circuit breaker is open: we skip the call without touching the network."""


class LLMRequestError(LLMError):
    """Permanent failure: bad request, bad credentials, missing permission.

    Not retried and not sent to a fallback: fix the code or the configuration.
    """


class BudgetExceededError(AssistantError):
    """A token, cost, step or time budget ran out."""
