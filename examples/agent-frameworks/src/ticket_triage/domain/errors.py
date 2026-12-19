"""Errors the use case understands. Adapters translate framework errors into these."""


class TriageError(Exception):
    """Base class for triage errors."""


class TriageUnavailableError(TriageError):
    """The triager could not answer: model down, limit reached, or invalid output.

    The use case answers this by falling back to the next triager.
    """
