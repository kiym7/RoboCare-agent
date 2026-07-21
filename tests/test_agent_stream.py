import os

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage

os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")

from agent import react_agent  # noqa: E402


@pytest.mark.asyncio
async def test_public_stream_only_yields_ai_text():
    async def events():
        yield AIMessageChunk(content="正在检查"), {"langgraph_node": "model"}
        yield ToolMessage(content="secret tool result", tool_call_id="call-1"), {
            "langgraph_node": "tools"
        }
        yield AIMessageChunk(content="完成"), {"langgraph_node": "model"}

    chunks = [chunk async for chunk in react_agent.iter_public_content(events())]

    assert chunks == ["正在检查", "完成"]
    assert "secret" not in "".join(chunks)


@pytest.mark.asyncio
async def test_public_stream_accepts_complete_ai_message():
    async def events():
        yield AIMessage(content="完整模型回答"), {"langgraph_node": "model"}

    chunks = [chunk async for chunk in react_agent.iter_public_content(events())]

    assert chunks == ["完整模型回答"]


@pytest.mark.asyncio
async def test_public_events_interleave_trace_and_assistant_content():
    async def events():
        yield "custom", {
            "type": "trace",
            "phase": "start",
            "step_id": 1,
        }
        yield "messages", (
            AIMessageChunk(content="正在检查"),
            {"langgraph_node": "model"},
        )
        yield "messages", (
            ToolMessage(content="secret tool result", tool_call_id="call-1"),
            {"langgraph_node": "tools"},
        )
        yield "custom", {
            "type": "trace",
            "phase": "end",
            "step_id": 1,
        }

    public = [
        event async for event in react_agent.iter_public_events(events())
    ]

    assert public == [
        {"type": "trace", "phase": "start", "step_id": 1},
        {"type": "content", "content": "正在检查"},
        {"type": "trace", "phase": "end", "step_id": 1},
    ]
    assert "secret" not in str(public)


@pytest.mark.asyncio
async def test_execute_stream_orders_history_before_current_query():
    class CapturingCompiledAgent:
        def __init__(self):
            self.input_dict = None

        async def astream(self, input_dict, **_kwargs):
            self.input_dict = input_dict
            if False:
                yield None

    compiled = CapturingCompiledAgent()
    agent = react_agent.ReactAgent(compiled_agent=compiled)
    history = [
        {"role": "user", "content": "第一个问题"},
        {"role": "assistant", "content": "第一个回答"},
    ]

    events = [
        event
        async for event in agent.execute_stream(
            "当前问题",
            {"user_id": "1", "location": "深圳", "report_month": "2026-07", "report": False},
            history=history,
        )
    ]

    assert events == []
    assert compiled.input_dict == {
        "messages": [
            *history,
            {"role": "user", "content": "当前问题"},
        ]
    }
