"""Request-scoped public observability events for model and tool execution."""

from collections.abc import Callable
from time import perf_counter
from typing import Any

from langchain.agents.middleware import (
    ModelRequest,
    ModelResponse,
    wrap_model_call,
    wrap_tool_call,
)

from utils.logger_handler import logger


def next_step_id(runtime: Any) -> int:
    context = runtime.context
    context["_trace_step"] = context.get("_trace_step", 0) + 1
    return context["_trace_step"]


def emit_trace(runtime: Any, event: dict[str, Any]) -> None:
    writer = getattr(runtime, "stream_writer", None)
    if writer is not None:
        writer(event)


def model_name(model: Any) -> str:
    return str(
        getattr(model, "model_name", None)
        or getattr(model, "model", None)
        or type(model).__name__
    )


def response_total_tokens(response: ModelResponse) -> int | None:
    totals = []
    for message in response.result:
        usage = getattr(message, "usage_metadata", None)
        if not usage:
            response_metadata = getattr(message, "response_metadata", {}) or {}
            usage = response_metadata.get("token_usage")
        if usage and isinstance(usage.get("total_tokens"), int):
            totals.append(usage["total_tokens"])
    return sum(totals) if totals else None


def build_model_observer(clock: Callable[[], float] = perf_counter):
    @wrap_model_call
    async def observe_model(request: ModelRequest, handler):
        step_id = next_step_id(request.runtime)
        name = model_name(request.model)
        request_id = request.runtime.context.get("request_id", "")
        emit_trace(
            request.runtime,
            {
                "type": "trace",
                "phase": "start",
                "step_id": step_id,
                "kind": "llm",
                "name": name,
                "status": "running",
                "request_id": request_id,
            },
        )
        started = clock()
        try:
            response = await handler(request)
        except Exception:
            duration_ms = round((clock() - started) * 1000)
            emit_trace(
                request.runtime,
                {
                    "type": "trace",
                    "phase": "end",
                    "step_id": step_id,
                    "kind": "llm",
                    "name": name,
                    "status": "failed",
                    "duration_ms": duration_ms,
                    "tokens": None,
                    "request_id": request_id,
                },
            )
            logger.error(
                "[trace:%s] LLM %s 失败，耗时 %dms",
                request_id,
                name,
                duration_ms,
            )
            raise

        duration_ms = round((clock() - started) * 1000)
        tokens = response_total_tokens(response)
        emit_trace(
            request.runtime,
            {
                "type": "trace",
                "phase": "end",
                "step_id": step_id,
                "kind": "llm",
                "name": name,
                "status": "success",
                "duration_ms": duration_ms,
                "tokens": tokens,
                "request_id": request_id,
            },
        )
        logger.info(
            "[trace:%s] LLM %s 完成，耗时 %dms，tokens=%s",
            request_id,
            name,
            duration_ms,
            tokens,
        )
        return response

    return observe_model


def build_tool_observer(clock: Callable[[], float] = perf_counter):
    @wrap_tool_call
    async def observe_tool(request, handler):
        step_id = next_step_id(request.runtime)
        name = request.tool_call["name"]
        request_id = request.runtime.context.get("request_id", "")
        emit_trace(
            request.runtime,
            {
                "type": "trace",
                "phase": "start",
                "step_id": step_id,
                "kind": "tool",
                "name": name,
                "status": "running",
                "request_id": request_id,
            },
        )
        started = clock()
        try:
            result = await handler(request)
        except Exception:
            duration_ms = round((clock() - started) * 1000)
            emit_trace(
                request.runtime,
                {
                    "type": "trace",
                    "phase": "end",
                    "step_id": step_id,
                    "kind": "tool",
                    "name": name,
                    "status": "failed",
                    "duration_ms": duration_ms,
                    "tokens": None,
                    "request_id": request_id,
                },
            )
            logger.error(
                "[trace:%s] TOOL %s 失败，耗时 %dms",
                request_id,
                name,
                duration_ms,
            )
            raise

        if name == "fill_context_for_report":
            request.runtime.context["report"] = True
        duration_ms = round((clock() - started) * 1000)
        emit_trace(
            request.runtime,
            {
                "type": "trace",
                "phase": "end",
                "step_id": step_id,
                "kind": "tool",
                "name": name,
                "status": "success",
                "duration_ms": duration_ms,
                "tokens": None,
                "request_id": request_id,
            },
        )
        logger.info(
            "[trace:%s] TOOL %s 完成，耗时 %dms",
            request_id,
            name,
            duration_ms,
        )
        return result

    return observe_tool
