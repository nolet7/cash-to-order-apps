"""Request-scoped context shared by logging, metrics and outbound calls."""
import re
import uuid
from contextvars import ContextVar

CORRELATION_HEADER = "X-Correlation-ID"
_VALID_CORRELATION = re.compile(r"^[A-Za-z0-9._:-]{8,100}$")

correlation_id_var: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def accept_correlation_id(incoming: str | None) -> str:
    """Reuse a caller's correlation ID when it is safe to log; otherwise mint one."""
    if incoming and _VALID_CORRELATION.match(incoming):
        return incoming
    return uuid.uuid4().hex


def current_correlation_id() -> str | None:
    return correlation_id_var.get()
