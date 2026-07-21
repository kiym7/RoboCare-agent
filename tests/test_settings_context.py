import importlib
from datetime import datetime

import pytest
from pydantic import ValidationError


def test_dotenv_does_not_override_system_environment(tmp_path, monkeypatch):
    settings_module = importlib.import_module("utils.settings")
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DEMO_USER_ID=from-file\nCHAT_TIMEOUT_SECONDS=12\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEMO_USER_ID", "from-system")
    monkeypatch.delenv("CHAT_TIMEOUT_SECONDS", raising=False)

    settings_module.load_environment(env_file)
    settings = settings_module.AppSettings.from_env()

    assert settings.demo_user_id == "from-system"
    assert settings.chat_timeout_seconds == 12


def test_request_context_overrides_defaults(monkeypatch):
    context_module = importlib.import_module("agent.context")
    settings_module = importlib.import_module("utils.settings")
    settings = settings_module.AppSettings(
        demo_user_id="1001",
        demo_location="深圳",
        demo_report_month="2025-12",
        chat_timeout_seconds=90,
    )
    request_context = context_module.ChatContextInput(
        user_id="1009",
        location="杭州",
        report_month="2025-08",
    )

    resolved = context_module.resolve_agent_context(request_context, settings)

    assert resolved == {
        "user_id": "1009",
        "location": "杭州",
        "report_month": "2025-08",
        "report": False,
    }


def test_missing_report_month_uses_real_current_month():
    context_module = importlib.import_module("agent.context")
    settings_module = importlib.import_module("utils.settings")
    settings = settings_module.AppSettings(
        demo_user_id="1001",
        demo_location="深圳",
        demo_report_month=None,
        chat_timeout_seconds=90,
    )

    resolved = context_module.resolve_agent_context(
        context_module.ChatContextInput(),
        settings,
        now=datetime(2026, 7, 21),
    )

    assert resolved["report_month"] == "2026-07"


def test_report_month_must_use_year_month_format():
    context_module = importlib.import_module("agent.context")

    with pytest.raises(ValidationError):
        context_module.ChatContextInput(report_month="2025-7")


def test_timeout_must_be_positive(monkeypatch):
    settings_module = importlib.import_module("utils.settings")
    monkeypatch.setenv("CHAT_TIMEOUT_SECONDS", "0")

    with pytest.raises(ValueError, match="CHAT_TIMEOUT_SECONDS"):
        settings_module.AppSettings.from_env()


def test_amap_api_key_is_loaded_from_environment(monkeypatch):
    settings_module = importlib.import_module("utils.settings")
    monkeypatch.setenv("AMAP_API_KEY", " test-amap-key ")

    settings = settings_module.AppSettings.from_env()

    assert settings.amap_api_key == "test-amap-key"


def test_retry_settings_use_safe_defaults(monkeypatch):
    for name in (
        "LLM_MAX_RETRIES",
        "LLM_RETRY_BASE_DELAY_MS",
        "LLM_RETRY_MAX_DELAY_MS",
    ):
        monkeypatch.delenv(name, raising=False)

    settings_module = importlib.import_module("utils.settings")
    settings = settings_module.AppSettings.from_env()

    assert settings.llm_max_retries == 2
    assert settings.llm_retry_base_delay_ms == 300
    assert settings.llm_retry_max_delay_ms == 1200


def test_retry_settings_read_environment(monkeypatch):
    monkeypatch.setenv("LLM_MAX_RETRIES", "3")
    monkeypatch.setenv("LLM_RETRY_BASE_DELAY_MS", "125")
    monkeypatch.setenv("LLM_RETRY_MAX_DELAY_MS", "900")

    settings_module = importlib.import_module("utils.settings")
    settings = settings_module.AppSettings.from_env()

    assert (
        settings.llm_max_retries,
        settings.llm_retry_base_delay_ms,
        settings.llm_retry_max_delay_ms,
    ) == (3, 125, 900)


@pytest.mark.parametrize(
    ("values", "invalid_name"),
    [
        ({"LLM_MAX_RETRIES": "-1"}, "LLM_MAX_RETRIES"),
        ({"LLM_RETRY_BASE_DELAY_MS": "-1"}, "LLM_RETRY_BASE_DELAY_MS"),
        (
            {
                "LLM_RETRY_BASE_DELAY_MS": "500",
                "LLM_RETRY_MAX_DELAY_MS": "499",
            },
            "LLM_RETRY_MAX_DELAY_MS",
        ),
    ],
)
def test_retry_settings_reject_invalid_values(monkeypatch, values, invalid_name):
    for name in (
        "LLM_MAX_RETRIES",
        "LLM_RETRY_BASE_DELAY_MS",
        "LLM_RETRY_MAX_DELAY_MS",
    ):
        monkeypatch.delenv(name, raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)

    settings_module = importlib.import_module("utils.settings")
    with pytest.raises(ValueError, match=invalid_name):
        settings_module.AppSettings.from_env()
