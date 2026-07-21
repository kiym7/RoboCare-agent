"""Environment-backed application settings."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def load_environment(path: str | Path) -> bool:
    """Load a local .env without replacing existing process variables."""
    return load_dotenv(dotenv_path=Path(path), override=False)


def environment_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} 必须是整数") from exc


@dataclass(frozen=True)
class AppSettings:
    demo_user_id: str
    demo_location: str
    demo_report_month: str | None
    chat_timeout_seconds: float
    amap_api_key: str | None = None
    llm_max_retries: int = 2
    llm_retry_base_delay_ms: int = 300
    llm_retry_max_delay_ms: int = 1200

    @classmethod
    def from_env(cls) -> "AppSettings":
        timeout = float(os.getenv("CHAT_TIMEOUT_SECONDS", "90"))
        if timeout <= 0:
            raise ValueError("CHAT_TIMEOUT_SECONDS 必须大于 0")

        llm_max_retries = environment_int("LLM_MAX_RETRIES", 2)
        llm_retry_base_delay_ms = environment_int(
            "LLM_RETRY_BASE_DELAY_MS",
            300,
        )
        llm_retry_max_delay_ms = environment_int(
            "LLM_RETRY_MAX_DELAY_MS",
            1200,
        )
        if llm_max_retries < 0:
            raise ValueError("LLM_MAX_RETRIES 必须大于或等于 0")
        if llm_retry_base_delay_ms < 0:
            raise ValueError("LLM_RETRY_BASE_DELAY_MS 必须大于或等于 0")
        if llm_retry_max_delay_ms < llm_retry_base_delay_ms:
            raise ValueError(
                "LLM_RETRY_MAX_DELAY_MS 必须大于或等于 LLM_RETRY_BASE_DELAY_MS"
            )

        report_month = os.getenv("DEMO_REPORT_MONTH")
        if report_month is not None:
            report_month = report_month.strip() or None

        amap_api_key = os.getenv("AMAP_API_KEY")
        if amap_api_key is not None:
            amap_api_key = amap_api_key.strip() or None

        return cls(
            demo_user_id=os.getenv("DEMO_USER_ID", "1001").strip() or "1001",
            demo_location=os.getenv("DEMO_USER_LOCATION", "深圳").strip() or "深圳",
            demo_report_month=report_month,
            chat_timeout_seconds=timeout,
            amap_api_key=amap_api_key,
            llm_max_retries=llm_max_retries,
            llm_retry_base_delay_ms=llm_retry_base_delay_ms,
            llm_retry_max_delay_ms=llm_retry_max_delay_ms,
        )
