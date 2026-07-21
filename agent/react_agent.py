from collections.abc import AsyncIterable, AsyncIterator
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk

from agent.context import AgentContext
from agent.observability import build_model_observer


async def iter_public_content(
    events: AsyncIterable[tuple[Any, dict[str, Any]]],
) -> AsyncIterator[str]:
    """Yield only public assistant text from a LangGraph message stream."""
    async for message, _metadata in events:
        if (
            isinstance(message, (AIMessage, AIMessageChunk))
            and isinstance(message.content, str)
            and message.content
            and not getattr(message, "tool_calls", None)
        ):
            yield message.content


async def iter_public_events(events: AsyncIterable) -> AsyncIterator[dict[str, Any]]:
    """Yield only safe trace events and public assistant text."""
    async for mode, payload in events:
        if mode == "custom":
            if isinstance(payload, dict) and payload.get("type") == "trace":
                yield payload
            continue
        if mode != "messages":
            continue

        message, _metadata = payload
        if (
            isinstance(message, (AIMessage, AIMessageChunk))
            and isinstance(message.content, str)
            and message.content
            and not getattr(message, "tool_calls", None)
        ):
            yield {"type": "content", "content": message.content}


class ReactAgent:
    def __init__(
        self,
        compiled_agent=None,
        chat_model=None,
        rag_service=None,
        weather_service=None,
    ):
        if compiled_agent is not None:
            self.agent = compiled_agent
            return

        from langchain.agents import create_agent

        from agent.tools.agent_tools import create_agent_tools
        from agent.tools.middleware import (
            log_before_model,
            monitor_tool,
            report_prompt_switch,
        )
        from utils.prompt_loader import load_system_prompts

        if chat_model is None or rag_service is None:
            from model.factory import ChatModelFactory, EmbeddingsFactory
            from rag.rag_service import RagSummarizeService

            chat_model = chat_model or ChatModelFactory().generator()
            if rag_service is None:
                embedding_model = EmbeddingsFactory().generator()
                rag_service = RagSummarizeService(chat_model, embedding_model)

        self.agent = create_agent(
            model=chat_model,
            system_prompt=load_system_prompts(),
            tools=create_agent_tools(
                rag_service,
                weather_service=weather_service,
            ),
            middleware=[
                monitor_tool,
                build_model_observer(),
                log_before_model,
                report_prompt_switch,
            ],
            context_schema=AgentContext,
        )

    async def execute_stream(
        self,
        query: str,
        context: AgentContext,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        input_dict = {
            "messages": [
                *(history or []),
                {"role": "user", "content": query},
            ]
        }
        events = self.agent.astream(
            input_dict,
            stream_mode=["messages", "custom"],
            context=context,
        )
        async for event in iter_public_events(events):
            yield event
