"""Structured JSON logging with sensitive-data redaction."""
import json
import logging
import re
import sys
from datetime import datetime, timezone

from c2o_common.context import current_correlation_id

REDACTED = "[REDACTED]"
_SENSITIVE_KEY = re.compile(r"password|passwd|secret|token|authorization|cookie|api[_-]?key|credential", re.IGNORECASE)
_BEARER = re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_STANDARD_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}
_PLAIN_TYPES = (str, int, float, bool, type(None))


def scrub_text(text: str) -> str:
    return _BEARER.sub("Bearer " + REDACTED, text)


def redact_field(key: str, value: object) -> object:
    return REDACTED if _SENSITIVE_KEY.search(key) else value


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str):
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "service": self.service,
            "message": scrub_text(record.getMessage()),
        }
        correlation = current_correlation_id()
        if correlation:
            entry["correlation_id"] = correlation
        for key, value in vars(record).items():
            if key in _STANDARD_ATTRIBUTES or key.startswith("_"):
                continue
            plain = value if isinstance(value, _PLAIN_TYPES) else str(value)
            entry[key] = redact_field(key, plain)
        if record.exc_info:
            entry["exception"] = scrub_text(self.formatException(record.exc_info))
        return json.dumps(entry, default=str)


def configure_logging(service: str, level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
