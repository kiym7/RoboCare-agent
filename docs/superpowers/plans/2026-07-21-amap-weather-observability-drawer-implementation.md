# Amap Weather and Observability Drawer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用高德 Web 服务提供真实异步天气，并把运行数据从消息内部移动到不占对话栏的右侧覆盖式抽屉。

**Architecture:** FastAPI lifespan 创建 `AmapWeatherService` 并注入默认 Agent，异步工具只返回清洗后的公开天气字段。现有 trace SSE 保持不变，前端将 `TraceViewState` 改为页面级状态，通过右侧固定按钮和覆盖抽屉渲染，消息正文只保留回答。

**Tech Stack:** Python 3.12、FastAPI、httpx、LangChain/LangGraph、原生 JavaScript、pytest、Node test。

**Repository note:** 当前 `D:\agent_project\agent01` 不是有效 Git 仓库，所有检查点以测试输出记录，不能执行或伪造 Git commit。

---

## File map

- Create `agent/tools/amap_weather.py`: 高德异步 HTTP 调用、响应清洗和安全错误。
- Modify `utils/settings.py`: 加载可选 `AMAP_API_KEY`。
- Modify `.env.example`: 增加空的高德配置示例。
- Create local `.env`: 仅在实施阶段写入用户提供的 Key；不在计划、测试输出或源码中展示值。
- Modify `requirements.txt`: 显式声明当前兼容的 `httpx==0.27.0`。
- Modify `agent/tools/agent_tools.py`: 用注入服务替换模拟天气工具。
- Modify `agent/react_agent.py`: 接收天气服务并传入工具工厂。
- Modify `server.py`: lifespan 创建、注入并关闭天气服务。
- Modify `static/index.html`: 删除消息内观测卡，新增右侧按钮、遮罩和覆盖抽屉。
- Create `tests/test_amap_weather.py`: 高德成功、异常、超时、Key 隐私和并发测试。
- Modify `tests/test_tool_context.py`: 异步天气工具注入测试。
- Modify `tests/test_server.py`: 默认 lifespan 天气依赖创建/关闭测试。
- Modify `tests/test_settings_context.py`: 高德环境配置测试。
- Modify `tests/test_frontend.py`: 右侧抽屉、消息净化和交互回归测试。

### Task 1: Environment configuration and asynchronous Amap client

**Files:**
- Create: `agent/tools/amap_weather.py`
- Modify: `utils/settings.py`
- Modify: `.env.example`
- Modify: `requirements.txt`
- Create: `tests/test_amap_weather.py`
- Modify: `tests/test_settings_context.py`

- [ ] **Step 1: Write failing configuration and client tests**

Use `httpx.MockTransport` and a fake handler that records `request.url.params`. Add tests for:

```python
assert settings.amap_api_key == "test-amap-key"
assert params["city"] == "深圳"
assert params["extensions"] == "base"
assert params["output"] == "JSON"
assert params["key"] == "test-amap-key"
```

Return a success payload containing `province`、`city`、`weather`、`temperature`、`winddirection`、`windpower`、`humidity` and `reporttime`; assert the formatted text includes every public field and excludes the Key. Add separate cases for missing Key, `status="0"`, empty `lives`, invalid JSON, HTTP 500 and `httpx.ReadTimeout`; all must return `实时天气暂时不可用，请稍后再试。` without Key or raw exception text. Run two awaits with `asyncio.gather` and assert both cities retain their own values.

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider tests/test_amap_weather.py tests/test_settings_context.py
```

Expected: FAIL because `AmapWeatherService` and `AppSettings.amap_api_key` do not exist.

- [ ] **Step 3: Implement `AmapWeatherService`**

Create the service with this public interface:

```python
class AmapWeatherService:
    ENDPOINT = "https://restapi.amap.com/v3/weather/weatherInfo"
    UNAVAILABLE = "实时天气暂时不可用，请稍后再试。"

    def __init__(self, api_key: str | None, client: httpx.AsyncClient | None = None):
        self.api_key = api_key
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(6.0, connect=3.0)
        )

    async def get_current_weather(self, city: str) -> str:
        if not self.api_key:
            return self.UNAVAILABLE
        try:
            response = await self.client.get(
                self.ENDPOINT,
                params={
                    "city": city,
                    "extensions": "base",
                    "output": "JSON",
                    "key": self.api_key,
                },
            )
            response.raise_for_status()
            payload = response.json()
            lives = payload.get("lives") if payload.get("status") == "1" else None
            if not lives:
                return self.UNAVAILABLE
            live = lives[0]
            return (
                f"{live['province']}{live['city']}实时天气：{live['weather']}，"
                f"温度{live['temperature']}℃，湿度{live['humidity']}%，"
                f"{live['winddirection']}风{live['windpower']}级，"
                f"发布时间{live['reporttime']}"
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return self.UNAVAILABLE

    async def aclose(self) -> None:
        if self._owns_client:
            await self.client.aclose()
```

Do not log the request URL, query parameters, raw response, Key, or exception string.

- [ ] **Step 4: Add settings and dependency declaration**

Add `amap_api_key: str | None = None` as the final `AppSettings` field so existing direct constructors stay compatible; normalize `os.getenv("AMAP_API_KEY")` with `strip() or None`. Add `AMAP_API_KEY=` plus a non-sensitive comment to `.env.example`. Add `httpx==0.27.0` to `requirements.txt` because the application now imports it directly.

- [ ] **Step 5: Run targeted tests and verify GREEN**

Run the Step 2 command. Expected: all settings and Amap service tests PASS; captured output contains no Key-like value.

### Task 2: Inject real weather into Agent and lifespan

**Files:**
- Modify: `agent/tools/agent_tools.py`
- Modify: `agent/react_agent.py`
- Modify: `server.py`
- Modify: `tests/test_tool_context.py`
- Modify: `tests/test_server.py`

- [ ] **Step 1: Write failing async tool and lifecycle tests**

Create `FakeWeatherService`:

```python
class FakeWeatherService:
    def __init__(self):
        self.cities = []

    async def get_current_weather(self, city: str) -> str:
        self.cities.append(city)
        return f"实时:{city}"
```

Build tools with `create_agent_tools(FakeRag(), weather_service=weather)` and call `await tools["get_weather"].ainvoke({"city": "杭州"})`; assert `实时:杭州` and `weather.cities == ["杭州"]`. Add a default-lifespan test with an injected weather-service factory; assert it receives the configured Key, is passed to the Agent factory, and `aclose()` is awaited at client shutdown.

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_tool_context.py tests/test_server.py
```

Expected: FAIL because the tool and default Agent factory do not accept a weather service.

- [ ] **Step 3: Replace the simulated tool**

Change the tool factory signature and implementation:

```python
def create_agent_tools(rag_service, records_provider=get_external_data, weather_service=None):
    @tool(description="获取指定城市的高德实时天气")
    async def get_weather(city: str) -> str:
        if weather_service is None:
            return "实时天气暂时不可用，请稍后再试。"
        return await weather_service.get_current_weather(city)
```

Remove the fixed晴天、26℃、AQI text completely.

- [ ] **Step 4: Thread the dependency through Agent construction**

Add `weather_service=None` to `ReactAgent.__init__` and call `create_agent_tools(rag_service, weather_service=weather_service)`. Change `default_agent_factory(weather_service)` to pass the same instance into `ReactAgent`.

- [ ] **Step 5: Own the service in FastAPI lifespan**

Extend `create_app` with optional `weather_service_factory=AmapWeatherService`. When `agent_factory is None`, construct `weather_service_factory(settings.amap_api_key)`, save it in `application.state.weather_service`, then call `default_agent_factory(weather_service)`. When a custom fake Agent factory is supplied, do not create an external client. In `finally`, await `weather_service.aclose()` when present, then clear state.

- [ ] **Step 6: Run targeted tests and verify GREEN**

Run the Step 2 command. Expected: tool and lifespan tests PASS, including awaited cleanup and existing fake-Agent behavior.

### Task 3: Move observability out of messages into a right drawer

**Files:**
- Modify: `static/index.html`
- Modify: `tests/test_frontend.py`

- [ ] **Step 1: Write failing structural and interaction tests**

Assert the HTML contains `observabilityBtn`、`observabilityDrawer`、`observabilityBackdrop`、`observabilityCloseBtn` and `observabilitySteps`; the button is outside `.composer`; the drawer has `role="dialog"`; and JavaScript contains open/close functions, Escape handling and `aria-expanded`. Assert `attachTracePanel` and `.message .trace-panel` are absent, while `TraceViewState` and `FrameTextBuffer` remain.

- [ ] **Step 2: Run test and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_frontend.py
```

Expected: FAIL because trace data is still attached to the current assistant message.

- [ ] **Step 3: Add right-edge button and overlay drawer markup**

Place this outside `<main class="app">` and outside `.composer`:

```html
<button id="observabilityBtn" class="observability-button" type="button"
        aria-label="查看运行数据" aria-expanded="false">
    <span class="observability-dot" aria-hidden="true"></span>
    <span id="observabilityButtonText">运行数据</span>
</button>
<div id="observabilityBackdrop" class="observability-backdrop" aria-hidden="true"></div>
<aside id="observabilityDrawer" class="observability-drawer" role="dialog"
       aria-modal="true" aria-hidden="true" aria-labelledby="observabilityTitle">
    <header class="drawer-header">
        <h2 id="observabilityTitle" class="drawer-title">运行数据</h2>
        <button id="observabilityCloseBtn" class="drawer-close" type="button" aria-label="关闭运行数据">×</button>
    </header>
    <div id="observabilitySteps" class="observability-steps"></div>
    <p id="observabilitySummary" class="observability-summary">暂无数据</p>
</aside>
```

- [ ] **Step 4: Replace message trace rendering with page-level rendering**

Remove `attachTracePanel(message)` and the call from `addAssistantPlaceholder`. Replace `renderTracePanel(state)` with `renderObservability(state)`, targeting the global steps, summary and button text. For a completed summary render:

```javascript
observabilitySummary.textContent =
    `总耗时 ${duration}ms · ${tokens ?? '--'} tokens · ${steps} 步`;
observabilityButtonText.textContent =
    `${(duration / 1000).toFixed(1)}s · ${tokens ?? '--'}t`;
```

At each new request set `currentTraceState = new TraceViewState()`, render it, and route every `data.type === 'trace'` event to this global state. 运行数据不写入聊天历史或 localStorage；do not pass trace state into history persistence.

- [ ] **Step 5: Add drawer behavior and focused styling**

Implement `openObservability()` and `closeObservability()` using `is-open`, `aria-hidden`, `aria-expanded`, backdrop clicks, close clicks and Escape. Restore focus to the button on keyboard close. Style the button with `position: fixed; right: 20px; top: 50%` and the drawer with `position: fixed; right: 0; width: min(360px, 92vw)` plus overlay z-index. Under the existing mobile media query move the button to the right safe area above the bottom edge. Do not change `.composer` width, padding, children or send-button behavior.

- [ ] **Step 6: Run frontend and syntax tests and verify GREEN**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_frontend.py
node --check static/stream_observer.js
```

Extract and check inline scripts with UTF-8 as in the existing verification workflow. Expected: all tests and syntax checks PASS.

### Task 4: Write the local secret and verify privacy boundaries

**Files:**
- Create: `.env` (ignored local secret file)
- Verify: `.gitignore`
- Test: `tests/test_settings_context.py`
- Test: `tests/test_legacy_brand_scan.py`

- [ ] **Step 1: Verify secret-file protections before writing**

Confirm `.gitignore` contains the exact `.env` line. Confirm `.env.example`, source, tests, docs and static assets contain no 32-character Key-like value. Do not print the user-provided Key during these checks.

- [ ] **Step 2: Write only the local high德 setting**

Create `.env` with exactly one assignment: the variable name `AMAP_API_KEY`, an equals sign, then the value already supplied in the current user request. Do not copy the value into this plan or any test fixture.

Set no browser-visible variable and do not add the file to scans that print matching lines.

- [ ] **Step 3: Verify loading without revealing the value**

Run a Python check that loads `.env` and prints only `AMAP_API_KEY_SET=True` and the value length. Assert the length is non-zero. Never print the value itself.

- [ ] **Step 4: Run privacy scans**

Scan project text excluding `.env`, `API.txt`, `data`, `chroma_db` and `.git` for key-like values and the explicit variable value. Report only match counts. Assert the count is zero.

### Task 5: Full regression, 真实高德 Amap smoke, and service restart

**Files:**
- Verify all changed files; no new production source.

- [ ] **Step 1: Run the full suite without caches**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider
node --test tests/chat_history.test.js tests/sse_parser.test.js tests/stream_observer.test.js
```

Expected: zero failures; only previously documented third-party deprecation warnings may remain.

- [ ] **Step 2: Run AST, JavaScript, legacy-brand and privacy checks**

Parse all Python with `ast.parse`, run `node --check` on static and extracted inline JavaScript, assert old brand matches are zero, assert simulated weather phrases are absent, and assert no Key or trace-sensitive fields occur outside excluded secret files.

- [ ] **Step 3: Call the real Amap weather endpoint through the service**

Load `.env`, construct `AmapWeatherService`, request `深圳`, then print only field-presence booleans and response character count. Assert the public result contains city、天气、温度、湿度、风 and 发布时间 and is not the unavailable message. Close the client in `finally`.

- [ ] **Step 4: Clean generated artifacts safely**

Resolve `.pytest_cache`, `logs`, every `__pycache__` and `.pyc` to absolute paths. Verify every target starts with `D:\agent_project\agent01\` before `Remove-Item -LiteralPath`. Preserve `.env`, `API.txt`, `chroma_db` and `data`.

- [ ] **Step 5: Restart 8502 and perform production smoke checks**

Verify the existing 8502 listener is the previously launched Python uvicorn process before stopping it. Start `D:\anaconda3\python.exe -B -m uvicorn server:app --host 0.0.0.0 --port 8502` hidden. Verify health、主页、`stream_observer.js`, right-drawer markup and a short real qwen3-max weather question. Assert SSE contains a successful `TOOL/get_weather` step, LLM step, provider token usage, summary and `[DONE]`, without Key, tool arguments or raw high德 response fields.
