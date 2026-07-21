# 本地聊天历史与主页导航 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修复快捷入口进入后无法返回主页的问题，并增加可搜索、可恢复、可删除的浏览器本地聊天历史。

**Architecture:** 将会话持久化和搜索提取到可在浏览器与 Node 共用的 `chat_history.js`；`index.html` 只负责抽屉、导航、消息渲染和流式状态联动。所有历史数据通过 DOM API 渲染，助手 Markdown 继续经过 DOMPurify。

**Tech Stack:** 原生 JavaScript、localStorage、Node test runner、pytest、现有 FastAPI 静态挂载。

---

当前目录不是 Git 仓库，不执行 commit 或 worktree 步骤。

### Task 1: 会话历史纯数据层

**Files:**
- Create: `static/chat_history.js`
- Create: `tests/chat_history.test.js`
- Create: `tests/test_chat_history_runner.py`

- [ ] 写 Node 失败测试，覆盖空状态、创建、首问标题、32 字截断、追加、更新时间排序、标题/正文搜索、删除当前会话、50 条上限和损坏 JSON 恢复。
- [ ] 运行 `node --test tests/chat_history.test.js`，确认模块缺失。
- [ ] 实现 CommonJS + 浏览器全局兼容的 `ChatHistory`，公开 `emptyState/loadState/saveState/createConversation/appendMessage/searchConversations/deleteConversation/getConversation/setActiveConversation`。
- [ ] 新增 pytest runner，使 Node 历史测试进入 `python -m pytest`。
- [ ] 运行 Node 和 pytest runner 测试。

### Task 2: 主页与历史抽屉结构

**Files:**
- Modify: `tests/test_frontend.py`
- Modify: `static/index.html`

- [ ] 先扩展前端失败测试：加载 `/static/chat_history.js`；存在主页、历史、新对话按钮；存在 drawer/search/list/backdrop；存在 Escape 和删除处理；导航受 `isStreaming` 控制。
- [ ] 运行目标测试确认失败。
- [ ] 在顶部增加三个导航按钮；新增左侧历史抽屉、搜索框、列表、空状态和遮罩。
- [ ] 增加桌面/手机抽屉样式、键盘焦点、Escape 关闭和 `aria` 状态。
- [ ] 运行前端静态测试和 JavaScript 语法检查。

### Task 3: 会话持久化、恢复与搜索联动

**Files:**
- Modify: `static/index.html`
- Modify: `tests/test_frontend.py`

- [ ] 写失败静态测试，要求调用 `ChatHistory.loadState`、`appendMessage`、`searchConversations`、`deleteConversation`，历史助手内容经 `DOMPurify.sanitize`，临时占位不持久化。
- [ ] 运行测试确认联动缺失。
- [ ] 页面启动时读取历史并恢复活动会话；首次发送创建会话，用户消息立即保存，助手最终/停止/错误消息保存。
- [ ] 实现主页、新对话、历史恢复、实时搜索和单条删除；恢复历史不调用后端。
- [ ] 流式期间禁用主页、新对话、历史切换和删除，停止按钮保持可用。
- [ ] 运行前端、Node 历史和现有 SSE 测试。

### Task 4: 完整验证与本地预览

- [ ] 运行 `python -m pytest -q`。
- [ ] 运行 `node --test tests/chat_history.test.js tests/sse_parser.test.js`。
- [ ] 运行前端内联脚本、`chat_history.js` 和 `sse_parser.js` 语法检查。
- [ ] 启动 8502，验证主页、两个静态模块和健康接口返回 200。
- [ ] 保持新版服务运行并交付预览地址。
