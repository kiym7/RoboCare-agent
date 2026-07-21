# Home Workbench Navigation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将“主页”改为无输入栏的功能工作台，将“新对话”改为独立空白聊天页，并保持已有聊天、历史记忆和流式能力不变。

**Architecture:** 前端使用单一 `viewState` 管理 `home`、`new`、`conversation` 三种状态，由统一函数控制工作台、空状态、composer 和导航选中样式。现有 `ChatHistory` 增加最近非空对话查询，主页只读取现有 localStorage 数据，不改变持久化格式。

**Tech Stack:** 原生 HTML/CSS/JavaScript、Node test、pytest 静态集成测试。

**Repository note:** 当前 `D:\agent_project\agent01` 不是有效 Git 仓库，测试检查点替代 commit，不能伪造 Git 操作。

---

### Task 1: Recent non-empty conversations

**Files:**
- Modify: `static/chat_history.js`
- Modify: `tests/chat_history.test.js`

- [ ] **Step 1: Write failing recent-conversation tests**

Add a test with five conversations: one empty and four non-empty with different `updatedAt` values. Assert:

```javascript
const recent = ChatHistory.recentConversations(state, 3);
assert.deepEqual(recent.map(item => item.id), ['newest', 'middle', 'older']);
assert.ok(recent.every(item => item.messages.length > 0));
```

Also assert the returned array is a new array and does not reorder `state.conversations`.

- [ ] **Step 2: Run test and verify RED**

Run:

```powershell
node --test tests/chat_history.test.js
```

Expected: FAIL because `recentConversations` is not exported.

- [ ] **Step 3: Implement recent conversation selection**

Add and export:

```javascript
function recentConversations(state, limit = 3) {
    return [...state.conversations]
        .filter(conversation => conversation.messages.length > 0)
        .sort((left, right) => right.updatedAt.localeCompare(left.updatedAt))
        .slice(0, Math.max(0, limit));
}
```

Do not mutate, version, or migrate stored history.

- [ ] **Step 4: Run test and verify GREEN**

Run the Step 2 command. Expected: all chat-history tests PASS.

### Task 2: Three explicit page states and distinct markup

**Files:**
- Modify: `static/index.html`
- Modify: `tests/test_frontend.py`

- [ ] **Step 1: Write failing structural tests**

Assert the page contains `homeRecentList`、`homeRecentEmpty`、`newConversationEmpty` and `composerArea`. Assert JavaScript declares `let viewState = 'home'`, contains `setViewState('home')`、`setViewState('new')`、`setViewState('conversation')`, and no longer declares or reads `isHomeView`. Assert CSS has `[aria-current="page"]` and the composer is hidden through the `hidden` property only in home state.

- [ ] **Step 2: Run test and verify RED**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider tests/test_frontend.py
```

Expected: FAIL because the page still uses `isHomeView` and has no distinct new-conversation state.

- [ ] **Step 3: Add workbench recent-conversation markup**

Inside the existing `welcome` workbench, after quick actions, add:

```html
<section class="home-recent" aria-labelledby="homeRecentTitle">
    <div class="home-recent-heading">
        <h2 id="homeRecentTitle">最近对话</h2>
        <button id="homeHistoryBtn" type="button">查看全部</button>
    </div>
    <div id="homeRecentList" class="home-recent-list"></div>
    <p id="homeRecentEmpty" class="home-recent-empty">还没有对话记录</p>
</section>
```

Add a sibling empty state:

```html
<section id="newConversationEmpty" class="new-conversation-empty" hidden>
    <p class="eyebrow">NEW CONVERSATION</p>
    <h1>开始一段新对话</h1>
    <p>描述问题，我会结合当前会话继续协助。</p>
</section>
```

Add `id="composerArea"` to the existing footer without moving or recreating the textarea and send button.

- [ ] **Step 4: Implement the central state renderer**

Replace `isHomeView` with `viewState` and add:

```javascript
function setViewState(nextState) {
    viewState = nextState;
    const isHome = nextState === 'home';
    const isNew = nextState === 'new';
    welcome.classList.toggle('is-hidden', !isHome);
    newConversationEmpty.hidden = !isNew;
    composerArea.hidden = isHome;
    if (isHome) homeBtn.setAttribute('aria-current', 'page');
    else homeBtn.removeAttribute('aria-current');
    if (isNew) newChatBtn.setAttribute('aria-current', 'page');
    else newChatBtn.removeAttribute('aria-current');
}
```

Add a selected navigation style for `.nav-button[aria-current="page"]` using the existing soft peach variables. Add responsive styles for the recent cards and ensure `[hidden] { display: none !important; }`.

- [ ] **Step 5: Render recent conversation buttons**

Implement `renderHomeRecentConversations()` using `ChatHistory.recentConversations(historyState, 3)`. Each item is a button containing title and `formatHistoryTime(updatedAt)`; clicking calls `restoreConversation(id)`. Toggle `homeRecentEmpty.hidden` based on results. `homeHistoryBtn` opens the existing history drawer.

- [ ] **Step 6: Run structural tests and verify GREEN**

Run the Step 2 command and extract inline scripts to temporary UTF-8 `.js` files for `node --check`. Expected: frontend tests and syntax PASS.

### Task 3: Navigation transitions and feature-card behavior

**Files:**
- Modify: `static/index.html`
- Modify: `tests/test_frontend.py`

- [ ] **Step 1: Write failing transition tests**

Add static integration assertions for these exact behaviors:

```text
showHome: clears rendered messages, clears activeConversationId, persists, setViewState('home'), renders recent list
startNewConversation: clears activeConversationId, persists, clears messages, setViewState('new'), focuses input
restoreConversation: setViewState('conversation') before rendering messages
sendMessage: creates a conversation lazily and then setViewState('conversation')
quick actions: call startNewConversation() before sendMessage(preset)
```

Assert `showHome` does not call `ChatHistory.deleteConversation` and `startNewConversation` does not call `ChatHistory.createConversation`.

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
python -m pytest -q -p no:cacheprovider tests/test_frontend.py tests/test_chat_history_runner.py
```

Expected: FAIL until all transitions use `viewState`.

- [ ] **Step 3: Implement home, new, and conversation transitions**

Update `showHome()` to clear the active ID via `ChatHistory.setActiveConversation(historyState, null)`, persist, clear messages, call `setViewState('home')`, render recent conversations and hide composer. Update `startNewConversation()` to clear the active ID, persist, clear messages, call `setViewState('new')`, close drawers, clear and resize the textarea, then focus it. It must not create a conversation.

Update `restoreConversation()` to call `setViewState('conversation')`, restore the selected ID and render messages. Update `sendMessage()` so `ensureActiveConversation()` remains the only creation point and `setViewState('conversation')` runs immediately after the user message is created.

- [ ] **Step 4: Make workbench actions start clean chats**

Change each quick-action click handler to:

```javascript
button.addEventListener('click', () => {
    startNewConversation();
    sendMessage(button.dataset.query);
});
```

Bind `homeHistoryBtn` to the existing `openHistory`. Keep navigation disabled while streaming.

- [ ] **Step 5: Preserve initial-load behavior**

On load, restore a valid active conversation containing messages; otherwise call `showHome()`. Deleting the active conversation continues to call `showHome()`. `hideWelcome()` must also hide `newConversationEmpty` so message rendering never overlaps an empty state.

- [ ] **Step 6: Run transition tests and verify GREEN**

Run the Step 2 command plus inline JavaScript syntax check. Expected: all tests PASS.

### Task 4: Full regression and live navigation smoke

**Files:**
- Verify only; no new source files.

- [ ] **Step 1: Run complete tests without caches**

Run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider
node --test tests/chat_history.test.js tests/sse_parser.test.js tests/stream_observer.test.js
```

Expected: zero failures; only the two documented third-party deprecation warnings may remain.

- [ ] **Step 2: Run JavaScript, privacy, and legacy scans**

Check all static and inline JavaScript syntax, Python AST, removed-brand matches, secret leakage and generated artifacts. Preserve `.env`, `API.txt`, `data` and `chroma_db`.

- [ ] **Step 3: Restart local service**

Verify the 8502 listener is the known Python uvicorn process, stop it, and restart `D:\anaconda3\python.exe -B -m uvicorn server:app --host 0.0.0.0 --port 8502` in a hidden background process.

- [ ] **Step 4: Perform live smoke checks**

Verify health and page return 200. Inspect served markup for the workbench, recent list, blank new-conversation state, hidden composer support and all event bindings. Send one query with empty history to verify SSE、token summary and `[DONE]`; ensure history-memory, high德 weather and right-side observability assets remain available.
