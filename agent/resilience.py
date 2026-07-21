"""Bounded retry policy for transient LLM transport failures."""

from dataclasses import dataclass

import httpx
import requests


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 2
    base_delay_ms: int = 300
    max_delay_ms: int = 1200


def _status_code(error: BaseException) -> int | None:
    response = getattr(error, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def is_retryable_llm_error(error: BaseException) -> bool:
    status = _status_code(error)
    if status is not None:
        return status in {408, 429} or 500 <= status <= 599
    return isinstance(
        error,
        (
            TimeoutError,
            ConnectionError,
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            httpx.TimeoutException,
            httpx.NetworkError,
        ),
    )


def retry_reason(error: BaseException) -> str:
    status = _status_code(error)
    if status == 429:
        return "http_429"
    if status is not None and 500 <= status <= 599:
        return "http_5xx"
    if status == 408 or isinstance(
        error,
        (
            TimeoutError,
            requests.exceptions.Timeout,
            httpx.TimeoutException,
        ),
    ):
        return "timeout"
    if is_retryable_llm_error(error):
        return "connection"
    return "not_retryable"


def retry_delay_seconds(
    policy: RetryPolicy,
    retry_index: int,
    random_value: float,
) -> float:
    bounded_random = min(1.0, max(0.0, random_value))
    base_ms = min(
        policy.max_delay_ms,
        policy.base_delay_ms * (2 ** retry_index),
    )
    return (base_ms / 1000) * (1 + 0.2 * bounded_random)
