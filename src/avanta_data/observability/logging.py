"""Structured logging (JSON, one line per event) for the platform processes.

Fields of every event:
    timestamp       ISO 8601 in UTC
    level           severity
    service         service identifier (APP_SERVICE_NAME)
    run_id          execution identifier (e.g. the Airflow run_id), when present
    correlation_id  cross-service correlation identifier, when present
    message         event text
    ...             additional technical context as key-value pairs
    exception       error traceback, when there is one

Processes write to stdout. Shipping to MinIO does not happen here: the log collector (Fluent Bit)
does it in compressed batches with an on-disk buffer, or the Airflow remote handler does it for
task logs. That way there is no MinIO request per line.
"""

import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager

import structlog

_SHARED_PROCESSORS: list[structlog.typing.Processor] = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.add_log_level,
    structlog.stdlib.add_logger_name,
    structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
]


def configure_logging(*, service: str, level: str = "INFO", fmt: str = "json") -> None:
    """Configure structlog and route standard logging (uvicorn, SQLAlchemy, boto) to the same
    format. Idempotent: it can be called more than once."""
    renderer: structlog.typing.Processor = (
        structlog.processors.JSONRenderer() if fmt == "json" else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            *_SHARED_PROCESSORS,
            structlog.processors.StackInfoRenderer(),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=_SHARED_PROCESSORS,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.EventRenamer("message"),
            # Tracebacks as structure, WITHOUT local variables: they could contain credentials.
            structlog.processors.ExceptionRenderer(
                structlog.tracebacks.ExceptionDictTransformer(show_locals=False)
            ),
            renderer,
        ],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    structlog.contextvars.bind_contextvars(service=service)


@contextmanager
def log_context(*, run_id: str | None = None, correlation_id: str | None = None, **context: object) -> Iterator[None]:
    """Add run_id, correlation_id and context to every event emitted inside the block."""
    values = {k: v for k, v in {"run_id": run_id, "correlation_id": correlation_id, **context}.items() if v is not None}
    with structlog.contextvars.bound_contextvars(**values):
        yield
