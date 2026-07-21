# GitHub README Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在项目根目录创建兼顾项目展示和完整开发指南的 GitHub 标准 `README.md`。

**Architecture:** README 使用单文件双层结构，前半部分展示定位、功能、架构与工程亮点，后半部分提供安装、配置、启动、API、测试、排障和安全说明。通过独立 pytest 文档测试验证章节完整性、相对链接、Mermaid 围栏和敏感信息边界。

**Tech Stack:** GitHub Flavored Markdown、Mermaid、shields.io、Python pathlib/pytest、PowerShell。

**Repository note:** 当前工作区的 Git 元数据不可用，因此不执行或声称 commit、branch 或 PR 操作；用 RED/GREEN 测试与完整回归作为检查点。

---

### Task 1: README structure and safety contract

**Files:**
- Create: `tests/test_readme.py`
- Test target: `README.md`

- [ ] **Step 1: Write the failing README contract test**

Create `tests/test_readme.py`:

```python
import re
from pathlib import Path


ROOT = Path(__file__).parents[1]
README_PATH = ROOT / "README.md"


def readme_text():
    return README_PATH.read_text(encoding="utf-8")


def test_readme_has_balanced_github_structure():
    text = readme_text()
    required = (
        "# 扫地机器人智护台",
        "## 核心亮点",
        "## 主要功能",
        "## 系统架构",
        "## 技术栈",
        "## 项目结构",
        "## 快速开始",
        "### 环境变量",
        "## API 接口",
        "## 会话记忆与 LLM 韧性",
        "## 测试",
        "## 常见问题",
        "## 安全与隐私",
        "## 后续规划",
    )
    assert all(heading in text for heading in required)
    assert "```mermaid" in text
    assert text.count("```") % 2 == 0


def test_readme_uses_only_existing_local_links():
    text = readme_text()
    targets = re.findall(r"\[[^]]+\]\((?!https?://)([^)#]+)", text)
    assert targets
    assert all((ROOT / target).exists() for target in targets)


def test_readme_does_not_expose_secrets_or_removed_brands():
    text = readme_text()
    removed_brands = ("黑马" + "程序员", "智" + "扫通")
    assert all(name not in text for name in removed_brands)
    assert not re.search(
        r"(?i)(api[_-]?key|token|secret)\s*[=:]\s*['\"]?[0-9a-f]{32}",
        text,
    )
```

- [ ] **Step 2: Run the contract test and verify RED**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider tests/test_readme.py
```

Expected: FAIL because root `README.md` does not exist.

### Task 2: Create the balanced GitHub README

**Files:**
- Create: `README.md`
- Reference: `.env.example`
- Reference: `requirements.txt`
- Reference: `server.py`
- Reference: `static/index.html`
- Reference: `agent/react_agent.py`
- Reference: `agent/resilience.py`
- Reference: `rag/`

- [ ] **Step 1: Add the showcase header**

Start `README.md` with:

```markdown
# 扫地机器人智护台

面向扫地机器人故障诊断、日常保养、使用报告与实时天气查询的智能运维 Agent。

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.139-009688?logo=fastapi&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-1.3-1C3C3C)
![LangGraph](https://img.shields.io/badge/LangGraph-1.2-5B4B8A)
![Qwen](https://img.shields.io/badge/LLM-Qwen3--Max-6C5CE7)
![Tests](https://img.shields.io/badge/tests-pytest%20%2B%20node-success)
```

Do not add license, deployment, coverage, build, or version badges that the repository cannot prove.

- [ ] **Step 2: Write showcase sections**

Add `核心亮点` and `主要功能` with verified capabilities:

- LangGraph/ReAct Agent and tool orchestration.
- ChromaDB RAG and idempotent ingestion.
- Real asynchronous SSE streaming, cancellation, timeout and disconnect handling.
- Browser-local isolated multi-session memory, latest 10 rounds/20 messages, character budgets.
- Amap backend weather query.
- Request-scoped model/tool observability with duration, token count, steps and retries.
- Transient LLM retry before public content and partial-answer preservation after content starts.
- FastAPI lifespan initialization and dependency injection.

- [ ] **Step 3: Add a GitHub Mermaid architecture diagram**

Use this data flow and keep every label public:

```mermaid
flowchart LR
    Browser[Web 前端] -->|POST /api/chat| API[FastAPI SSE]
    API --> Context[请求级上下文]
    Context --> Agent[LangGraph Agent]
    Agent --> LLM[Qwen3-Max]
    Agent --> Tools[业务工具]
    Tools --> RAG[ChromaDB RAG]
    Tools --> Weather[高德天气 API]
    Agent --> Trace[耗时 / Token / 步骤 / 重试]
    API -->|SSE 增量事件| Browser
```

- [ ] **Step 4: Add the technology and project-structure sections**

Document exact responsibilities in a table. Add a concise tree containing only real paths:

```text
agent/       Agent、请求上下文、工具、中间件与韧性策略
config/      模型与 RAG 配置
data/        本地演示数据和知识文档
model/       ChatTongyi 与 Embedding 工厂
prompts/     系统提示词
rag/         文档加载、向量库和检索总结
static/      杏桃奶油风格前端、SSE 与历史模块
tests/       Python 和 Node 自动化测试
utils/       环境配置、日志和文件处理
server.py    FastAPI 应用、lifespan 与 SSE 编排
```

- [ ] **Step 5: Add a reproducible quick start**

Document:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -B -m uvicorn server:app --host 0.0.0.0 --port 8502
```

State that Python 3.11 is the verified version, the app opens at `http://localhost:8502`, and `/api/health` verifies startup.

- [ ] **Step 6: Document every public environment variable**

Copy variable names and safe meanings from `.env.example` into a table:

- `DASHSCOPE_API_KEY` required for Qwen.
- `AMAP_API_KEY` optional for live weather.
- `DEMO_USER_ID`, `DEMO_USER_LOCATION`, `DEMO_REPORT_MONTH` demo context defaults.
- `CHAT_TIMEOUT_SECONDS` total chat timeout.
- `LLM_MAX_RETRIES`, `LLM_RETRY_BASE_DELAY_MS`, `LLM_RETRY_MAX_DELAY_MS` transient retry controls.

Show empty placeholders only. Never read or copy `.env` or `API.txt` values.

- [ ] **Step 7: Add API and runtime-behavior documentation**

Document these existing routes:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Web interface |
| `GET` | `/api/health` | Agent startup health |
| `POST` | `/api/chat` | SSE streaming chat |

Provide a safe JSON example with `query`, `history`, and optional `context`; state that history accepts only `user` and `assistant` roles. Explain localStorage memory boundaries and the limited-retry/partial-answer behavior without internal reasoning details.

- [ ] **Step 8: Add testing, troubleshooting, security, and roadmap**

Testing commands:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider
node --test tests/chat_history.test.js tests/sse_parser.test.js tests/stream_observer.test.js
```

Run the commands before writing the numeric test result, then use the fresh counts. Troubleshooting must cover missing keys, degraded `/api/health`, occupied port 8502, weather unavailable, and PowerShell activation policy. Security must state that `.env`, `API.txt`, `data`, and `chroma_db` require deliberate handling before public publishing. Roadmap may list fallback model, server-side persistent memory, containerization and CI as future work, not completed features.

- [ ] **Step 9: Run the README contract and verify GREEN**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_readme.py
```

Expected: all README contract tests PASS.

### Task 3: Documentation verification and full regression

**Files:**
- Verify: `README.md`
- Verify: `tests/test_readme.py`

- [ ] **Step 1: Verify Markdown fences, links, and Mermaid presence**

Run the README contract test plus a PowerShell scan that reports heading count, local-link count, and code-fence parity without printing secrets. Expected: all checks pass and code fences are balanced.

- [ ] **Step 2: Run full automated tests and capture fresh counts**

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider
node --test tests/chat_history.test.js tests/sse_parser.test.js tests/stream_observer.test.js
```

Expected: zero failures. Update README counts if the new documentation test changes the Python total, then rerun the complete suite once more.

- [ ] **Step 3: Run privacy and accuracy scans**

Scan `README.md` for removed brands and hard-coded 32-character secrets. Confirm every mentioned path exists and every environment variable matches `.env.example`. Do not scan or print real `.env` or `API.txt` values.

- [ ] **Step 4: Final content review**

Read README from top to bottom and confirm it is useful in both modes:

- A visitor can identify the project value, architecture and engineering highlights before `快速开始`.
- A developer can reproduce installation, configuration, startup, API use and testing without external instructions.
- No section claims a license, online deployment, screenshot, CI status, performance percentage or fallback provider that does not exist.
