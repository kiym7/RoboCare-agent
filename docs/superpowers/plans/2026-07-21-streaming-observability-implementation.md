# Streaming Observability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 平滑渲染流式回复，在消息内显示后端实测的模型/工具耗时、token 用量和总步骤数，并仅移除用户侧“你”标签。

**Architecture:** LangChain 中间件通过 `runtime.stream_writer` 发出不含敏感内容的 custom trace 事件，`ReactAgent` 将 messages/custom 两种流统一转换为结构化事件，FastAPI 在同一 SSE 中转发正文和追踪并生成请求汇总。浏览器用独立的帧缓冲器合并 DOM 更新，用追踪状态对象驱动紧凑观测卡，完成时才执行 Markdown 渲染。

**Tech Stack:** Python 3.12、FastAPI、LangChain/LangGraph、SSE、原生 JavaScript、Node test、pytest。

**Repository note:** 当前 `D:\agent_project\agent01` 不是有效 Git 仓库，任务中的检查点以测试结果记录，不能执行或伪造 Git commit。

---

## File map

- Create `agent/observability.py`: 追踪事件格式、模型/工具计时中间件和 token 提取。
- Modify `agent/context.py`: 声明请求级追踪序号和请求 ID 为可选内部上下文字段。
- Modify `agent/tools/middleware.py`: 保留提示词切换，将工具监控替换为可计时、可推送的中间件。
- Modify `agent/react_agent.py`: 同时消费 LangGraph `messages` 与 `custom` 流并输出结构化公开事件。
- Modify `server.py`: 生成请求 ID、转发结构化 SSE、累计步骤/token 并发送总耗时汇总。
- Create `static/stream_observer.js`: 可测试的动画帧正文缓冲和追踪状态归并。
- Modify `static/index.html`: 接入缓冲器与观测卡，仅删除用户“你”标签。
- Create `tests/test_observability.py`: 后端计时、token、安全字段和并发隔离测试。
- Modify `tests/test_agent_stream.py`: messages/custom 混合流测试。
- Modify `tests/test_stream_control.py`: SSE trace 与 summary 测试。
- Create `tests/stream_observer.test.js`: 帧合并与追踪状态测试。
- Modify `tests/test_frontend.py`: UI 集成与去标签静态回归测试。
- Modify `tests/test_sse_parser_runner.py`: 将新 Node 测试加入 Python 总测试入口。

### Task 1: Backend trace primitives and timed middleware

**Files:**
- Create: `agent/observability.py`
- Modify: `agent/context.py`
- Modify: `agent/tools/middleware.py`
- Create: `tests/test_observability.py`
- Modify: `tests/test_async_middleware.py`

- [ ] **Step 1: Write failing observability tests**

Add tests that construct middleware with an injected deterministic clock and a `SimpleNamespace` runtime whose `stream_writer` appends events. Cover model success with `AIMessage(usage_metadata={"input_tokens": 1200, "output_tokens": 951, "total_tokens": 2151})`, model failure, tool success, and two separate runtime contexts starting their step IDs at 1. Assert every event key is in this allowlist:

```python
PUBLIC_TRACE_KEYS = {
    "type", "phase", "step_id", "kind", "name", "status",
    "duration_ms", "tokens", "request_id",
}
```

The primary success assertions are:

```python
assert events[0] == {
    "type": "trace", "phase": "start", "step_id": 1,
    "kind": "llm", "name": "qwen3-max", "status": "running",
    "request_id": "req-a",
}
assert events[1]["duration_ms"] == 1364
assert events[1]["tokens"] == 2151
assert "args" not in events[1]
assert "content" not in events[1]
```

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider tests/test_observability.py tests/test_async_middleware.py
```

Expected: FAIL because `agent.observability`, `build_model_observer`, and timed tool trace events do not exist.

- [ ] **Step 3: Implement trace helpers and model middleware**

Create `agent/observability.py` with these public functions and exact event contract:

```python
from collections.abc import Callable
from time import perf_counter
from typing import Any

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call


def next_step_id(runtime: Any) -> int:
    context = runtime.context
    context["_trace_step"] = context.get("_trace_step", 0) + 1
    return context["_trace_step"]


def emit_trace(runtime: Any, event: dict[str, Any]) -> None:
    writer = getattr(runtime, "stream_writer", None)
    if writer is not None:
        writer(event)


def model_name(model: Any) -> str:
    return str(
        getattr(model, "model_name", None)
        or getattr(model, "model", None)
        or type(model).__name__
    )


def response_total_tokens(response: ModelResponse) -> int | None:
    totals = []
    for message in response.result:
        usage = getattr(message, "usage_metadata", None)
        if usage and isinstance(usage.get("total_tokens"), int):
            totals.append(usage["total_tokens"])
    return sum(totals) if totals else None


def build_model_observer(clock: Callable[[], float] = perf_counter):
    @wrap_model_call
    async def observe_model(request: ModelRequest, handler):
        step_id = next_step_id(request.runtime)
        name = model_name(request.model)
        request_id = request.runtime.context.get("request_id", "")
        emit_trace(request.runtime, {
            "type": "trace", "phase": "start", "step_id": step_id,
            "kind": "llm", "name": name, "status": "running",
            "request_id": request_id,
        })
        started = clock()
        try:
            response = await handler(request)
        except Exception:
            emit_trace(request.runtime, {
                "type": "trace", "phase": "end", "step_id": step_id,
                "kind": "llm", "name": name, "status": "failed",
                "duration_ms": round((clock() - started) * 1000),
                "tokens": None, "request_id": request_id,
            })
            raise
        emit_trace(request.runtime, {
            "type": "trace", "phase": "end", "step_id": step_id,
            "kind": "llm", "name": name, "status": "success",
            "duration_ms": round((clock() - started) * 1000),
            "tokens": response_total_tokens(response), "request_id": request_id,
        })
        return response

    return observe_model
```

- [ ] **Step 4: Add timed tool middleware without sensitive fields**

Move tool monitoring to this `build_tool_observer(clock=perf_counter)` factory in `agent/observability.py`. It preserves the existing report-context behavior and never reads or emits `request.tool_call["args"]`:

```python
from langchain.agents.middleware import wrap_tool_call


def build_tool_observer(clock: Callable[[], float] = perf_counter):
    @wrap_tool_call
    async def observe_tool(request, handler):
        step_id = next_step_id(request.runtime)
        name = request.tool_call["name"]
        request_id = request.runtime.context.get("request_id", "")
        emit_trace(request.runtime, {
            "type": "trace", "phase": "start", "step_id": step_id,
            "kind": "tool", "name": name, "status": "running",
            "request_id": request_id,
        })
        started = clock()
        try:
            result = await handler(request)
        except Exception:
            emit_trace(request.runtime, {
                "type": "trace", "phase": "end", "step_id": step_id,
                "kind": "tool", "name": name, "status": "failed",
                "duration_ms": round((clock() - started) * 1000),
                "tokens": None, "request_id": request_id,
            })
            raise
        if name == "fill_context_for_report":
            request.runtime.context["report"] = True
        emit_trace(request.runtime, {
            "type": "trace", "phase": "end", "step_id": step_id,
            "kind": "tool", "name": name, "status": "success",
            "duration_ms": round((clock() - started) * 1000),
            "tokens": None, "request_id": request_id,
        })
        return result

    return observe_tool
```

Log only request ID, public tool name, status, and duration; never log message content, result content, exception text, prompts, or内部推理.

In `agent/tools/middleware.py`, export:

```python
from agent.observability import build_tool_observer

monitor_tool = build_tool_observer()
```

Keep `log_before_model` content-free and keep `report_prompt_switch` unchanged.

- [ ] **Step 5: Extend request context typing**

Update `AgentContext` using `NotRequired`:

```python
from typing import NotRequired, TypedDict

class AgentContext(TypedDict):
    user_id: str
    location: str
    report_month: str
    report: bool
    request_id: NotRequired[str]
    _trace_step: NotRequired[int]
```

Do not add these internal fields inside `resolve_agent_context`; the server adds them per request.

- [ ] **Step 6: Run targeted tests and verify GREEN**

Run the Step 2 command. Expected: all observability and middleware tests PASS, and captured logs contain none of the sentinel secret values.

### Task 2: Structured LangGraph message/custom stream

**Files:**
- Modify: `agent/react_agent.py`
- Modify: `tests/test_agent_stream.py`

- [ ] **Step 1: Write failing mixed-stream tests**

Add an async event source with these events:

```python
yield ("custom", {"type": "trace", "phase": "start", "step_id": 1})
yield ("messages", (AIMessageChunk(content="正在检查"), {"langgraph_node": "model"}))
yield ("messages", (ToolMessage(content="secret", tool_call_id="call-1"), {}))
yield ("custom", {"type": "trace", "phase": "end", "step_id": 1})
```

Assert `iter_public_events` returns the two trace dictionaries and one `{"type": "content", "content": "正在检查"}` event, with no tool result.

- [ ] **Step 2: Run test and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_agent_stream.py
```

Expected: FAIL because `iter_public_events` does not exist and `execute_stream` requests only `messages` mode.

- [ ] **Step 3: Implement the structured public stream**

Add:

```python
async def iter_public_events(events):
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
```

Update `ReactAgent` middleware order to include `build_model_observer()` before the existing prompt middleware. Update `execute_stream` to call:

```python
events = self.agent.astream(
    input_dict,
    stream_mode=["messages", "custom"],
    context=context,
)
async for event in iter_public_events(events):
    yield event
```

- [ ] **Step 4: Run targeted tests and verify GREEN**

Run the Step 2 command. Expected: all agent stream tests PASS and the secret tool message is absent.

### Task 3: SSE forwarding and backend summary

**Files:**
- Modify: `server.py`
- Modify: `tests/test_stream_control.py`
- Modify: `tests/test_server.py`

- [ ] **Step 1: Write failing SSE trace/summary tests**

Create a fake agent that yields content, one model end trace with `duration_ms=1364` and `tokens=2151`, then more content. Assert decoded SSE JSON preserves event order and the final trace summary is:

```python
{
    "type": "trace",
    "phase": "summary",
    "status": "success",
    "duration_ms": 1364,
    "tokens": 2151,
    "steps": 1,
}
```

Use an injected clock sequence in `sse_generator` so the total is deterministic. Add超时 and exception assertions that summary status becomes `timeout` or `failed` and raw exception details remain absent.

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_stream_control.py tests/test_server.py
```

Expected: FAIL because trace dictionaries are currently serialized as content incorrectly and no summary event exists.

- [ ] **Step 3: Add SSE payload encoding and aggregation**

Add `encode_sse(payload)` that uses `json.dumps(..., ensure_ascii=False)` and emits one `data:` frame. Change `sse_generator` to accept `clock=perf_counter`, preserve string chunks as backward-compatible content events, and pass dictionaries through only when `type` is `content` or `trace`.

Maintain request-local counters:

```python
started = clock()
total_tokens = 0
completed_steps = 0

if event.get("type") == "trace" and event.get("phase") == "end":
    completed_steps += 1
    if isinstance(event.get("tokens"), int):
        total_tokens += event["tokens"]
```

Before `[DONE]`, emit:

```python
{
    "type": "trace",
    "phase": "summary",
    "status": status,
    "duration_ms": round((clock() - started) * 1000),
    "tokens": total_tokens or None,
    "steps": completed_steps,
}
```

For normal completion use `success`; for timeout use `timeout`; for caught exceptions use `failed`. Preserve disconnect behavior by returning immediately without attempting to write to a disconnected client.

- [ ] **Step 4: Add request IDs at the HTTP boundary**

In `/api/chat`, copy the resolved context and add `request_id = uuid.uuid4().hex`. Do not return this ID in normal content; trace events may carry it for correlation. Adjust existing context tests to assert the public fields as a subset and assert two requests receive different non-empty IDs.

- [ ] **Step 5: Run targeted tests and verify GREEN**

Run the Step 2 command. Expected: all stream and server tests PASS; SSE contains content, trace summary, then `[DONE]`.

### Task 4: Testable animation-frame buffer and trace state

**Files:**
- Create: `static/stream_observer.js`
- Create: `tests/stream_observer.test.js`
- Modify: `tests/test_sse_parser_runner.py`

- [ ] **Step 1: Write failing Node tests**

Test that three `append()` calls before the scheduled callback cause one render with concatenated text. Test that `finish()` flushes pending text synchronously. Test `TraceViewState.apply()` for start, end and summary, including `qwen3-max`, `1364ms`, `2151t`, total tokens and one step. Test `cancel()` keeps completed backend measurements and changes only currently running steps to `cancelled` without inventing a total duration.

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
node --test tests/stream_observer.test.js
```

Expected: FAIL because `static/stream_observer.js` does not exist.

- [ ] **Step 3: Implement the browser/Node module**

Expose a UMD module containing:

```javascript
class FrameTextBuffer {
    constructor(render, schedule) {
        this.render = render;
        this.schedule = schedule;
        this.text = '';
        this.pending = '';
        this.scheduled = false;
    }

    append(chunk) {
        this.pending += chunk;
        if (this.scheduled) return;
        this.scheduled = true;
        this.schedule(() => this.flush());
    }

    flush() {
        this.scheduled = false;
        if (!this.pending) return this.text;
        this.text += this.pending;
        this.pending = '';
        this.render(this.text);
        return this.text;
    }

    finish() {
        return this.flush();
    }
}

class TraceViewState {
    constructor() {
        this.steps = new Map();
        this.summary = null;
    }

    apply(event) {
        if (!event || event.type !== 'trace') return;
        if (event.phase === 'summary') {
            this.summary = { ...event };
            return;
        }
        if (!Number.isInteger(event.step_id)) return;
        const current = this.steps.get(event.step_id) || {};
        this.steps.set(event.step_id, { ...current, ...event });
    }

    orderedSteps() {
        return [...this.steps.values()].sort((a, b) => a.step_id - b.step_id);
    }

    cancel() {
        for (const [id, step] of this.steps) {
            if (step.status === 'running') {
                this.steps.set(id, { ...step, status: 'cancelled' });
            }
        }
        if (!this.summary) {
            const completed = this.orderedSteps().filter(
                step => Number.isInteger(step.duration_ms),
            );
            this.summary = {
                type: 'trace', phase: 'summary', status: 'cancelled',
                duration_ms: null,
                tokens: completed.reduce((sum, step) => sum + (step.tokens || 0), 0) || null,
                steps: completed.length,
            };
        }
    }
}
```

Use `window.requestAnimationFrame` in the browser and a 16ms timeout fallback only when animation frames are unavailable.

- [ ] **Step 4: Run Node tests and verify GREEN**

Run:

```powershell
node --test tests/sse_parser.test.js tests/stream_observer.test.js
```

Expected: all parser and stream observer tests PASS. Update `tests/test_sse_parser_runner.py` to run both files so pytest also covers them.

### Task 5: Integrate the compact observability card and remove only “你”

**Files:**
- Modify: `static/index.html`
- Modify: `tests/test_frontend.py`

- [ ] **Step 1: Write failing frontend integration tests**

Assert the page loads `/static/stream_observer.js`, instantiates `FrameTextBuffer` and `TraceViewState`, handles `data.type === 'trace'`, contains `trace-panel`, `trace-step`, and `trace-summary` styles, and contains `requestAnimationFrame`. Assert the old ternary assignment `role === 'user' ? '你' : '智护台'` is absent while `label.textContent = '智护台'` remains.

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_frontend.py
```

Expected: FAIL because the module, trace card and assistant-only label logic are not integrated.

- [ ] **Step 3: Remove only the user role label**

Change `createMessage` so the label is created and appended only inside `if (role === 'assistant')`. Append the user body directly to the message column, leaving the assistant mark and `智护台` unchanged:

```javascript
if (role === 'assistant') {
    const label = document.createElement('p');
    label.className = 'role-label';
    label.textContent = '智护台';
    column.appendChild(label);
}
column.appendChild(body);
```

- [ ] **Step 4: Add and render the compact trace card**

Load `stream_observer.js` after `sse_parser.js`. Add a `<details class="trace-panel">` to the current assistant message. Render each step with three text lines: uppercase kind (`LLM` or `TOOL`), public name, and `${duration_ms}ms · ${tokens}t`. Render the summary exactly as:

```javascript
`总耗时 ${summary.duration_ms}ms · ${summary.tokens ?? '--'} tokens · ${summary.steps} 步`
```

Use subdued borders/background from the existing杏桃奶油 variables. Do not add gradients, robot icons, pulsing text, prompts, arguments, raw results, or exception messages.

- [ ] **Step 5: Route content through the frame buffer**

At request start create:

```javascript
const traceState = new TraceViewState();
const textBuffer = new FrameTextBuffer(
    text => updateAssistantContent(text, false),
    callback => requestAnimationFrame(callback),
);
```

For each parsed SSE payload, call `traceState.apply(data)` and rerender the trace card when `data.type === 'trace'`; call `textBuffer.append(data.content)` for content. On `[DONE]`, error, or stream EOF, call `textBuffer.finish()` before finalizing. In the `AbortError` branch call `traceState.cancel()` and rerender so the前端 displays completed backend measurements and marks only unfinished steps as已取消; it must not estimate a backend total duration. Call `renderMarkdownContent` only from the `isDone` branch of `updateAssistantContent`.

- [ ] **Step 6: Run frontend and Node tests and verify GREEN**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_frontend.py tests/test_sse_parser_runner.py
node --check static/stream_observer.js
```

Expected: all tests PASS and JavaScript syntax exits 0.

### Task 6: Full verification, cleanup, and local restart

**Files:**
- Verify only; no new source files.

- [ ] **Step 1: Run the complete test suite without caches**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider
node --test tests/chat_history.test.js tests/sse_parser.test.js tests/stream_observer.test.js
```

Expected: zero failures. Existing third-party deprecation warnings may remain documented; no project warning or traceback is acceptable.

- [ ] **Step 2: Run syntax, privacy, and legacy-brand scans**

Parse every Python source with `ast.parse`, run `node --check` on all static JavaScript and extracted inline scripts, and scan text files for the two removed legacy brands. Scan middleware and SSE payloads to confirm none of `tool_call['args']`, message `.content`, prompt text, or exception strings are emitted in trace events.

- [ ] **Step 3: Remove generated test artifacts safely**

Resolve `.pytest_cache`, `logs`, every `__pycache__`, and every `.pyc` to absolute paths. Verify every path starts with `D:\agent_project\agent01\` before using PowerShell `Remove-Item -LiteralPath`. Preserve `API.txt`, `chroma_db`, and `data`.

- [ ] **Step 4: Restart the verified service on 8502**

Identify the existing 8502 listener and verify it is the previously launched Python uvicorn process before stopping it. Start `D:\anaconda3\python.exe -B -m uvicorn server:app --host 0.0.0.0 --port 8502` in a hidden background process. If sandbox restrictions block stopping or starting the known local process, request explicit escalation for only those process operations.

- [ ] **Step 5: Perform production smoke checks**

Verify:

```text
GET /api/health                        => 200, agent_ready=true
GET /                                  => 200
GET /static/sse_parser.js              => 200
GET /static/stream_observer.js         => 200
POST /api/chat                         => interleaved trace/content SSE, trace summary, [DONE]
```

Use a short non-sensitive query for the real chat smoke test. Confirm the trace displays `qwen3-max`, backend milliseconds, provider token usage when available, and one or more steps; confirm the final content remains incremental and no internal fields are present.
