"""Reusable asynchronous HTTP client with bounded concurrency and retries.

A single :class:`httpx.AsyncClient` is shared by every request to a provider so TCP/TLS
connections are reused (keep-alive). :class:`ResilientHttpClient` wraps it with:

* a semaphore that caps the simultaneous requests sent to the provider, and
* retries with exponential backoff and jitter for transient failures (timeouts, transport
  errors, HTTP 429 and 5xx), honouring the ``Retry-After`` header.

Only idempotent ``GET`` requests are issued, so retrying them is always safe. Translating the
final HTTP outcome into domain errors is left to each protocol adapter.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from datetime import UTC, datetime

import httpx
import structlog

from avanta_data.extraction.domain.errors import (
    SourceRateLimitedError,
    SourceTimeoutError,
    SourceUnavailableError,
)

logger = structlog.get_logger(__name__)

RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})

SleepFunction = Callable[[float], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """How transient failures are retried.

    Attributes:
        max_attempts: Total attempts per request, including the first one.
        backoff_base_s: Delay before the first retry; it doubles on each further retry.
        backoff_max_s: Upper bound of any single delay, including ``Retry-After`` values.
    """

    max_attempts: int = 4
    backoff_base_s: float = 0.5
    backoff_max_s: float = 20.0

    def delay_for(self, attempt: int, retry_after_s: float | None = None) -> float:
        """Return the delay before retrying after the given failed attempt.

        Args:
            attempt: Number of the attempt that just failed, starting at 1.
            retry_after_s: Delay requested by the provider, if any.

        Returns:
            Seconds to wait: the provider's delay when given, otherwise exponential backoff with
            full jitter, always capped at ``backoff_max_s``.
        """
        if retry_after_s is not None:
            return min(max(retry_after_s, 0.0), self.backoff_max_s)
        exponential = self.backoff_base_s * (2 ** (attempt - 1))
        return random.uniform(0, min(exponential, self.backoff_max_s))


def parse_retry_after(value: str | None) -> float | None:
    """Parse a ``Retry-After`` header expressed in seconds or as an HTTP date.

    Args:
        value: Raw header value.

    Returns:
        Seconds to wait, or ``None`` when the header is missing or malformed.
    """
    if not value:
        return None
    try:
        return max(float(value), 0.0)
    except ValueError:
        pass
    try:
        return max((parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds(), 0.0)
    except (TypeError, ValueError):
        return None


def build_async_client(
    *,
    base_url: str,
    connect_timeout_s: float,
    read_timeout_s: float,
    max_connections: int,
    headers: Mapping[str, str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> httpx.AsyncClient:
    """Create the shared :class:`httpx.AsyncClient` of a provider.

    Args:
        base_url: Base URL every relative request path is resolved against.
        connect_timeout_s: Timeout to establish the connection.
        read_timeout_s: Timeout between received bytes; also used for writes and the pool.
        max_connections: Size of the connection pool.
        headers: Default headers sent with every request.
        transport: Optional transport, used by tests to replace the network.

    Returns:
        A configured client. The caller owns it and must close it (``aclose``).
    """
    return httpx.AsyncClient(
        base_url=base_url,
        headers=dict(headers or {}),
        timeout=httpx.Timeout(read_timeout_s, connect=connect_timeout_s),
        limits=httpx.Limits(
            max_connections=max_connections,
            max_keepalive_connections=max_connections,
        ),
        follow_redirects=False,
        transport=transport,
    )


class ResilientHttpClient:
    """Sends ``GET`` requests through a shared client with bounded concurrency and retries."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        max_concurrency: int,
        retry_policy: RetryPolicy,
        sleep: SleepFunction = asyncio.sleep,
    ) -> None:
        """Wrap a shared client.

        Args:
            client: Shared client; its lifecycle stays with the caller.
            max_concurrency: Maximum simultaneous requests in flight.
            retry_policy: Retry and backoff rules.
            sleep: Awaitable used to wait between attempts (replaceable in tests).
        """
        self._client = client
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._policy = retry_policy
        self._sleep = sleep

    async def get(self, path: str, *, params: Mapping[str, str] | None = None) -> httpx.Response:
        """Send a ``GET`` request, retrying transient failures.

        Non-retryable responses (for example 400 or 403) are returned unchanged so the protocol
        adapter can interpret them.

        Args:
            path: Request path, relative to the client's base URL.
            params: Query string parameters.

        Returns:
            The final response, with its body fully read.

        Raises:
            SourceTimeoutError: Every attempt timed out.
            SourceRateLimitedError: The provider kept answering HTTP 429.
            SourceUnavailableError: Transport errors or HTTP 5xx persisted after every attempt.
        """
        attempt = 0
        while True:
            attempt += 1
            retry_after_s: float | None = None
            try:
                async with self._semaphore:
                    response = await self._client.get(path, params=params)
            except httpx.TimeoutException as exc:
                failure: Exception = exc
            except httpx.TransportError as exc:
                failure = exc
            else:
                if response.status_code not in RETRYABLE_STATUS_CODES:
                    return response
                retry_after_s = parse_retry_after(response.headers.get("Retry-After"))
                failure = httpx.HTTPStatusError(
                    f"HTTP {response.status_code}", request=response.request, response=response
                )

            if attempt >= self._policy.max_attempts:
                raise _final_error(failure, path, attempt, retry_after_s) from failure

            delay = self._policy.delay_for(attempt, retry_after_s)
            logger.warning(
                "http_request_retry",
                path=path,
                attempt=attempt,
                delay_s=round(delay, 3),
                reason=_describe(failure),
            )
            await self._sleep(delay)


def _describe(failure: Exception) -> str:
    if isinstance(failure, httpx.HTTPStatusError):
        return f"http_{failure.response.status_code}"
    return type(failure).__name__


def _final_error(
    failure: Exception, path: str, attempts: int, retry_after_s: float | None
) -> Exception:
    suffix = f"after {attempts} attempt(s): {path}"
    if isinstance(failure, httpx.TimeoutException):
        return SourceTimeoutError(f"Timed out {suffix}")
    if isinstance(failure, httpx.HTTPStatusError) and failure.response.status_code == 429:
        return SourceRateLimitedError(f"Rate limited {suffix}", retry_after_s=retry_after_s)
    return SourceUnavailableError(f"Unavailable ({_describe(failure)}) {suffix}")
