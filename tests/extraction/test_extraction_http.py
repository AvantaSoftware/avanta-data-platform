"""Reusable HTTP client (infrastructure): retries, backoff, Retry-After, final errors and bounded concurrency."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest
from extraction_fakes import Recorder, SleepRecorder, make_http

from avanta_data.extraction.domain.errors import (
    SourceRateLimitedError,
    SourceTimeoutError,
    SourceUnavailableError,
)
from avanta_data.extraction.infrastructure.http import RetryPolicy, parse_retry_after

pytestmark = pytest.mark.anyio


def sequence(*responses: httpx.Response | Exception) -> Recorder:
    """Handler answering each request with the next item (exceptions are raised)."""
    items = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        item = items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return Recorder(handler)


async def test_transient_server_errors_are_retried():
    recorder = sequence(httpx.Response(503), httpx.Response(502), httpx.Response(200, json=[]))
    sleep = SleepRecorder()
    http, client = make_http(recorder, max_attempts=3, sleep=sleep)
    async with client:
        response = await http.get("/resource/x.json")
    assert response.status_code == 200
    assert len(recorder.requests) == 3
    assert len(sleep.delays) == 2


async def test_retry_after_header_is_honoured():
    recorder = sequence(
        httpx.Response(429, headers={"Retry-After": "0.5"}), httpx.Response(200, json=[])
    )
    sleep = SleepRecorder()
    http, client = make_http(recorder, sleep=sleep)
    async with client:
        await http.get("/x")
    assert sleep.delays == [0.5]


async def test_client_errors_are_not_retried():
    recorder = sequence(httpx.Response(400, json={}))
    http, client = make_http(recorder)
    async with client:
        response = await http.get("/x")
    assert response.status_code == 400
    assert len(recorder.requests) == 1


async def test_persistent_server_errors_raise_unavailable():
    recorder = sequence(*(httpx.Response(500) for _ in range(3)))
    http, client = make_http(recorder, max_attempts=3)
    async with client:
        with pytest.raises(SourceUnavailableError, match="after 3 attempt"):
            await http.get("/x")


async def test_persistent_throttling_raises_rate_limited_with_retry_after():
    recorder = sequence(*(httpx.Response(429, headers={"Retry-After": "7"}) for _ in range(2)))
    http, client = make_http(recorder, max_attempts=2)
    async with client:
        with pytest.raises(SourceRateLimitedError) as caught:
            await http.get("/x")
    assert caught.value.retry_after_s == 7


async def test_timeouts_raise_source_timeout():
    recorder = sequence(httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow"))
    http, client = make_http(recorder, max_attempts=2)
    async with client:
        with pytest.raises(SourceTimeoutError):
            await http.get("/x")


async def test_transport_errors_are_retried_then_raise_unavailable():
    recorder = sequence(httpx.ConnectError("down"), httpx.Response(200, json=[]))
    http, client = make_http(recorder)
    async with client:
        assert (await http.get("/x")).status_code == 200

    recorder = sequence(httpx.ConnectError("down"))
    http, client = make_http(recorder, max_attempts=1)
    async with client:
        with pytest.raises(SourceUnavailableError, match="ConnectError"):
            await http.get("/x")


async def test_concurrency_is_bounded():
    in_flight = 0
    peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1
        return httpx.Response(200, json=[])

    http, client = make_http(handler, max_concurrency=2)  # type: ignore[arg-type]
    async with client:
        await asyncio.gather(*(http.get(f"/x{i}") for i in range(8)))
    assert peak == 2


def test_backoff_is_exponential_capped_and_prefers_retry_after():
    policy = RetryPolicy(max_attempts=5, backoff_base_s=1, backoff_max_s=3)
    for attempt, ceiling in [(1, 1), (2, 2), (3, 3), (4, 3)]:
        assert 0 <= policy.delay_for(attempt) <= ceiling
    assert policy.delay_for(1, retry_after_s=2) == 2
    assert policy.delay_for(1, retry_after_s=60) == 3


def test_parse_retry_after_accepts_seconds_and_http_dates():
    assert parse_retry_after("12") == 12
    assert parse_retry_after(None) is None
    assert parse_retry_after("soon") is None
    future = format_datetime(datetime.now(UTC) + timedelta(seconds=30), usegmt=True)
    assert 25 <= parse_retry_after(future) <= 30
