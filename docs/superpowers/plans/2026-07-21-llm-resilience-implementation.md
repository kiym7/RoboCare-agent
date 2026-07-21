# LLM Streaming Resilience Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 LLM 流式聊天增加正文输出前最多两次的短暂故障重试，并在正文输出后发生中断时保留部分回答。

**Architecture:** 在 SSE 边界实现受控的多次 Agent 流尝试，因为该边界能够准确判断正文是否已经对客户端可见。独立的韧性模块负责异常分类和退避计算；环境变量由 `AppSettings` 校验；前端只负责保留部分正文并展示公开恢复状态。

**Tech Stack:** Python 3.11、FastAPI、asyncio、LangChain/LangGraph、ChatTongyi、SSE、原生 JavaScript、pytest、Node test。

**Repository note:** `D:\agent_project\agent01` 当前不是有效 Git 仓库。以下任务用 RED/GREEN 测试检查点替代 commit，不执行或声称任何 Git 提交、分支或 PR 操作。

---

### Task 1: Retry settings, policy, and transient-error classification

**Files:**
- Create: `agent/resilience.py`
- Modify: `utils/settings.py`
- Modify: `tests/test_settings_context.py`
- Create: `tests/test_llm_resilience.py`

- [ ] **Step 1: Write failing environment-setting tests**

In `tests/test_settings_context.py`, add tests that clear the three retry variables, verify defaults `2/300/1200`, then set explicit values and verify overrides. Add parameterized invalid cases for negative retries, negative base delay, and max delay below base delay:

```python
def test_retry_settings_use_safe_defaults(monkeypatch):
    for name in (
        "LLM_MAX_RETRIES",
        "LLM_RETRY_BASE_DELAY_MS",
        "LLM_RETRY_MAX_DELAY_MS",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = AppSettings.from_env()

    assert settings.llm_max_retries == 2
    assert settings.llm_retry_base_delay_ms == 300
    assert settings.llm_retry_max_delay_ms == 1200


def test_retry_settings_read_environment(monkeypatch):
    monkeypatch.setenv("LLM_MAX_RETRIES", "3")
    monkeypatch.setenv("LLM_RETRY_BASE_DELAY_MS", "125")
    monkeypatch.setenv("LLM_RETRY_MAX_DELAY_MS", "900")

    settings = AppSettings.from_env()

    assert (
        settings.llm_max_retries,
        settings.llm_retry_base_delay_ms,
        settings.llm_retry_max_delay_ms,
    ) == (3, 125, 900)
```

The invalid tests must assert a `ValueError` that names the invalid environment variable and never includes unrelated environment values.

- [ ] **Step 2: Run settings tests and verify RED**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider tests/test_settings_context.py
```

Expected: FAIL because `AppSettings` does not expose the retry fields.

- [ ] **Step 3: Add retry settings with validation**

Extend `AppSettings` with defaults so existing explicit constructors remain compatible:

```python
llm_max_retries: int = 2
llm_retry_base_delay_ms: int = 300
llm_retry_max_delay_ms: int = 1200
```

In `from_env`, parse integers, reject negative retry/base values, and reject a max delay below the base delay. Return all three fields from `cls(...)`.

- [ ] **Step 4: Run settings tests and verify GREEN**

Run the Step 2 command. Expected: all settings tests PASS.

- [ ] **Step 5: Write failing retry-policy and classifier tests**

Create `tests/test_llm_resilience.py`. Cover `requests.exceptions.ConnectionError`, `requests.exceptions.Timeout`, `httpx.ConnectError`, HTTP 408/429/500/503, HTTP 400/401/403, `ValueError`, and deterministic backoff:

```python
def test_retry_delay_uses_exponential_cap_and_bounded_jitter():
    policy = RetryPolicy(max_retries=2, base_delay_ms=300, max_delay_ms=500)

    assert retry_delay_seconds(policy, retry_index=0, random_value=0.0) == 0.3
    assert retry_delay_seconds(policy, retry_index=1, random_value=0.0) == 0.5
    assert retry_delay_seconds(policy, retry_index=1, random_value=1.0) == 0.6


@pytest.mark.parametrize("status", [408, 429, 500, 503])
def test_transient_http_status_is_retryable(status):
    response = requests.Response()
    response.status_code = status
    error = requests.HTTPError(response=response)
    assert is_retryable_llm_error(error) is True


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_deterministic_http_status_is_not_retryable(status):
    response = requests.Response()
    response.status_code = status
    error = requests.HTTPError(response=response)
    assert is_retryable_llm_error(error) is False
```

Also assert `retry_reason(...)` returns only public categories such as `connection`, `timeout`, `http_429`, `http_5xx`, and `not_retryable`.

- [ ] **Step 6: Run classifier tests and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_llm_resilience.py
```

Expected: collection FAIL because `agent.resilience` does not exist.

- [ ] **Step 7: Implement the focused resilience module**

Create `agent/resilience.py` with:

```python
from dataclasses import dataclass

import httpx
import requests


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 2
    base_delay_ms: int = 300
    max_delay_ms: int = 1200


def _status_code(error: BaseException) -> int | None:
    response = getattr(error, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def is_retryable_llm_error(error: BaseException) -> bool:
    status = _status_code(error)
    if status is not None:
        return status in {408, 429} or 500 <= status <= 599
    return isinstance(
        error,
        (
            TimeoutError,
            ConnectionError,
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            httpx.TimeoutException,
            httpx.NetworkError,
        ),
    )


def retry_reason(error: BaseException) -> str:
    status = _status_code(error)
    if status == 429:
        return "http_429"
    if status is not None and 500 <= status <= 599:
        return "http_5xx"
    if status == 408 or isinstance(error, (TimeoutError, requests.exceptions.Timeout, httpx.TimeoutException)):
        return "timeout"
    if is_retryable_llm_error(error):
        return "connection"
    return "not_retryable"


def retry_delay_seconds(
    policy: RetryPolicy,
    retry_index: int,
    random_value: float,
) -> float:
    bounded_random = min(1.0, max(0.0, random_value))
    base_ms = min(
        policy.max_delay_ms,
        policy.base_delay_ms * (2 ** retry_index),
    )
    return (base_ms / 1000) * (1 + 0.2 * bounded_random)
```

- [ ] **Step 8: Run policy, classifier, and settings tests and verify GREEN**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_llm_resilience.py tests/test_settings_context.py
```

Expected: all selected tests PASS.

### Task 2: Disable overlapping provider retries

**Files:**
- Modify: `model/factory.py`
- Create: `tests/test_model_factory.py`

- [ ] **Step 1: Write the failing factory test**

```python
def test_chat_model_leaves_retries_to_the_sse_policy(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")

    model = ChatModelFactory().generator()

    assert model.max_retries == 1
```

`1` is one provider attempt because ChatTongyi passes the value to tenacity `stop_after_attempt`.

- [ ] **Step 2: Run the factory test and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_model_factory.py
```

Expected: FAIL because the current ChatTongyi default is `10`.

- [ ] **Step 3: Configure a single provider attempt**

Change the factory construction to:

```python
return ChatTongyi(
    model=rag_conf["chat_model_name"],
    max_retries=1,
)
```

- [ ] **Step 4: Run the factory test and verify GREEN**

Run the Step 2 command. Expected: PASS.

### Task 3: Retry an Agent stream only before public content

**Files:**
- Modify: `server.py`
- Modify: `tests/test_stream_control.py`

- [ ] **Step 1: Write a failing transient-recovery test**

Add a scripted agent whose first stream emits a failed trace then raises `requests.ConnectionError`, while its second stream emits one successful trace and one content event. Call `sse_generator` with a zero-delay policy:

```python
policy = RetryPolicy(max_retries=2, base_delay_ms=0, max_delay_ms=0)
frames = [
    frame
    async for frame in sse_generator(
        agent,
        "hello",
        CONTEXT.copy(),
        timeout_seconds=1,
        retry_policy=policy,
        random_source=lambda: 0.0,
    )
]
events = decoded_events(frames)

assert agent.calls == 2
assert [event.get("content") for event in events if event.get("type") == "content"] == ["恢复后的回答"]
assert all(event.get("request_id") != "discarded-attempt" for event in events)
assert events[-1]["status"] == "success"
assert events[-1]["retries"] == 1
```

The fake stream must implement `aclose()` so the test also asserts both attempt streams are closed.

- [ ] **Step 2: Run the recovery test and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_stream_control.py -k "retry or recover"
```

Expected: FAIL because `sse_generator` has no `retry_policy` argument and calls the Agent only once.

- [ ] **Step 3: Add retry-policy inputs to `sse_generator`**

Add keyword parameters after `history` to preserve existing callers:

```python
retry_policy: RetryPolicy | None = None,
random_source: Callable[[], float] = random.random,
sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
```

Initialize `policy = retry_policy or RetryPolicy()`, `retries = 0`, `public_content_started = False`, and include `"retries": retries` in every summary.

- [ ] **Step 4: Implement the attempt loop inside the existing total timeout**

Keep one outer `asyncio.timeout(timeout_seconds)`. For each attempt:

1. Copy the original public context with `attempt_context = dict(base_context)`.
2. Create a fresh Agent stream with the same query/history and attempt context.
3. Append pre-content trace events to `pending_events` without yielding them.
4. On first non-empty content, yield and account for all pending events, then yield content and set `public_content_started = True`.
5. On normal completion without content, flush pending events.
6. Always close the current attempt stream in its own `finally` block.
7. On a retryable error before content and while `retries < policy.max_retries`, discard pending events, increment `retries`, log only `request_id/retry/reason/delay_ms`, await the delay, and start another attempt.
8. Re-raise any non-retryable error, exhausted error, cancellation, or post-content error to the existing outer handling.

Use one local `account(event)` helper so token and step totals are updated only for trace events actually sent to the client.

- [ ] **Step 5: Pass settings from the chat endpoint**

Construct and pass:

```python
retry_policy=RetryPolicy(
    max_retries=settings.llm_max_retries,
    base_delay_ms=settings.llm_retry_base_delay_ms,
    max_delay_ms=settings.llm_retry_max_delay_ms,
),
```

Do not add retry values to the client request body.

- [ ] **Step 6: Run the recovery test and verify GREEN**

Run the Step 2 command. Expected: the recovery test PASS and the original stream-control tests remain green.

- [ ] **Step 7: Add exhausted and non-retryable RED tests**

Add two tests:

- Three consecutive connection errors with `max_retries=2` produce exactly three Agent calls, a safe `failed` summary with `retries=2`, an error event, and `[DONE]`.
- A `ValueError("private-deterministic-error")` produces one Agent call, no retry, a safe error, and no private string in frames or logs.

Run the selected tests and verify they FAIL until final-failure logging and summary fields are correct.

- [ ] **Step 8: Make final failure logging privacy-safe and verify GREEN**

Replace `logger.exception(...)` in the final generic failure handler with a message that includes only request ID and a public category. Never pass the exception object or use `exc_info=True`.

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_stream_control.py tests/test_logging_privacy.py
```

Expected: all selected tests PASS and private error markers are absent from SSE and captured logs.

### Task 4: Preserve partial answers and expose recovery count

**Files:**
- Modify: `server.py`
- Modify: `static/index.html`
- Modify: `tests/test_stream_control.py`
- Modify: `tests/test_frontend.py`
- Modify: `tests/stream_observer.test.js`

- [ ] **Step 1: Write the failing post-content interruption test**

Use an Agent that yields `{"type": "content", "content": "已经生成的部分"}` and then raises a retryable connection error. Assert:

```python
assert agent.calls == 1
assert events[0]["content"] == "已经生成的部分"
assert events[-2] == {
    "error": "连接短暂中断，当前内容已保留，可以继续追问",
    "partial": True,
}
assert events[-1]["phase"] == "summary"
assert events[-1]["status"] == "partial"
assert events[-1]["retries"] == 0
assert frames[-1] == "data: [DONE]\n\n"
```

- [ ] **Step 2: Run the post-content test and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_stream_control.py -k partial
```

Expected: FAIL because the current generic error event has no `partial` flag and summary status is `failed`.

- [ ] **Step 3: Emit a partial-safe SSE ending**

In the generic exception handler, branch on `public_content_started`. For partial output, emit the public partial error above, `summary("partial")`, and `[DONE]`. For pre-content failure, keep the generic safe error and `summary("failed")`.

- [ ] **Step 4: Run the post-content test and verify GREEN**

Run the Step 2 command. Expected: PASS.

- [ ] **Step 5: Write failing frontend preservation tests**

In `tests/test_frontend.py`, assert the page:

- Tracks `streamErrorPartial` separately from `streamErrorMessage`.
- Calls `finalizePartialAssistant(assistantContent, streamErrorMessage)` only when partial content exists.
- Does not pass the partial interruption text to `setAssistantError`.
- Renders `自动恢复 ${retries} 次` when summary retries are positive.

In `tests/stream_observer.test.js`, apply a summary with `retries: 1` and assert `state.summary.retries === 1`.

- [ ] **Step 6: Run frontend tests and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_frontend.py
node --test tests/stream_observer.test.js
```

Expected: Python frontend test FAIL because partial handling and retry text are absent. The Node assertion documents summary passthrough and may already pass because summaries are copied transparently.

- [ ] **Step 7: Implement non-persistent partial notice**

Add `.stream-notice` styling using existing muted peach colors. Implement:

```javascript
function finalizePartialAssistant(content, noticeText) {
    const message = document.getElementById('currentAssistant');
    if (!message) return;
    const body = message.querySelector('.message-content');
    renderMarkdownContent(body, content);
    message.classList.remove('thinking');
    message.classList.add('partial');
    message.removeAttribute('id');
    persistAssistantMessage(content);

    const notice = document.createElement('p');
    notice.className = 'stream-notice';
    notice.textContent = noticeText;
    message.querySelector('.message-column').appendChild(notice);
    scrollToBottom();
}
```

Track `streamErrorPartial = false`; set it from `data.partial === true`; after `textBuffer.finish()`, call `finalizePartialAssistant(...)` and do not throw when both the flag and partial content exist. The notice must not be passed to `persistAssistantMessage`.

Update observability summary rendering:

```javascript
const recovery = Number.isInteger(retries) && retries > 0
    ? ` · 自动恢复 ${retries} 次`
    : '';
```

Append `recovery` to the detailed summary, not to the compact button when retries are zero.

- [ ] **Step 8: Run frontend tests and syntax checks and verify GREEN**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_frontend.py
node --test tests/stream_observer.test.js
node -e "const fs=require('fs');const h=fs.readFileSync('static/index.html','utf8');const b=[...h.matchAll(/<script(?:\\s[^>]*)?>([\\s\\S]*?)<\\/script>/g)].map(x=>x[1]).filter(x=>x.trim());b.forEach(x=>new Function(x));console.log('inline scripts valid')"
```

Expected: all tests and inline syntax checks PASS.

### Task 5: Preserve timeout, cancellation, disconnect, and resource cleanup

**Files:**
- Modify: `tests/test_stream_control.py`
- Modify: `server.py` only if a RED test exposes a gap

- [ ] **Step 1: Write a failing timeout-during-backoff test**

Use a first attempt that immediately raises a retryable error, a policy with a 50 ms delay, and `timeout_seconds=0.01`. Assert the Agent is called once, the summary is `timeout`, `[DONE]` exists, and no second attempt begins.

- [ ] **Step 2: Run the timeout test and verify RED or documented GREEN**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_stream_control.py -k backoff
```

Expected: RED until the retry sleep is inside the single outer `asyncio.timeout`. If it passes immediately, record that the test proves the intended placement and do not alter production code for this step.

- [ ] **Step 3: Write cancellation and disconnect tests**

Add:

- An Agent raising `asyncio.CancelledError` and assert `sse_generator` re-raises it without retry.
- A disconnect callback that becomes true after the first transient failure and assert no retry stream is created and no SSE frames are emitted after disconnect.
- A multi-attempt tracking stream assertion that every created stream has `closed is True`.

- [ ] **Step 4: Run the control tests and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_stream_control.py -k "cancel or disconnect or closed"
```

Expected: any missing disconnect-before-retry or per-attempt-close behavior FAILS for the intended reason.

- [ ] **Step 5: Make the smallest control-flow correction**

Keep these checks in the attempt loop:

```python
if is_disconnected is not None and await is_disconnected():
    return
```

Run them before creating a stream, after catching a retryable failure, and after the retry delay. Keep `except asyncio.CancelledError: raise` outside all retryable exception handling, and keep per-attempt `aclose()` in `finally`.

- [ ] **Step 6: Run all stream-control tests and verify GREEN**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_stream_control.py
```

Expected: all stream timeout, disconnect, close, observability, retry and partial tests PASS.

### Task 6: Full regression, privacy scan, and local live smoke

**Files:**
- Verify all modified files; no new production behavior in this task.

- [ ] **Step 1: Run the complete automated suite without caches**

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider
node --test tests/chat_history.test.js tests/sse_parser.test.js tests/stream_observer.test.js
```

Expected: zero failures. Only the two already documented third-party deprecation warnings may remain.

- [ ] **Step 2: Run syntax and privacy checks**

Check all static JavaScript with `node --check`, compile every inline `<script>` with `new Function`, parse every Python file with `ast.parse`, and scan source for removed brands and hard-coded 32-character secrets. Exclude `.env`, `API.txt`, `data`, and `chroma_db` from content scans and never print their values.

Expected: all syntax checks pass; no removed brands or source secret literals are reported.

- [ ] **Step 3: Restart the local service safely**

Inspect the process listening on port 8502. Stop it only if it is the known Python uvicorn process for this workspace. Start:

```powershell
Start-Process -FilePath 'D:\anaconda3\python.exe' `
  -ArgumentList '-B','-m','uvicorn','server:app','--host','0.0.0.0','--port','8502' `
  -WorkingDirectory 'D:\agent_project\agent01' `
  -WindowStyle Hidden
```

Poll `/api/health` for at most 30 seconds. Expected: HTTP 200 and `agent_ready=true`.

- [ ] **Step 4: Perform a real SSE success smoke**

POST a short query with empty history. Buffer the response only for verification and print booleans/counts, not the model answer. Assert HTTP 200, content exists, a trace summary exists, `retries` is present, and `[DONE]` is received.

- [ ] **Step 5: Perform deterministic retry and partial smokes without provider manipulation**

Use the tested fake Agents through `sse_generator` in a local Python verification command:

- Fail once before content then succeed: one final content sequence and `retries=1`.
- Emit content then fail: one Agent call, partial error, partial summary, and `[DONE]`.

Expected: both deterministic smokes pass without requiring a real provider outage.

- [ ] **Step 6: Review the implementation against the design**

Confirm every design requirement is represented by code and a passing test: bounded retries, transient-only classification, no post-content replay, partial preservation, total timeout, cancellation, disconnect, stream closing, retry observability, privacy-safe logs, environment configuration, and no fallback provider.
