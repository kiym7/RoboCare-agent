import logging
from types import SimpleNamespace

import pytest
from langchain_core.messages import ToolMessage

from agent.tools.middleware import monitor_tool


@pytest.mark.asyncio
async def test_monitor_tool_supports_async_agent_execution():
    runtime = SimpleNamespace(context={"report": False})
    request = SimpleNamespace(
        tool_call={"name": "get_weather", "args": {"city": "杭州"}},
        runtime=runtime,
    )

    async def handler(_request):
        return ToolMessage(content="晴天", tool_call_id="call-1")

    result = await monitor_tool.awrap_tool_call(request, handler)

    assert result.content == "晴天"


@pytest.mark.asyncio
async def test_monitor_tool_does_not_log_tool_arguments(caplog):
    secret = "private-tool-argument-9274"
    runtime = SimpleNamespace(context={"report": False})
    request = SimpleNamespace(
        tool_call={"name": "get_weather", "args": {"city": secret}},
        runtime=runtime,
    )

    async def handler(_request):
        return ToolMessage(content="晴天", tool_call_id="call-private")

    caplog.set_level(logging.DEBUG, logger="agent")
    await monitor_tool.awrap_tool_call(request, handler)

    assert secret not in caplog.text


@pytest.mark.asyncio
async def test_async_monitor_updates_report_context():
    runtime = SimpleNamespace(context={"report": False})
    request = SimpleNamespace(
        tool_call={"name": "fill_context_for_report", "args": {}},
        runtime=runtime,
    )

    async def handler(_request):
        return ToolMessage(content="ready", tool_call_id="call-2")

    await monitor_tool.awrap_tool_call(request, handler)

    assert runtime.context["report"] is True
