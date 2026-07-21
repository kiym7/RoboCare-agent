from types import SimpleNamespace

import pytest
from langchain.agents.middleware import ModelResponse
from langchain_core.messages import AIMessage, ToolMessage

from agent.observability import (
    build_model_observer,
    build_tool_observer,
    next_step_id,
    response_total_tokens,
)


PUBLIC_TRACE_KEYS = {
    "type",
    "phase",
    "step_id",
    "kind",
    "name",
    "status",
    "duration_ms",
    "tokens",
    "request_id",
}


def clock_from(*values):
    ticks = iter(values)
    return lambda: next(ticks)


def runtime(request_id="req-a"):
    events = []
    value = SimpleNamespace(
        context={"request_id": request_id, "report": False},
        stream_writer=events.append,
    )
    return value, events


@pytest.mark.asyncio
async def test_model_observer_emits_backend_duration_and_provider_tokens():
    current_runtime, events = runtime()
    request = SimpleNamespace(
        runtime=current_runtime,
        model=SimpleNamespace(model_name="qwen3-max"),
    )
    observer = build_model_observer(clock_from(10, 11.364))

    async def handler(_request):
        return ModelResponse(
            result=[
                AIMessage(
                    content="final answer",
                    usage_metadata={
                        "input_tokens": 1200,
                        "output_tokens": 951,
                        "total_tokens": 2151,
                    },
                )
            ]
        )

    await observer.awrap_model_call(request, handler)

    assert events[0] == {
        "type": "trace",
        "phase": "start",
        "step_id": 1,
        "kind": "llm",
        "name": "qwen3-max",
        "status": "running",
        "request_id": "req-a",
    }
    assert events[1]["duration_ms"] == 1364
    assert events[1]["tokens"] == 2151
    assert all(set(event) <= PUBLIC_TRACE_KEYS for event in events)


@pytest.mark.asyncio
async def test_model_observer_failure_does_not_expose_exception():
    current_runtime, events = runtime()
    request = SimpleNamespace(
        runtime=current_runtime,
        model=SimpleNamespace(model_name="qwen3-max"),
    )
    observer = build_model_observer(clock_from(4, 4.25))

    async def handler(_request):
        raise RuntimeError("private-model-error-5913")

    with pytest.raises(RuntimeError, match="private-model-error-5913"):
        await observer.awrap_model_call(request, handler)

    assert events[-1]["status"] == "failed"
    assert events[-1]["duration_ms"] == 250
    assert "private-model-error-5913" not in str(events)


@pytest.mark.asyncio
async def test_tool_observer_reports_public_status_without_arguments():
    current_runtime, events = runtime()
    request = SimpleNamespace(
        runtime=current_runtime,
        tool_call={
            "name": "get_weather",
            "args": {"city": "private-tool-argument-7821"},
        },
    )
    observer = build_tool_observer(clock_from(7, 7.21))

    async def handler(_request):
        return ToolMessage(content="private-result", tool_call_id="call-1")

    result = await observer.awrap_tool_call(request, handler)

    assert result.content == "private-result"
    assert events[-1]["duration_ms"] == 210
    assert events[-1]["tokens"] is None
    assert "private-tool-argument-7821" not in str(events)
    assert "private-result" not in str(events)


def test_trace_step_numbers_are_isolated_by_request_context():
    first, _ = runtime("first")
    second, _ = runtime("second")

    assert next_step_id(first) == 1
    assert next_step_id(first) == 2
    assert next_step_id(second) == 1


def test_tokens_support_chat_tongyi_response_metadata():
    response = ModelResponse(
        result=[
            AIMessage(
                content="answer",
                response_metadata={
                    "token_usage": {
                        "input_tokens": 1200,
                        "output_tokens": 951,
                        "total_tokens": 2151,
                    }
                },
            )
        ]
    )

    assert response_total_tokens(response) == 2151
