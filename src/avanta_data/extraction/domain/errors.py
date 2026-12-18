"""Exception hierarchy of the extraction.

Errors describe what went wrong in domain terms. Translating them into transport-specific answers
(for example HTTP status codes) is the job of each interface, not of the domain.
"""

from __future__ import annotations


class ExtractionError(Exception):
    """Base class of every extraction error.

    Attributes:
        title: Short, stable, human-readable summary of the error type.
        message: Explanation of this occurrence.
        source_id: Catalog identifier of the source involved, when known.
        retry_after_s: Seconds the caller should wait before retrying, when known.
    """

    title: str = "Extraction error"

    def __init__(
        self,
        message: str,
        *,
        source_id: str | None = None,
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.source_id = source_id
        self.retry_after_s = retry_after_s


# --- Caller errors -----------------------------------------------------------------------------


class UnknownSourceError(ExtractionError):
    """The requested source does not exist in the catalog."""

    title = "Unknown source"


class InvalidRequestError(ExtractionError):
    """The extraction request is invalid (unknown filter, malformed value, bad cursor...)."""

    title = "Invalid extraction request"


# --- Source errors -----------------------------------------------------------------------------


class SourceError(ExtractionError):
    """Base class of the errors caused by the external source."""

    title = "Source error"


class SourceTimeoutError(SourceError):
    """The source did not answer within the configured timeouts, after every retry."""

    title = "Source timeout"


class SourceUnavailableError(SourceError):
    """The source is unreachable or failed on its side, after every retry."""

    title = "Source unavailable"


class SourceRateLimitedError(SourceUnavailableError):
    """The source kept throttling the requests after every retry."""

    title = "Source rate limit exceeded"


class SourceAccessDeniedError(SourceError):
    """The source denied access to the dataset."""

    title = "Source access denied"


class SourceNotFoundError(SourceError):
    """The dataset no longer exists at the source."""

    title = "Source dataset not found"


class SourceQueryError(SourceError):
    """The source rejected the query for a reason other than a schema change."""

    title = "Source rejected the query"


class SchemaDriftError(SourceError):
    """A field declared in the catalog no longer exists in the source's dataset."""

    title = "Source schema changed"


class InvalidSourceResponseError(SourceError):
    """The source answered with a body that does not match the expected structure."""

    title = "Invalid source response"
