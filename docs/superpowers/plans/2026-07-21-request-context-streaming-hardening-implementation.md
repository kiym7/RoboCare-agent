# 请求上下文、流式控制与 RAG 幂等性 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为扫地机器人智护台增加 `.env` 配置、请求级工具上下文、可观测 lifespan、服务端超时/取消、独立 SSE 解析器和幂等 RAG 入库。

**Architecture:** 配置在 lifespan 中加载并存入 `app.state`；每个聊天请求解析为独立 `AgentContext`，通过 LangChain `ToolRuntime.context` 注入工具。模型、嵌入、RAG 和 Agent 由默认 lifespan 工厂显式组装；RAG 入库使用同源删除和稳定 ID upsert；浏览器使用独立增量 SSE 解析器。

**Tech Stack:** Python 3.12、FastAPI、Pydantic 2、python-dotenv、LangChain/LangGraph、Chroma、pytest、Node test runner、原生 JavaScript。

---

当前目录不是 Git 仓库，不执行 commit 或 worktree 步骤。

### Task 1: `.env` 与请求上下文模型

**Files:**
- Create: `agent/context.py`
- Create: `utils/settings.py`
- Create: `.env.example`
- Create: `tests/test_settings_context.py`
- Modify: `requirements.txt`

- [ ] 写失败测试，覆盖 `load_dotenv(..., override=False)`、系统环境变量优先、请求字段覆盖、缺省真实月份和月份格式校验。
- [ ] 运行 `python -m pytest tests/test_settings_context.py -q`，确认缺少模块/API。
- [ ] 实现 `AppSettings.from_env()`、`load_environment(path)`、`AgentContext`、`ChatContextInput` 和 `resolve_agent_context()`。
- [ ] `.env.example` 写入 `DASHSCOPE_API_KEY`、`DEMO_USER_ID`、`DEMO_USER_LOCATION`、可选 `DEMO_REPORT_MONTH`、`CHAT_TIMEOUT_SECONDS`；`requirements.txt` 增加 `python-dotenv==1.2.2`。
- [ ] 重跑测试，预期全部通过。

核心接口：

```python
class AgentContext(TypedDict):
    user_id: str
    location: str
    report_month: str
    report: bool

@dataclass(frozen=True)
class AppSettings:
    demo_user_id: str
    demo_location: str
    demo_report_month: str | None
    chat_timeout_seconds: float

def resolve_agent_context(request_context, settings, now=None) -> AgentContext: ...
```

### Task 2: 工具读取请求级 `ToolRuntime.context`

**Files:**
- Create: `tests/test_tool_context.py`
- Modify: `agent/tools/agent_tools.py`
- Modify: `agent/react_agent.py`
- Modify: `prompts/main_prompt.txt`
- Modify: `prompts/report_prompt.txt`

- [ ] 写失败测试：两个不同 runtime 返回不同用户、城市和月份；工具 schema 不包含 `runtime`；报告数据工具使用当前请求上下文。
- [ ] 运行测试确认现有环境变量工具不满足要求。
- [ ] 将工具改为 `create_agent_tools(rag_service)` 工厂；上下文工具和报告数据工具从 `ToolRuntime.context` 读取，不使用进程级随机/可变上下文。
- [ ] `ReactAgent` 接收显式 `chat_model`、`rag_service`，调用 `create_agent(..., context_schema=AgentContext)`；`execute_stream(query, context)` 传入当前请求上下文。
- [ ] 更新提示词，使 `fetch_external_data` 无模型可控用户参数，并继续禁止内部思考/原始工具信息。
- [ ] 重跑工具和 Agent 测试。

### Task 3: lifespan 显式组装与降级健康状态

**Files:**
- Modify: `model/factory.py`
- Modify: `rag/rag_service.py`
- Modify: `rag/vector_store.py`
- Modify: `server.py`
- Modify: `tests/test_server.py`

- [ ] 先扩展失败测试：请求上下文传入 FakeAgent；默认字段兼容；失败 factory 不阻断应用且 `/api/health` 返回 HTTP 503 degraded；导入 server 不加载 `model.factory`。
- [ ] 运行服务测试确认失败。
- [ ] 删除 `model.factory` 的模块级 `chat_model/embed_model`；RAG 与向量服务构造函数接受显式模型。
- [ ] lifespan 先加载 `.env` 和设置，再调用默认工厂创建聊天模型、嵌入模型、RAG 和 Agent；捕获初始化异常并设置安全 `startup_error`。
- [ ] `ChatRequest` 增加可选 `context`，兼容只有 `query` 的旧请求；健康接口按 ready 状态返回 200/503。
- [ ] 重跑服务测试。

### Task 4: 服务端超时、取消和断开检测

**Files:**
- Create: `tests/test_stream_control.py`
- Modify: `server.py`

- [ ] 写失败测试：超时产生安全错误和 `[DONE]`；断开时不消费 Agent；生成器关闭时调用底层异步流 `aclose`；内部异常不泄露。
- [ ] 运行测试确认超时参数和关闭行为缺失。
- [ ] 用 `asyncio.timeout(timeout_seconds)` 包裹生成；循环前后调用 `is_disconnected`；`finally` 中关闭底层异步生成器；保留 `CancelledError` 传播。
- [ ] 重跑流控制和服务测试。

### Task 5: 独立增量 SSE 解析器

**Files:**
- Create: `static/sse_parser.js`
- Create: `tests/sse_parser.test.js`
- Create: `tests/test_sse_parser_runner.py`
- Modify: `static/index.html`
- Modify: `server.py`
- Modify: `tests/test_frontend.py`

- [ ] 先创建 Node 失败测试，覆盖跨分片、同分片多事件、CRLF、多 `data:` 行和 `[DONE]`。
- [ ] 运行 `node --test tests/sse_parser.test.js` 确认模块缺失。
- [ ] 实现无依赖 `SseParser`，同时支持浏览器全局和 CommonJS。
- [ ] FastAPI 挂载 `/static`；前端加载 `/static/sse_parser.js` 并替换手写 `buffer.split` 逻辑。
- [ ] pytest runner 调用 Node 测试，使 `python -m pytest` 包含 JS SSE 验证。
- [ ] 运行 Node、前端和服务测试。

### Task 6: RAG 入库幂等性

**Files:**
- Create: `tests/test_rag_idempotency.py`
- Modify: `rag/vector_store.py`

- [ ] 写 FakeVectorStore/FakeSplitter 失败测试：同一来源重复入库记录数不增长；内容缩短后旧切片消失；ID 在重复调用间稳定。
- [ ] 运行测试确认缺少 `upsert_source_documents`。
- [ ] 实现规范化 `source_id`、稳定 chunk ID、同源 `delete(where=...)` 和 `add_documents(..., ids=...)`。
- [ ] `load_document` 使用新 upsert 流程，不再依赖 MD5 清单保证正确性；保留旧文件不删除。
- [ ] 重跑 RAG 测试。

### Task 7: 完整验证与本地启动

**Files:**
- Modify: `docs/superpowers/specs/2026-07-21-request-context-streaming-hardening-design.md`（仅在实现偏差需要同步时）

- [ ] 运行 `python -m pytest -q`，预期 Python 与 Node 包装测试全部通过。
- [ ] 运行 `node --test tests/sse_parser.test.js`，预期全部通过。
- [ ] 运行 Python AST 与前端 JavaScript 语法检查。
- [ ] 检查 `import server` 后 `model.factory`、`rag.rag_service` 不在 `sys.modules`。
- [ ] 使用 FakeAgent 启动应用，验证健康状态、静态解析器和旧请求兼容。
- [ ] 使用真实本地 lifespan 启动 8502，验证 `/api/health` 可观测并交付预览地址。
