"""扫地机器人智护台 FastAPI 服务：静态页面与 SSE 流式聊天。"""

import asyncio
import json
import logging
import os
import random
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from typing import Any, Literal
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from agent.context import ChatContextInput, resolve_agent_context
from agent.resilience import (
    RetryPolicy,
    is_retryable_llm_error,
    retry_delay_seconds,
    retry_reason,
)
from agent.tools.amap_weather import AmapWeatherService
from utils.settings import AppSettings, load_environment


logger = logging.getLogger(__name__)
ROOT_DIR = Path(__file__).parent
API_KEY_FILE = ROOT_DIR / "API.txt"
STATIC_DIR = ROOT_DIR / "static"
DEFAULT_PORT = 8502


def configure_api_key() -> None:
    """Configure DashScope, keeping API.txt only as a local compatibility path."""
    if os.getenv("DASHSCOPE_API_KEY"):
        return
    if not API_KEY_FILE.is_file():
        logger.warning("未设置 DASHSCOPE_API_KEY，真实 Agent 启动可能失败")
        return

    key = API_KEY_FILE.read_text(encoding="utf-8").strip()
    if key:
        os.environ["DASHSCOPE_API_KEY"] = key
        logger.warning(
            "已从 API.txt 加载本地密钥；该兼容方式已弃用，请改用环境变量"
        )


def default_agent_factory(weather_service=None):
    from agent.react_agent import ReactAgent
    from model.factory import ChatModelFactory, EmbeddingsFactory
    from rag.rag_service import RagSummarizeService

    chat_model = ChatModelFactory().generator()
    embedding_model = EmbeddingsFactory().generator()
    rag_service = RagSummarizeService(chat_model, embedding_model)
    return ReactAgent(
        chat_model=chat_model,
        rag_service=rag_service,
        weather_service=weather_service,
    )


class ChatMessageInput(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content", mode="before")
    @classmethod
    def strip_content(cls, value):
        return value.strip() if isinstance(value, str) else value


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    context: ChatContextInput = Field(default_factory=ChatContextInput)
    history: list[ChatMessageInput] = Field(default_factory=list, max_length=20)

    @field_validator("query", mode="before")
    @classmethod
    def strip_query(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("history")
    @classmethod
    def validate_history_character_budget(cls, value):
        if sum(len(message.content) for message in value) > 20000:
            raise ValueError("历史消息总长度不能超过 20000 个字符")
        return value


async def sse_generator(
    agent: Any,
    query: str,
    context: dict[str, Any],
    is_disconnected: Callable[[], Awaitable[bool]] | None = None,
    timeout_seconds: float = 90,
    clock: Callable[[], float] = perf_counter,
    history: list[dict[str, str]] | None = None,
    retry_policy: RetryPolicy | None = None,
    random_source: Callable[[], float] = random.random,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> AsyncIterator[str]:
    started = clock()
    total_tokens = 0
    completed_steps = 0
    retries = 0
    public_content_started = False
    policy = retry_policy or RetryPolicy()
    base_context = dict(context)
    request_id = str(base_context.get("request_id", ""))

    def summary(status: str) -> dict[str, Any]:
        return {
            "type": "trace",
            "phase": "summary",
            "status": status,
            "duration_ms": round((clock() - started) * 1000),
            "tokens": total_tokens or None,
            "steps": completed_steps,
            "retries": retries,
        }

    def encode(payload: dict[str, Any]) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    def account(event: dict[str, Any]) -> None:
        nonlocal completed_steps, total_tokens
        if event.get("type") == "trace" and event.get("phase") == "end":
            completed_steps += 1
            if isinstance(event.get("tokens"), int):
                total_tokens += event["tokens"]

    try:
        async with asyncio.timeout(timeout_seconds):
            while True:  # one fresh Agent stream per attempt
                stream = None
                pending_events: list[dict[str, Any]] = []
                try:
                    attempt_context = dict(base_context)
                    if history:
                        stream = agent.execute_stream(
                            query,
                            attempt_context,
                            history,
                        )
                    else:
                        stream = agent.execute_stream(query, attempt_context)

                    while True:
                        if (
                            is_disconnected is not None
                            and await is_disconnected()
                        ):
                            return
                        try:
                            chunk = await anext(stream)
                        except StopAsyncIteration:
                            break
                        if (
                            is_disconnected is not None
                            and await is_disconnected()
                        ):
                            return
                        if isinstance(chunk, str):
                            event = {"type": "content", "content": chunk}
                        elif (
                            isinstance(chunk, dict)
                            and chunk.get("type") in {"content", "trace"}
                        ):
                            event = chunk
                        else:
                            continue

                        if (
                            event.get("type") == "content"
                            and not event.get("content")
                        ):
                            continue
                        if not public_content_started:
                            if event.get("type") == "trace":
                                pending_events.append(event)
                                continue
                            for pending in pending_events:
                                account(pending)
                                yield encode(pending)
                            pending_events.clear()
                            public_content_started = True

                        account(event)
                        yield encode(event)

                    if not public_content_started:
                        for pending in pending_events:
                            account(pending)
                            yield encode(pending)
                    break
                except asyncio.CancelledError:
                    raise
                except Exception as error:
                    if (
                        public_content_started
                        or not is_retryable_llm_error(error)
                        or retries >= policy.max_retries
                    ):
                        raise
                    if (
                        is_disconnected is not None
                        and await is_disconnected()
                    ):
                        return
                    close = getattr(stream, "aclose", None)
                    if close is not None:
                        await close()
                        stream = None
                    delay = retry_delay_seconds(
                        policy,
                        retry_index=retries,
                        random_value=random_source(),
                    )
                    retries += 1
                    logger.warning(
                        "[trace:%s] LLM 暂时失败，重试 %d/%d，原因=%s，等待=%dms",
                        request_id,
                        retries,
                        policy.max_retries,
                        retry_reason(error),
                        round(delay * 1000),
                    )
                    await sleep(delay)
                    if (
                        is_disconnected is not None
                        and await is_disconnected()
                    ):
                        return
                finally:
                    close = getattr(stream, "aclose", None)
                    if close is not None:
                        await close()
        yield encode(summary("success"))
        yield "data: [DONE]\n\n"
    except TimeoutError:
        logger.warning("聊天流执行超时（%.1f 秒）", timeout_seconds)
        yield encode({"error": "处理超时，请缩短问题后重试"})
        yield encode(summary("timeout"))
        yield "data: [DONE]\n\n"
    except asyncio.CancelledError:
        raise
    except Exception as error:
        logger.error(
            "[trace:%s] 聊天流执行失败，原因=%s",
            request_id,
            retry_reason(error),
        )
        if public_content_started:
            yield encode(
                {
                    "error": "连接短暂中断，当前内容已保留，可以继续追问",
                    "partial": True,
                }
            )
            yield encode(summary("partial"))
        else:
            yield encode({"error": "服务暂时无法处理，请稍后再试"})
            yield encode(summary("failed"))
        yield "data: [DONE]\n\n"


def create_app(
    agent_factory: Callable[[], Any] | None = None,
    env_file: str | Path = ROOT_DIR / ".env",
    weather_service_factory: Callable[[str | None], Any] = AmapWeatherService,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.agent = None
        application.state.settings = None
        application.state.weather_service = None
        application.state.startup_error = None
        try:
            load_environment(env_file)
            settings = AppSettings.from_env()
            configure_api_key()
            application.state.settings = settings
            if agent_factory is None:
                weather_service = weather_service_factory(settings.amap_api_key)
                application.state.weather_service = weather_service
                application.state.agent = default_agent_factory(weather_service)
            else:
                application.state.agent = agent_factory()
        except Exception:
            logger.exception("服务初始化失败")
            application.state.startup_error = "服务初始化失败"
        try:
            yield
        finally:
            weather_service = getattr(
                application.state,
                "weather_service",
                None,
            )
            if weather_service is not None:
                await weather_service.aclose()
            application.state.agent = None
            application.state.weather_service = None

    application = FastAPI(
        title="扫地机器人智护台",
        lifespan=lifespan,
    )
    application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/api/health")
    async def health(request: Request):
        ready = getattr(request.app.state, "agent", None) is not None
        content = {"status": "ok" if ready else "degraded", "agent_ready": ready}
        if not ready:
            content["startup_error"] = (
                getattr(request.app.state, "startup_error", None)
                or "服务初始化失败"
            )
        return JSONResponse(content, status_code=200 if ready else 503)

    @application.get("/", response_class=HTMLResponse)
    async def index():
        index_path = STATIC_DIR / "index.html"
        if not index_path.is_file():
            return HTMLResponse("<h1>前端页面未找到</h1>", status_code=404)
        return HTMLResponse(index_path.read_text(encoding="utf-8"))

    @application.post("/api/chat")
    async def chat(payload: ChatRequest, request: Request):
        agent = getattr(request.app.state, "agent", None)
        settings = getattr(request.app.state, "settings", None)
        if agent is None or settings is None:
            error = json.dumps({"error": "服务尚未就绪"}, ensure_ascii=False)

            async def unavailable():
                yield f"data: {error}\n\n"
                yield "data: [DONE]\n\n"

            stream = unavailable()
        else:
            agent_context = resolve_agent_context(payload.context, settings)
            agent_context["request_id"] = uuid4().hex
            stream = sse_generator(
                agent,
                payload.query,
                agent_context,
                request.is_disconnected,
                settings.chat_timeout_seconds,
                history=[message.model_dump() for message in payload.history],
                retry_policy=RetryPolicy(
                    max_retries=settings.llm_max_retries,
                    base_delay_ms=settings.llm_retry_base_delay_ms,
                    max_delay_ms=settings.llm_retry_max_delay_ms,
                ),
            )

        return StreamingResponse(
            stream,
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    print("\n  扫地机器人智护台已启动")
    print(f"  打开浏览器访问: http://localhost:{DEFAULT_PORT}\n")
    uvicorn.run(app, host="0.0.0.0", port=DEFAULT_PORT)
