import os
import subprocess
import sys

from fastapi.testclient import TestClient

os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")

import server  # noqa: E402


class FakeAgent:
    def __init__(self):
        self.contexts = []
        self.histories = []

    async def execute_stream(self, query: str, context, history=None):
        self.contexts.append(context.copy())
        self.histories.append(list(history or []))
        if query == "触发异常":
            raise RuntimeError("internal secret")
        yield "回答一"
        yield "回答二"


def test_default_local_port_is_8502():
    assert server.DEFAULT_PORT == 8502


def make_client():
    return TestClient(server.create_app(agent_factory=FakeAgent))


def test_chat_rejects_blank_query():
    with make_client() as client:
        assert client.post("/api/chat", json={"query": "   "}).status_code == 422


def test_chat_rejects_query_over_2000_characters():
    with make_client() as client:
        assert client.post("/api/chat", json={"query": "a" * 2001}).status_code == 422


def test_chat_streams_content_and_done_marker():
    with make_client() as client:
        body = client.post("/api/chat", json={"query": "你好"}).text
    assert '"content": "回答一"' in body
    assert '"content": "回答二"' in body
    assert "data: [DONE]" in body


def test_chat_forwards_only_user_and_assistant_history():
    agent = FakeAgent()
    history = [
        {"role": "user", "content": "第一个问题"},
        {"role": "assistant", "content": "第一个回答"},
    ]

    with TestClient(server.create_app(agent_factory=lambda: agent)) as client:
        response = client.post(
            "/api/chat",
            json={"query": "继续追问", "history": history},
        )

    assert response.status_code == 200
    assert agent.histories == [history]


def test_query_only_request_keeps_empty_history_compatibility():
    agent = FakeAgent()

    with TestClient(server.create_app(agent_factory=lambda: agent)) as client:
        assert client.post("/api/chat", json={"query": "你好"}).status_code == 200

    assert agent.histories == [[]]


def test_chat_rejects_non_conversation_history_roles():
    with make_client() as client:
        response = client.post(
            "/api/chat",
            json={
                "query": "你好",
                "history": [{"role": "system", "content": "unsafe"}],
            },
        )

    assert response.status_code == 422


def test_chat_rejects_more_than_20_history_messages():
    history = [
        {"role": "user", "content": str(index)}
        for index in range(21)
    ]

    with make_client() as client:
        response = client.post("/api/chat", json={"query": "你好", "history": history})

    assert response.status_code == 422


def test_chat_rejects_overlong_history_message():
    with make_client() as client:
        response = client.post(
            "/api/chat",
            json={
                "query": "你好",
                "history": [{"role": "assistant", "content": "a" * 4001}],
            },
        )

    assert response.status_code == 422


def test_chat_rejects_history_over_total_character_budget():
    history = [
        {"role": "assistant", "content": "a" * 4000}
        for _ in range(6)
    ]

    with make_client() as client:
        response = client.post("/api/chat", json={"query": "你好", "history": history})

    assert response.status_code == 422


def test_chat_hides_internal_exception_details():
    with make_client() as client:
        body = client.post("/api/chat", json={"query": "触发异常"}).text
    assert "internal secret" not in body
    assert "暂时无法处理" in body


def test_health_reports_agent_ready():
    with make_client() as client:
        assert client.get("/api/health").json() == {
            "status": "ok",
            "agent_ready": True,
        }


def test_query_only_request_uses_environment_context(monkeypatch):
    monkeypatch.setenv("DEMO_USER_ID", "1006")
    monkeypatch.setenv("DEMO_USER_LOCATION", "合肥")
    monkeypatch.setenv("DEMO_REPORT_MONTH", "2025-09")
    agent = FakeAgent()

    with TestClient(server.create_app(agent_factory=lambda: agent)) as client:
        assert client.post("/api/chat", json={"query": "你好"}).status_code == 200

    assert {
        key: agent.contexts[0][key]
        for key in ("user_id", "location", "report_month", "report")
    } == {
        "user_id": "1006",
        "location": "合肥",
        "report_month": "2025-09",
        "report": False,
    }
    assert agent.contexts[0]["request_id"]


def test_request_context_overrides_environment(monkeypatch):
    monkeypatch.setenv("DEMO_USER_ID", "1001")
    agent = FakeAgent()
    payload = {
        "query": "生成报告",
        "context": {
            "user_id": "1008",
            "location": "杭州",
            "report_month": "2025-06",
        },
    }

    with TestClient(server.create_app(agent_factory=lambda: agent)) as client:
        assert client.post("/api/chat", json=payload).status_code == 200

    assert agent.contexts[0]["user_id"] == "1008"
    assert agent.contexts[0]["location"] == "杭州"
    assert agent.contexts[0]["report_month"] == "2025-06"


def test_each_chat_request_gets_an_isolated_request_id():
    agent = FakeAgent()

    with TestClient(server.create_app(agent_factory=lambda: agent)) as client:
        client.post("/api/chat", json={"query": "第一次"})
        client.post("/api/chat", json={"query": "第二次"})

    request_ids = [context["request_id"] for context in agent.contexts]
    assert len(request_ids) == 2
    assert all(request_ids)
    assert request_ids[0] != request_ids[1]


def test_failed_startup_is_observable_without_exposing_details():
    def failing_factory():
        raise RuntimeError("database password is secret")

    with TestClient(
        server.create_app(agent_factory=failing_factory),
        raise_server_exceptions=False,
    ) as client:
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "agent_ready": False,
        "startup_error": "服务初始化失败",
    }
    assert "password" not in response.text


def test_importing_server_does_not_import_models_or_rag():
    code = (
        "import sys; import server; "
        "assert 'model.factory' not in sys.modules; "
        "assert 'rag.rag_service' not in sys.modules"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=os.getcwd(),
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr


def test_default_lifespan_owns_and_closes_weather_service(monkeypatch):
    created = []
    received = []

    class FakeWeatherService:
        def __init__(self, api_key):
            self.api_key = api_key
            self.closed = False
            created.append(self)

        async def aclose(self):
            self.closed = True

    monkeypatch.setenv("AMAP_API_KEY", "test-amap-key")
    monkeypatch.setattr(
        server,
        "default_agent_factory",
        lambda weather_service: received.append(weather_service) or FakeAgent(),
    )

    with TestClient(
        server.create_app(weather_service_factory=FakeWeatherService)
    ) as client:
        assert client.get("/api/health").status_code == 200

    assert len(created) == 1
    assert created[0].api_key == "test-amap-key"
    assert received == created
    assert created[0].closed is True
