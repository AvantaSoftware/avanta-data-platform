"""Translation of domain errors into ``application/problem+json`` responses (RFC 9457).

The HTTP status of each domain error is decided here, in the interface layer; the domain errors
themselves know nothing about HTTP.
"""

from __future__ import annotations

import math

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from avanta_data.extraction.api.schemas import Problem
from avanta_data.extraction.domain.errors import (
    ExtractionError,
    InvalidRequestError,
    SourceError,
    SourceTimeoutError,
    SourceUnavailableError,
    UnknownSourceError,
)

logger = structlog.get_logger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"

# Most specific classes first; the first match in the error's class hierarchy wins.
HTTP_STATUS_BY_ERROR: dict[type[ExtractionError], int] = {
    UnknownSourceError: 404,
    InvalidRequestError: 422,
    SourceTimeoutError: 504,
    SourceUnavailableError: 503,
    SourceError: 502,
}

STATUS_DESCRIPTIONS = {
    422: "Invalid filters, limits or cursor (problem body), or invalid parameters such as an "
    "unknown source_id (FastAPI validation body).",
    502: "The source denied access, rejected the query, changed its schema or answered an "
    "invalid body.",
    503: "The source is unavailable or rate limited (see Retry-After).",
    504: "The source timed out after every retry.",
}


def http_status(error: ExtractionError) -> int:
    """Return the HTTP status of ``error`` (500 for unmapped errors)."""
    for cls in type(error).__mro__:
        if cls in HTTP_STATUS_BY_ERROR:
            return HTTP_STATUS_BY_ERROR[cls]
    return 500


def problem_response(error: ExtractionError) -> JSONResponse:
    """Build the problem response of ``error``, with ``Retry-After`` when known."""
    status = http_status(error)
    body = Problem(title=error.title, status=status, detail=error.message,
                   source_id=error.source_id)
    headers = {}
    if error.retry_after_s is not None:
        headers["Retry-After"] = str(math.ceil(error.retry_after_s))
    return JSONResponse(body.model_dump(), status_code=status, media_type=PROBLEM_MEDIA_TYPE,
                        headers=headers)


async def _handle_extraction_error(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ExtractionError):  # pragma: no cover - registered for this type only
        raise exc
    response = problem_response(exc)
    log = logger.warning if response.status_code >= 500 else logger.info
    log("extraction_request_failed", error=exc.title, status=response.status_code,
        source_id=exc.source_id)
    return response


def install_error_handlers(app: FastAPI) -> None:
    """Register the extraction error handler on ``app``."""
    app.add_exception_handler(ExtractionError, _handle_extraction_error)


def problem_responses(*statuses: int) -> dict[int | str, dict[str, object]]:
    """OpenAPI ``responses`` entries documenting problem bodies for the given statuses."""
    return {
        status: {
            "model": Problem,
            "description": STATUS_DESCRIPTIONS[status],
            "content": {PROBLEM_MEDIA_TYPE: {}},
        }
        for status in statuses
    }
