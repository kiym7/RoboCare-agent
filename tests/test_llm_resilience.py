import httpx
import pytest
import requests

from agent.resilience import (
    RetryPolicy,
    is_retryable_llm_error,
    retry_delay_seconds,
    retry_reason,
)


def http_error(status):
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


def test_retry_delay_uses_exponential_cap_and_bounded_jitter():
    policy = RetryPolicy(max_retries=2, base_delay_ms=300, max_delay_ms=500)

    assert retry_delay_seconds(policy, retry_index=0, random_value=0.0) == 0.3
    assert retry_delay_seconds(policy, retry_index=1, random_value=0.0) == 0.5
    assert retry_delay_seconds(policy, retry_index=1, random_value=1.0) == 0.6


@pytest.mark.parametrize("status", [408, 429, 500, 503])
def test_transient_http_status_is_retryable(status):
    assert is_retryable_llm_error(http_error(status)) is True


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_deterministic_http_status_is_not_retryable(status):
    assert is_retryable_llm_error(http_error(status)) is False


@pytest.mark.parametrize(
    "error",
    [
        requests.ConnectionError("private"),
        requests.Timeout("private"),
        httpx.ConnectError("private", request=httpx.Request("GET", "https://example.test")),
        httpx.ReadTimeout("private", request=httpx.Request("GET", "https://example.test")),
        ConnectionError("private"),
        TimeoutError("private"),
    ],
)
def test_network_errors_are_retryable(error):
    assert is_retryable_llm_error(error) is True


def test_business_error_is_not_retryable():
    assert is_retryable_llm_error(ValueError("private")) is False


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (requests.ConnectionError("private"), "connection"),
        (requests.Timeout("private"), "timeout"),
        (http_error(408), "timeout"),
        (http_error(429), "http_429"),
        (http_error(503), "http_5xx"),
        (ValueError("private"), "not_retryable"),
    ],
)
def test_retry_reason_uses_public_categories(error, expected):
    assert retry_reason(error) == expected
    assert "private" not in retry_reason(error)
