"""Domain errors raised by services; main.py maps them to HTTP status codes."""


class NotFoundError(Exception):
    pass


class InvalidOperation(Exception):
    """A request that is well-formed but violates a business rule (HTTP 409/422)."""
