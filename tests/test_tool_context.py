import json
from types import SimpleNamespace

import pytest

from agent.tools import agent_tools


class FakeRag:
    def rag_summarize(self, query: str) -> str:
        return f"rag:{query}"


class FakeWeatherService:
    def __init__(self):
        self.cities = []

    async def get_current_weather(self, city: str) -> str:
        self.cities.append(city)
        return f"实时:{city}"


def tools_by_name(records=None):
    records = records or {
        "1001": {"2025-12": {"清洁效率": "85%"}},
        "1002": {"2025-11": {"清洁效率": "92%"}},
    }
    tools = agent_tools.create_agent_tools(FakeRag(), lambda: records)
    return {item.name: item for item in tools}


def runtime(user_id: str, location: str, report_month: str):
    return SimpleNamespace(
        context={
            "user_id": user_id,
            "location": location,
            "report_month": report_month,
            "report": False,
        }
    )


def test_context_tools_are_isolated_per_request():
    tools = tools_by_name()
    first = runtime("1001", "深圳", "2025-12")
    second = runtime("1002", "杭州", "2025-11")

    assert tools["get_user_id"].func(runtime=first) == "1001"
    assert tools["get_user_id"].func(runtime=second) == "1002"
    assert tools["get_user_location"].func(runtime=first) == "深圳"
    assert tools["get_current_month"].func(runtime=second) == "2025-11"


def test_runtime_is_hidden_from_model_tool_schema():
    tools = tools_by_name()

    assert "runtime" not in tools["get_user_id"].args
    assert "runtime" not in tools["fetch_external_data"].args


def test_report_data_comes_from_current_request_context():
    tools = tools_by_name()
    first = runtime("1001", "深圳", "2025-12")
    second = runtime("1002", "杭州", "2025-11")

    first_record = json.loads(tools["fetch_external_data"].func(runtime=first))
    second_record = json.loads(tools["fetch_external_data"].func(runtime=second))

    assert first_record["清洁效率"] == "85%"
    assert second_record["清洁效率"] == "92%"


@pytest.mark.asyncio
async def test_weather_tool_uses_injected_async_service():
    weather = FakeWeatherService()
    tools = {
        item.name: item
        for item in agent_tools.create_agent_tools(
            FakeRag(),
            weather_service=weather,
        )
    }

    result = await tools["get_weather"].ainvoke({"city": "杭州"})

    assert result == "实时:杭州"
    assert weather.cities == ["杭州"]
