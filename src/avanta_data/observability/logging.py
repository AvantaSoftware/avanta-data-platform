"""Logging estructurado (JSON, una línea por evento) para los procesos de la plataforma.

Campos de cada evento:
    timestamp       ISO 8601 en UTC
    level           severidad
    service         identificador del servicio (APP_SERVICE_NAME)
    run_id          identificador de la ejecución (p. ej. el run_id de Airflow), si existe
    correlation_id  identificador de correlación entre servicios, si existe
    message         texto del evento
    ...             contexto técnico adicional como pares clave-valor
    exception       traza del error, cuando lo hay

Los procesos escriben en stdout. El transporte a MinIO no ocurre aquí: lo hace el recolector de
logs (Fluent Bit) en lotes comprimidos con buffer en disco, o el manejador remoto de Airflow
para los logs de tareas. Así no se hace una petición a MinIO por cada línea.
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
    """Configura structlog y redirige el logging estándar (uvicorn, SQLAlchemy, boto) al mismo
    formato. Idempotente: se puede llamar más de una vez."""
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
            # Trazas como estructura, SIN variables locales: podrían contener credenciales.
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
    """Agrega run_id, correlation_id y contexto a todos los eventos emitidos dentro del bloque."""
    values = {k: v for k, v in {"run_id": run_id, "correlation_id": correlation_id, **context}.items() if v is not None}
    with structlog.contextvars.bound_contextvars(**values):
        yield
