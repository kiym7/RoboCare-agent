# 扫地机器人智护台

面向扫地机器人故障诊断、日常保养、使用报告与实时天气查询的智能运维 Agent。

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.139-009688?logo=fastapi&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-1.3-1C3C3C)
![LangGraph](https://img.shields.io/badge/LangGraph-1.2-5B4B8A)
![Qwen](https://img.shields.io/badge/LLM-Qwen3--Max-6C5CE7)
![RAG](https://img.shields.io/badge/RAG-ChromaDB-E67E22)
![Streaming](https://img.shields.io/badge/Streaming-SSE-2E86C1)
![Tests](https://img.shields.io/badge/tests-pytest%20%2B%20node-success)

扫地机器人智护台是一个本地运行的全栈 Agent 项目。它以 Qwen3-Max 为推理模型，通过 LangGraph 编排知识检索、实时天气、用户上下文和使用报告等工具，并使用 FastAPI SSE 将回答增量推送到 Web 界面。
项目不只关注“能够回答”，还覆盖会话隔离、请求级上下文、RAG 等入库、模型调用韧性、取消与断开处理、前后端可观测性以及自动化测试。

## ✨ 核心亮点

- **Agent 工具编排**：基于 LangGraph/ReAct 模式统一调度 RAG、实时天气、用户信息和使用报告工具。
- **可验证的 RAG 链路**：TXT 知识按编号条目入库（810 条），向量检索与 BM25 混合召回（RRF 融合），并有 60 题离线评测集量化效果（见「RAG 评测」）；条目级稳定标识实现幂等入库。
- **真正的流式交互**：后端以异步 SSE 持续推送内容，前端增量解析并按动画帧合并渲染，降低长回答等待感。
- **多会话本地记忆**：浏览器保存并检索历史会话，不同会话相互隔离，新对话不会继承旧会话内容。
- **LLM 调用韧性**：正文输出前对瞬态网络错误进行有限重试；正文开始后发生中断则保留已有内容，避免重复回答。
- **请求级可观测性**：记录并展示模型、工具、耗时、Token、步骤数与自动恢复次数，不向前端暴露内部推理和敏感异常。
- **生命周期与依赖注入**：模型、Agent、RAG 和外部服务在 FastAPI lifespan 中初始化，启动状态可通过健康接口观察。
- **工程化测试**：覆盖接口、SSE、会话记忆、工具、RAG 幂等性、重试、超时、取消、隐私和前端结构。

## ⚙️ 主要功能

| 功能 | 说明 |
|---|---|
| 故障排查 | 根据异常现象组织排查步骤，并结合本地知识库给出建议 |
| 日常保养 | 提供滚刷、滤网、边刷、传感器和耗材维护建议 |
| 使用报告 | 按请求级用户和月份读取本地演示数据，生成使用情况说明 |
| 实时天气 | 通过后端高德 Web 服务 API 查询指定城市实时天气 |
| RAG 知识问答 | 检索 PDF/TXT 知识文档并生成带上下文的回答 |
| 多会话历史 | 支持新建、恢复、搜索和删除本地聊天记录 |
| 会话记忆 | 每次请求携带当前会话最近 10 轮消息，不跨会话共享 |
| 流式生成 | 支持增量回答、停止生成、总超时和客户端断开检测 |
| 运行数据 | 在右侧抽屉展示模型、工具、耗时、Token、步骤和重试次数 |
| LLM 自动恢复 | 对连接超时、连接中断、HTTP 408/429/5xx 等瞬态故障有限重试 |

## 📸 功能展示

<table>
<tr>
  <td align="center"><b>主页工作台与快捷入口</b><br><img src="assets/demo4.png" alt="主页工作台与快捷入口" width="380"></td>
  <td align="center"><b>独立新对话页面</b><br><img src="assets/demo3.png" alt="独立新对话页面" width="380"></td>
  <td align="center"><b>实时天气与连续对话</b><br><img src="assets/demo1.png" alt="实时天气与连续对话" width="380"></td>
</tr>
<tr>
  <td align="center"><b>模型与工具调用可观测性</b><br><img src="assets/demo2.png" alt="模型、工具、耗时与 Token 可观测性" width="380"></td>
  <td align="center"><b>历史会话检索与使用报告</b><br><img src="assets/demo5.png" alt="历史会话检索与使用报告" width="380"></td>
</tr>
</table>

## 🛠️ 技术栈

| 层级 | 技术 | 用途 |
|---|---|---|
| 模型 | Qwen3-Max / DashScope | 对话推理与工具选择 |
| Agent | LangChain、LangGraph | ReAct Agent、工具编排与中间件 |
| API | FastAPI、Uvicorn、Pydantic | 请求校验、生命周期、健康检查和 SSE |
| RAG | ChromaDB、LangChain Chroma、Text Splitters | 文档分片、向量持久化与语义检索 |
| 文档 | PyPDF | PDF/TXT 知识文档加载 |
| 外部服务 | 高德地图 Web 服务 API | 实时天气查询 |
| 前端 | 原生 HTML、CSS、JavaScript | 对话界面、历史记录、流式渲染和运行数据 |
| 测试 | pytest、Node test | 后端、前端模块和隐私回归测试 |

完整版本以 [requirements.txt](requirements.txt) 为准。

## 📁 项目结构

```text
agent/               Agent 核心、请求上下文、工具、可观测性与韧性策略
  ├── react_agent.py   ReAct Agent 实现（LangGraph 编排）
  ├── context.py       请求级上下文与依赖注入
  ├── observability.py 工具调用、耗时、Token、步骤与重试追踪
  ├── resilience.py    LLM 调用韧性（重试、退避、中断保护）
  └── tools/           工具定义与中间件
      ├── agent_tools.py   用户信息、使用报告等演示工具
      ├── amap_weather.py  高德天气 Web 服务 API 封装
      └── middleware.py    工具调用中间件
config/              模型、Agent、RAG 与 ChromaDB 配置（YAML）
data/                 本地演示数据与知识文档（PDF/TXT/CSV）
  └── external/        演示用户使用记录
model/                ChatTongyi（Qwen）与 Embedding 模型工厂
prompts/              系统提示词、RAG 摘要提示词与报告提示词
rag/                  文档加载、ChromaDB 向量库、幂等入库与检索总结
  ├── entries.py        TXT 编号条目解析（条目级入库）
  ├── hybrid.py         BM25 + 向量 RRF 混合检索（纯标准库）
  ├── vector_store.py   向量存储与检索
  └── rag_service.py    RAG 问答服务
eval/                 RAG 离线评测集与复现脚本（60 题）
static/               前端界面、SSE 解析与会话历史
  ├── index.html        对话主页面
  ├── chat_history.js   多会话本地存储与检索
  ├── sse_parser.js     SSE 增量解析
  └── stream_observer.js 流式渲染与动画帧合并
tests/                Python（pytest）与 Node（node:test）自动化测试
utils/                环境配置、日志、路径与文件处理工具
server.py             FastAPI 应用入口、lifespan 初始化与 SSE 编排
.env.example          环境变量模板
requirements.txt      Python 依赖清单
```

## 🚀 快速开始

### 环境要求

- Python 3.11（当前验证版本）
- Windows PowerShell（下方命令以 PowerShell 为例）
- 可用的 DashScope API Key
- 高德 Web 服务 Key（仅实时天气功能需要）

### 安装依赖

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

如果 PowerShell 阻止激活脚本，可仅在当前终端临时调整策略：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 环境变量

复制安全模板：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`：

```dotenv
DASHSCOPE_API_KEY=
AMAP_API_KEY=

DEMO_USER_ID=1001
DEMO_USER_LOCATION=深圳
DEMO_REPORT_MONTH=

CHAT_TIMEOUT_SECONDS=90
LLM_MAX_RETRIES=2
LLM_RETRY_BASE_DELAY_MS=300
LLM_RETRY_MAX_DELAY_MS=1200
```

| 变量 | 是否必需 | 说明 |
|---|---:|---|
| `DASHSCOPE_API_KEY` | 是 | Qwen/DashScope 模型访问密钥 |
| `AMAP_API_KEY` | 否 | 高德 Web 服务 Key；缺失时实时天气不可用 |
| `DEMO_USER_ID` | 否 | 请求未提供用户 ID 时的本地演示默认值 |
| `DEMO_USER_LOCATION` | 否 | 请求未提供城市时的默认位置 |
| `DEMO_REPORT_MONTH` | 否 | 固定报告月份，格式为 `YYYY-MM`；留空时使用真实当前月份 |
| `CHAT_TIMEOUT_SECONDS` | 否 | 一次聊天请求的总超时时间，默认 90 秒 |
| `LLM_MAX_RETRIES` | 否 | 正文输出前的最大自动重试次数，默认 2 |
| `LLM_RETRY_BASE_DELAY_MS` | 否 | 第一次重试的基础等待时间，默认 300 毫秒 |
| `LLM_RETRY_MAX_DELAY_MS` | 否 | 指数退避等待上限，默认 1200 毫秒 |

> 不要将填写后的 `.env` 或任何真实密钥提交到公开仓库。

### 启动服务

```powershell
python -B -m uvicorn server:app --host 0.0.0.0 --port 8502
```

启动后访问：

- Web 界面：<http://localhost:8502>
- 健康检查：<http://localhost:8502/api/health>

健康接口返回 `agent_ready: true` 表示模型、Agent 与依赖已完成初始化。

## 🔌 API 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/` | 返回 Web 对话界面 |
| `GET` | `/api/health` | 返回 Agent 初始化和服务健康状态 |
| `POST` | `/api/chat` | 返回 `text/event-stream` 流式聊天响应 |

### 聊天请求示例

```json
{
  "query": "滚刷转动时有异响，应该怎么排查？",
  "history": [
    {
      "role": "user",
      "content": "我的设备最近清扫效率下降"
    },
    {
      "role": "assistant",
      "content": "可以先检查滚刷、滤网和进风口。"
    }
  ],
  "context": {
    "user_id": "1001",
    "location": "深圳",
    "report_month": "2026-07"
  }
}
```

约束：

- `query`：必填，去除首尾空白后长度为 1～2000 字符。
- `history`：可选，最多 20 条，只接受 `user` 和 `assistant` 角色。
- 单条历史消息最多 4000 字符，历史总长度最多 20000 字符。
- `context`：可选；`report_month` 格式必须为 `YYYY-MM`。

SSE 中可能出现：

- `content`：可公开展示的回答增量。
- `trace`：模型或工具状态，以及最终耗时、Token、步骤和重试摘要。
- `error`：经过脱敏的公开错误提示。
- `[DONE]`：本次响应结束。

## 🧠 会话记忆与 LLM 韧性

### 会话记忆

- 历史记录保存在当前浏览器的 `localStorage`，不写入服务端数据库。
- 每个会话独立保存，切换、新建或删除会话不会串线。
- 请求使用当前会话最近 10 轮（最多 20 条）消息，并优先保留最新内容。
- 单条消息和总上下文均有限制，避免无限增长带来的 Token 成本。
- 清除浏览器数据、使用其他浏览器或更换设备后不会保留历史。

### LLM 韧性

- 仅对网络超时、连接中断、HTTP 408/429/5xx 等瞬态故障自动重试。
- 默认最多重试 2 次，使用指数退避和随机抖动，等待时间计入总超时。
- 只有正文尚未发送时才会重试，防止生成重复内容。
- 正文已经开始后若连接中断，前端保留已接收内容并显示可继续追问的提示。
- 用户取消、客户端断开和整体超时优先终止，不进入无界重试。
- 后端日志只记录请求 ID、公开错误分类和重试信息，不记录提示词、历史消息或底层异常正文。

## 📊 RAG 评测

知识文档是条目型数据（5 个 TXT 共 810 条编号条目），固定 200/20 分片会把多个主题拼进一个切片、或把问答拆开。改造后 TXT 按条目入库，检索改为向量 + BM25（中文字符二元组、标题重复 3 次加权）RRF 融合，向量权重 0.85、k=60、返回 top3，参数见 `config/rag.yml`；PDF 仍走原分片路径。

离线评测：自建 60 题（55 可回答 + 5 无答案，问题均为改写表述，gold 条目人工标注），向量模型 `text-embedding-v4`，Recall@k 为任一 gold 进入前 k 的比例。

| 配置 | Recall@1 | Recall@3 | MRR |
|---|---|---|---|
| 现状分片（200/20） | 47.3% | 74.5% | 0.62 |
| 条目分片 | 58.2% | 80.0% | 0.72 |
| 条目分片 + 混合检索 | 69.1% | 87.3% | 0.80 |

生成评测（qwen4-max，混合检索 top3，temperature=0）：答案要点覆盖率 91.1%（144/158），无答案题正确拒答 5/5，无编造具体事实；未覆盖要点多源于检索未召回，瓶颈在检索而非生成。等权 RRF 融合反而更差（Recall@3 74.5%），权重 0.8–0.9 为稳定平台；相似度阈值无法可靠拒答（无答案 top1 相似度 0.53–0.67 与可回答题重叠），拒答依赖生成阶段约束。

复现（需要 `DASHSCOPE_API_KEY`，向量结果会缓存、复跑不重复调用）：

```powershell
python eval/build_entries.py
python eval/eval_retrieval.py --dry-run   # 只校验并估算调用量
python eval/eval_retrieval.py             # 现状分片 vs 条目分片
python eval/eval_hybrid.py                # 混合检索对照（复用缓存向量）
python eval/eval_generation.py            # qwen4-max 生成（答案逐题缓存）
```

口径与限制：评测集仅 60 题，百分点需谨慎解读；PDF 文档未纳入评测；离线评测按余弦相似度排序，Chroma 默认 L2 距离口径下线上排序可能略有差异；混合检索向量候选截断为 top50 后融合（RRF 尾部贡献可忽略）。

## 🧪 测试

### Python

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider
```

### JavaScript

```powershell
node --test tests/chat_history.test.js tests/sse_parser.test.js tests/stream_observer.test.js
```

当前本地基线包含：

- 111 项 Python 测试（含条目解析、BM25 与 RRF 融合测试）。
- 19 项 Node 测试。
- 覆盖接口校验、工具调用、RAG 幂等入库、会话记忆、SSE 解析、模型可观测性、重试、超时、取消、客户端断开、前端结构和日志隐私。

## ❓ 常见问题

### `/api/health` 返回 503 或 `agent_ready: false`

检查 `.env` 中是否提供有效的 `DASHSCOPE_API_KEY`，并查看启动终端中的初始化状态。模型、Embedding 或 RAG 初始化失败时，健康接口会保持降级状态。

### 8502 端口被占用

查看监听进程：

```powershell
netstat -ano | Select-String ':8502'
```

确认进程属于本项目后再停止，或者将启动命令中的端口替换为其他未占用端口。

### 实时天气不可用

检查 `AMAP_API_KEY` 是否为高德 Web 服务 Key、是否启用了对应服务，以及本地网络能否访问高德接口。天气不可用不会阻止其他 Agent 功能启动。

### PowerShell 无法激活虚拟环境

在当前终端执行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

该设置仅影响当前 PowerShell 进程。

### 页面能够打开但消息无法发送

先访问 `/api/health` 检查 Agent 是否就绪，再打开浏览器开发者工具确认 `/api/chat` 是否返回 SSE。若刚更新过静态资源，可刷新页面以重新加载脚本。

## 🔒 安全与隐私

- `.env` 和兼容路径 `API.txt` 已在 `.gitignore` 中忽略，但公开仓库前仍应人工复核提交内容。
- `chroma_db/` 是本地向量数据目录，默认忽略；不要上传包含私有文档的向量库。
- `data/` 可能包含演示记录和知识文档，发布前应确认数据已经脱敏并具备发布权限。
- 前端只展示简短工具状态、模型名称、耗时、Token、步骤和重试次数，不展示内部推理。
- 客户端不能传入 `system` 或 `tool` 历史角色，防止覆盖系统指令或伪造工具消息。
- 错误响应和日志不得包含 API Key、提示词、历史消息、工具参数或底层异常正文。

## 🗺️ 后续规划

- 增加备用模型和供应商级故障切换。
- 增加可选的服务端持久化会话与用户权限体系。
- 提供 Docker/Compose 本地部署方式。
- 增加 CI 流水线、覆盖率报告和自动化依赖检查。
---

本项目用于展示 Agent、RAG、流式交互、会话记忆、可观测性与 LLM 工程韧性的完整实现。

