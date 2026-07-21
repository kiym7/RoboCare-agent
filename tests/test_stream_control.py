import asyncio
import json

import pytest
import requests

from agent.resilience import RetryPolicy
from server import sse_generator


CONTEXT = {
    "user_id": "1001",
    "location": "深圳",
    "report_month": "2025-12",
    "report": False,
}


class SlowAgent:
    async def execute_stream(self, query, context):
        await asyncio.sleep(0.05)
        yield "late"


class TrackingStream:
    def __init__(self, chunks):
        self.chunks = iter(chunks)
        self.next_calls = 0
        self.closed = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        self.next_calls += 1
        try:
            return next(self.chunks)
        except StopIteration as exc:
            raise StopAsyncIteration from exc

    async def aclose(self):
        self.closed = True


class TrackingAgent:
    def __init__(self, chunks=("one",)):
        self.stream = TrackingStream(chunks)

    def execute_stream(self, query, context):
        return self.stream


class ObservableAgent:
    async def execute_stream(self, query, context):
        yield {"type": "content", "content": "回答一"}
        yield {
            "type": "trace",
            "phase": "end",
            "step_id": 1,
            "kind": "llm",
            "name": "qwen3-max",
            "status": "success",
            "duration_ms": 1364,
            "tokens": 2151,
            "request_id": "req-a",
        }
        yield {"type": "content", "content": "回答二"}


class FailingAgent:
    async def execute_stream(self, query, context):
        if False:
            yield ""
        raise RuntimeError("private-stream-error-3159")


class ScriptedStream:
    def __init__(self, items):
        self.items = iter(items)
        self.closed = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            item = next(self.items)
        except StopIteration as exc:
            raise StopAsyncIteration from exc
        if isinstance(item, BaseException):
            raise item
        return item

    async def aclose(self):
        self.closed = True


class ScriptedAgent:
    def __init__(self, attempts):
        self.attempts = attempts
        self.calls = 0
        self.streams = []

    def execute_stream(self, query, context):
        items = self.attempts[self.calls]
        self.calls += 1
        stream = ScriptedStream(items)
        self.streams.append(stream)
        return stream


def decoded_events(frames):
    return [
        json.loads(frame.removeprefix("data: ").strip())
        for frame in frames
        if frame != "data: [DONE]\n\n"
    ]


def clock_from(*values):
    ticks = iter(values)
    return lambda: next(ticks)


@pytest.mark.asyncio
async def test_transient_failure_before_content_retries_without_duplicates():
    agent = ScriptedAgent(
        [
            [
                {
                    "type": "trace",
                    "phase": "end",
                    "step_id": 1,
                    "kind": "llm",
                    "status": "failed",
                    "request_id": "discarded-attempt",
                },
                requests.ConnectionError("private-transient-error"),
            ],
            [
                {
                    "type": "trace",
                    "phase": "end",
                    "step_id": 1,
                    "kind": "llm",
                    "status": "success",
                    "duration_ms": 80,
                    "tokens": 12,
                    "request_id": "successful-attempt",
                },
                {"type": "content", "content": "恢复后的回答"},
            ],
        ]
    )
    policy = RetryPolicy(max_retries=2, base_delay_ms=0, max_delay_ms=0)

    frames = [
        frame
        async for frame in sse_generator(
            agent,
            "hello",
            CONTEXT.copy(),
            timeout_seconds=1,
            retry_policy=policy,
            random_source=lambda: 0.0,
        )
    ]
    events = decoded_events(frames)

    assert agent.calls == 2
    assert [
        event.get("content")
        for event in events
        if event.get("type") == "content"
    ] == ["恢复后的回答"]
    assert all(
        event.get("request_id") != "discarded-attempt"
        for event in events
    )
    assert events[-1]["status"] == "success"
    assert events[-1]["retries"] == 1
    assert all(stream.closed for stream in agent.streams)


@pytest.mark.asyncio
async def test_retry_exhaustion_returns_safe_failure_and_done():
    agent = ScriptedAgent(
        [
            [requests.ConnectionError("private-attempt-1")],
            [requests.ConnectionError("private-attempt-2")],
            [requests.ConnectionError("private-attempt-3")],
        ]
    )
    policy = RetryPolicy(max_retries=2, base_delay_ms=0, max_delay_ms=0)

    frames = [
        frame
        async for frame in sse_generator(
            agent,
            "hello",
            CONTEXT.copy(),
            timeout_seconds=1,
            retry_policy=policy,
            random_source=lambda: 0.0,
        )
    ]
    events = decoded_events(frames)

    assert agent.calls == 3
    assert events[-1]["status"] == "failed"
    assert events[-1]["retries"] == 2
    assert "服务暂时无法处理" in str(events[-2])
    assert "private-attempt" not in str(events)
    assert frames[-1] == "data: [DONE]\n\n"
    assert all(stream.closed for stream in agent.streams)


@pytest.mark.asyncio
async def test_non_retryable_failure_is_not_retried_or_logged_verbatim(caplog):
    agent = ScriptedAgent(
        [[ValueError("private-deterministic-error-9231")]]
    )
    policy = RetryPolicy(max_retries=2, base_delay_ms=0, max_delay_ms=0)

    frames = [
        frame
        async for frame in sse_generator(
            agent,
            "hello",
            CONTEXT.copy(),
            timeout_seconds=1,
            retry_policy=policy,
            random_source=lambda: 0.0,
        )
    ]
    events = decoded_events(frames)

    assert agent.calls == 1
    assert events[-1]["status"] == "failed"
    assert events[-1]["retries"] == 0
    assert "private-deterministic-error-9231" not in str(events)
    assert "private-deterministic-error-9231" not in caplog.text


@pytest.mark.asyncio
async def test_failure_after_content_preserves_partial_answer_without_retry():
    agent = ScriptedAgent(
        [[
            {"type": "content", "content": "已经生成的部分"},
            requests.ConnectionError("private-after-content-error"),
        ]]
    )
    policy = RetryPolicy(max_retries=2, base_delay_ms=0, max_delay_ms=0)

    frames = [
        frame
        async for frame in sse_generator(
            agent,
            "hello",
            CONTEXT.copy(),
            timeout_seconds=1,
            retry_policy=policy,
            random_source=lambda: 0.0,
        )
    ]
    events = decoded_events(frames)

    assert agent.calls == 1
    assert events[0]["content"] == "已经生成的部分"
    assert events[-2] == {
        "error": "连接短暂中断，当前内容已保留，可以继续追问",
        "partial": True,
    }
    assert events[-1]["phase"] == "summary"
    assert events[-1]["status"] == "partial"
    assert events[-1]["retries"] == 0
    assert frames[-1] == "data: [DONE]\n\n"


@pytest.mark.asyncio
async def test_total_timeout_includes_retry_backoff():
    agent = ScriptedAgent(
        [[requests.ConnectionError("private-before-backoff")]]
    )
    policy = RetryPolicy(max_retries=2, base_delay_ms=50, max_delay_ms=50)

    frames = [
        frame
        async for frame in sse_generator(
            agent,
            "hello",
            CONTEXT.copy(),
            timeout_seconds=0.01,
            retry_policy=policy,
            random_source=lambda: 0.0,
        )
    ]
    events = decoded_events(frames)

    assert agent.calls == 1
    assert events[-1]["status"] == "timeout"
    assert events[-1]["retries"] == 1
    assert frames[-1] == "data: [DONE]\n\n"
    assert agent.streams[0].closed is True


@pytest.mark.asyncio
async def test_cancellation_is_not_retried_and_closes_stream():
    agent = ScriptedAgent([[asyncio.CancelledError()]])
    policy = RetryPolicy(max_retries=2, base_delay_ms=0, max_delay_ms=0)

    with pytest.raises(asyncio.CancelledError):
        _ = [
            frame
            async for frame in sse_generator(
                agent,
                "hello",
                CONTEXT.copy(),
                timeout_seconds=1,
                retry_policy=policy,
            )
        ]

    assert agent.calls == 1
    assert agent.streams[0].closed is True


@pytest.mark.asyncio
async def test_disconnect_after_failure_prevents_retry():
    agent = ScriptedAgent(
        [[requests.ConnectionError("private-before-disconnect")]]
    )
    policy = RetryPolicy(max_retries=2, base_delay_ms=0, max_delay_ms=0)
    checks = 0

    async def disconnected():
        nonlocal checks
        checks += 1
        return checks >= 2

    frames = [
        frame
        async for frame in sse_generator(
            agent,
            "hello",
            CONTEXT.copy(),
            is_disconnected=disconnected,
            timeout_seconds=1,
            retry_policy=policy,
        )
    ]

    assert frames == []
    assert agent.calls == 1
    assert agent.streams[0].closed is True


@pytest.mark.asyncio
async def test_failed_stream_is_closed_before_retry_backoff():
    agent = ScriptedAgent(
        [
            [requests.ConnectionError("private-before-close")],
            [{"type": "content", "content": "恢复"}],
        ]
    )
    policy = RetryPolicy(max_retries=1, base_delay_ms=10, max_delay_ms=10)
    closed_during_sleep = []

    async def observe_sleep(_delay):
        closed_during_sleep.append(agent.streams[0].closed)

    _ = [
        frame
        async for frame in sse_generator(
            agent,
            "hello",
            CONTEXT.copy(),
            timeout_seconds=1,
            retry_policy=policy,
            random_source=lambda: 0.0,
            sleep=observe_sleep,
        )
    ]

    assert closed_during_sleep == [True]


@pytest.mark.asyncio
async def test_stream_timeout_returns_safe_error_and_done():
    events = [
        event
        async for event in sse_generator(
            SlowAgent(),
            "slow",
            CONTEXT.copy(),
            timeout_seconds=0.01,
        )
    ]
    body = "".join(events)

    assert "处理超时" in body
    assert "data: [DONE]" in body
    assert "TimeoutError" not in body


@pytest.mark.asyncio
async def test_disconnect_stops_before_consuming_agent_stream():
    agent = TrackingAgent()

    async def disconnected():
        return True

    events = [
        event
        async for event in sse_generator(
            agent,
            "hello",
            CONTEXT.copy(),
            is_disconnected=disconnected,
            timeout_seconds=1,
        )
    ]

    assert events == []
    assert agent.stream.next_calls == 0
    assert agent.stream.closed is True


@pytest.mark.asyncio
async def test_stream_is_closed_after_normal_completion():
    agent = TrackingAgent(("one", "two"))

    events = [
        event
        async for event in sse_generator(
            agent,
            "hello",
            CONTEXT.copy(),
            timeout_seconds=1,
        )
    ]

    payloads = [
        json.loads(line.removeprefix("data: "))
        for event in events[:-1]
        for line in event.strip().splitlines()
    ]
    contents = [
        payload["content"]
        for payload in payloads
        if payload.get("type") == "content"
    ]
    assert contents == ["one", "two"]
    assert agent.stream.closed is True


@pytest.mark.asyncio
async def test_stream_forwards_trace_and_adds_backend_summary():
    frames = [
        frame
        async for frame in sse_generator(
            ObservableAgent(),
            "hello",
            CONTEXT.copy(),
            timeout_seconds=1,
            clock=clock_from(10, 11.364),
        )
    ]

    events = decoded_events(frames)

    assert events[:3] == [
        {"type": "content", "content": "回答一"},
        {
            "type": "trace",
            "phase": "end",
            "step_id": 1,
            "kind": "llm",
            "name": "qwen3-max",
            "status": "success",
            "duration_ms": 1364,
            "tokens": 2151,
            "request_id": "req-a",
        },
        {"type": "content", "content": "回答二"},
    ]
    assert events[-1] == {
        "type": "trace",
        "phase": "summary",
        "status": "success",
        "duration_ms": 1364,
        "tokens": 2151,
        "steps": 1,
        "retries": 0,
    }
    assert frames[-1] == "data: [DONE]\n\n"


@pytest.mark.asyncio
async def test_stream_failure_emits_safe_failed_summary():
    frames = [
        frame
        async for frame in sse_generator(
            FailingAgent(),
            "hello",
            CONTEXT.copy(),
            timeout_seconds=1,
            clock=clock_from(2, 2.5),
        )
    ]

    events = decoded_events(frames)

    assert events[-1]["phase"] == "summary"
    assert events[-1]["status"] == "failed"
    assert events[-1]["duration_ms"] == 500
    assert "private-stream-error-3159" not in str(events)
