# 请求上下文、流式控制与 RAG 幂等性设计

## 目标

在“扫地机器人智护台”现有本地应用上补齐配置、请求上下文、启动可观测性、流式控制和 RAG 入库可靠性。保持现有 `/api/chat` 地址和仅包含 `query` 的请求兼容。

## 配置与 `.env`

- FastAPI lifespan 启动时调用 `load_dotenv(project_root / ".env", override=False)`。
- 操作系统环境变量优先于 `.env`。
- `DASHSCOPE_API_KEY` 从环境变量读取；现有 `API.txt` 只作为兼容回退，并记录弃用警告。
- 新增 `.env.example`，包含非敏感示例值和注释。
- `CHAT_TIMEOUT_SECONDS` 默认 90 秒，必须是正数。

## 请求级上下文

`POST /api/chat` 接受以下兼容格式：

```json
{
  "query": "生成使用报告",
  "context": {
    "user_id": "1001",
    "location": "深圳",
    "report_month": "2025-12"
  }
}
```

- `context` 整体可省略，每个字段也可省略。
- `user_id` 和 `location` 的缺省值从环境变量 `DEMO_USER_ID`、`DEMO_USER_LOCATION` 获取。
- `report_month` 优先使用请求值，其次使用 `DEMO_REPORT_MONTH`；两者都没有时使用系统真实当前月份，格式为 `YYYY-MM`。
- 服务端把完整上下文传给 `ReactAgent.execute_stream`。
- Agent 使用 `context_schema` 声明上下文，工具通过 `ToolRuntime.context` 获取字段；运行时参数不会出现在模型可调用参数中。
- 报告提示词继续要求先获得用户 ID 和报告月份，但这两个工具只读取当前请求上下文，不再使用随机或进程级可变状态。

## 生命周期与启动状态

- `server.py` 模块导入不创建模型、向量库、RAG 或 Agent。
- 默认 lifespan 工厂按顺序创建聊天模型、嵌入模型、RAG 服务和 Agent，并显式注入依赖。
- 初始化成功时健康接口返回 `status=ok`、`agent_ready=true`。
- 初始化失败时记录完整服务端异常，应用保持运行；健康接口返回 HTTP 503、`status=degraded`、`agent_ready=false` 和不含密钥/堆栈的错误摘要。
- Agent 未就绪时聊天接口返回安全的 SSE 错误事件和 `[DONE]`。

## 异步流、取消与超时

- Agent 使用 LangGraph `astream(..., stream_mode="messages")`。
- 公开流只允许助手文本块，工具消息、工具参数和内部分析不进入 SSE。
- SSE 生成器在等待和发送过程中检查客户端断开。
- 整个生成过程由 `asyncio.timeout(CHAT_TIMEOUT_SECONDS)` 约束。
- 超时向客户端返回统一的“处理超时”错误；其他异常返回统一服务错误，详细信息只记录在服务端。
- 浏览器使用 `AbortController` 停止请求；ASGI 取消会关闭异步生成器。

## SSE 解析

- 将增量 SSE 帧解析提取为 `static/sse_parser.js`。
- 解析器保留跨网络分片的半帧，支持一个分片包含多个事件，兼容 `\n\n` 和 `\r\n\r\n`，并组合多个 `data:` 行。
- 前端只处理完整事件；`[DONE]` 结束读取。
- FastAPI 挂载 `/static`，供页面加载独立解析器。

## RAG 入库幂等性

- `VectorStoreService` 不在模块导入时加载嵌入模型，构造函数接受显式 `embedding_model`。
- 每个来源文件使用规范化绝对路径生成稳定 `source_id`。
- 每个切片使用 `source_id + chunk_index` 生成稳定向量 ID。
- 入库前删除相同 `source_id` 的已有切片，再用稳定 ID upsert 新切片。
- 同一文件重复入库后向量数量不增长；文件内容缩短时旧的多余切片也被清理。
- 旧 `md5.text` 不再作为正确性的唯一依据，但文件暂不删除。

## 测试

新增或扩展测试覆盖：

1. `.env` 加载且系统环境变量优先。
2. 上下文字段默认值、请求覆盖和真实当前月份。
3. 工具从 `ToolRuntime.context` 读取值，且运行时参数不暴露给模型 schema。
4. lifespan 成功和失败健康状态。
5. SSE 正常完成、超时、异常脱敏和客户端断开。
6. JavaScript SSE 跨分片、多事件、CRLF 和 `[DONE]` 解析。
7. 同一来源重复 RAG 入库不增加记录，更新后无旧切片。
8. 导入 `server.py` 不加载模型工厂。

## 不在本次范围

- 公网鉴权、限流和持久化会话历史。
- 更换模型供应商或重做检索排序。
- 自动迁移或删除现有 `API.txt`、`md5.text` 和 Chroma 数据库。

## 验收标准

1. 只发送 `query` 的旧前端请求仍可使用。
2. 不提供月份时返回系统真实当前月份，不再随机返回 2025 年月份。
3. 两个并发请求的用户上下文互不污染。
4. 模型、RAG 和 Agent 只在 lifespan 中创建，启动失败可通过健康接口观察。
5. 生成可由浏览器取消，服务端有超时和断开处理。
6. 工具结果、内部分析和原始异常不会出现在浏览器 SSE 中。
7. RAG 重复入库保持幂等。
8. Python 与 JavaScript 测试均通过，测试不调用 DashScope 网络。
