import csv
import json
from pathlib import Path
from typing import Any, Callable

from langchain.tools import ToolRuntime
from langchain_core.tools import BaseTool, tool

from agent.context import AgentContext
from utils.config_handler import agent_conf
from utils.logger_handler import logger
from utils.path_tool import get_abs_path


Records = dict[str, dict[str, dict[str, str]]]
_external_data: Records | None = None


def load_external_data(path: str | Path) -> Records:
    result: Records = {}
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            user_id = row["用户ID"]
            month = row["时间"]
            result.setdefault(user_id, {})[month] = {
                "特征": row["特征"],
                "清洁效率": row["清洁效率"],
                "耗材": row["耗材"],
                "对比": row["对比"],
            }
    return result


def get_external_data() -> Records:
    global _external_data
    if _external_data is None:
        path = Path(get_abs_path(agent_conf["external_data_path"]))
        if not path.is_file():
            raise FileNotFoundError(f"外部数据文件 {path} 不存在")
        _external_data = load_external_data(path)
    return _external_data


def create_agent_tools(
    rag_service: Any,
    records_provider: Callable[[], Records] = get_external_data,
    weather_service: Any = None,
) -> list[BaseTool]:
    """Build tools bound to services while reading identity from each request."""

    @tool(description="从向量存储中检索扫地机器人相关参考资料")
    def rag_summarize(query: str) -> str:
        return rag_service.rag_summarize(query)

    @tool(description="获取指定城市的高德实时天气")
    async def get_weather(city: str) -> str:
        if weather_service is None:
            return "实时天气暂时不可用，请稍后再试。"
        return await weather_service.get_current_weather(city)

    @tool(description="获取当前请求用户所在城市")
    def get_user_location(runtime: ToolRuntime) -> str:
        return runtime.context["location"]

    @tool(description="获取当前请求用户ID")
    def get_user_id(runtime: ToolRuntime) -> str:
        return runtime.context["user_id"]

    @tool(description="获取当前请求的报告月份，格式为YYYY-MM")
    def get_current_month(runtime: ToolRuntime) -> str:
        return runtime.context["report_month"]

    @tool(
        description=(
            "获取当前请求用户在当前报告月份的使用记录，以JSON字符串返回；"
            "未检索到时返回空字符串"
        )
    )
    def fetch_external_data(runtime: ToolRuntime) -> str:
        context: AgentContext = runtime.context
        try:
            record = records_provider()[context["user_id"]][context["report_month"]]
        except KeyError:
            logger.warning(
                "[fetch_external_data] 未检索到用户 %s 在 %s 的使用记录",
                context["user_id"],
                context["report_month"],
            )
            return ""
        return json.dumps(record, ensure_ascii=False)

    @tool(description="报告生成前置工具，无参数；调用后切换到报告场景")
    def fill_context_for_report(runtime: ToolRuntime) -> str:
        runtime.context["report"] = True
        return "报告场景已准备"

    return [
        rag_summarize,
        get_weather,
        get_user_location,
        get_user_id,
        get_current_month,
        fetch_external_data,
        fill_context_for_report,
    ]
