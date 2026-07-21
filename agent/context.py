"""Per-request context shared with the agent and injected tools."""

from datetime import datetime
from typing import NotRequired, TypedDict

from pydantic import BaseModel, Field, field_validator

from utils.settings import AppSettings


class AgentContext(TypedDict):
    user_id: str
    location: str
    report_month: str
    report: bool
    request_id: NotRequired[str]
    _trace_step: NotRequired[int]


class ChatContextInput(BaseModel):
    user_id: str | None = Field(default=None, min_length=1, max_length=64)
    location: str | None = Field(default=None, min_length=1, max_length=64)
    report_month: str | None = Field(
        default=None,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
    )

    @field_validator("user_id", "location", "report_month", mode="before")
    @classmethod
    def strip_optional_text(cls, value):
        return value.strip() if isinstance(value, str) else value


def resolve_agent_context(
    request_context: ChatContextInput,
    settings: AppSettings,
    now: datetime | None = None,
) -> AgentContext:
    current_month = (now or datetime.now()).strftime("%Y-%m")
    return {
        "user_id": request_context.user_id or settings.demo_user_id,
        "location": request_context.location or settings.demo_location,
        "report_month": (
            request_context.report_month
            or settings.demo_report_month
            or current_month
        ),
        "report": False,
    }
