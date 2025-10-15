import contextvars
import logging
import logging.handlers
from uuid import UUID, uuid4

correlation_id_var = contextvars.ContextVar("correlation_id", default=None)


def set_correlation_id(correlation_id: str | int | UUID = None) -> None:
    """
    Sets a correlation ID for the current context.
    If no ID is provided, generates a new UUID.
    """
    if correlation_id is None:
        correlation_id = str(uuid4())
    elif not isinstance(correlation_id, str | int | UUID):
        correlation_id = str(correlation_id)

    correlation_id_var.set(correlation_id)
    return


def get_correlation_id() -> str:
    """
    Gets the correlation ID for the current context.
    Returns None if no correlation ID has been set.
    """
    return correlation_id_var.get()


class CorrelationIdFilter(logging.Filter):
    """Add correlation_id to all log records"""

    def filter(self, record: logging.LogRecord) -> bool:
        correlation_id = get_correlation_id()
        record.correlation_id = correlation_id
        return True
