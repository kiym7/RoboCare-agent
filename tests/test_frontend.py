import re
from pathlib import Path


HTML = Path("static/index.html").read_text(encoding="utf-8")


def function_body(name: str) -> str:
    match = re.search(
        rf"(?:async )?function {name}\([^)]*\) \{{(.*?)(?=\n        (?:async )?function |\n        [a-zA-Z].*addEventListener)",
        HTML,
        re.S,
    )
    assert match, f"missing function: {name}"
    return match.group(1)


def test_frontend_uses_robot_care_desk_brand():
    assert "扫地机器人智护台" in HTML
    assert "知识问答 · 故障诊断 · 保养建议 · 使用报告" in HTML


def test_frontend_sanitizes_markdown_and_pins_libraries():
    assert "DOMPurify.sanitize" in HTML
    assert "marked@" in HTML
    assert "dompurify@" in HTML


def test_frontend_supports_cancel_and_quick_actions():
    assert "AbortController" in HTML
    assert "故障排查" in HTML
    assert "日常保养" in HTML
    assert "使用报告" in HTML


def test_frontend_uses_incremental_sse_parser():
    assert '/static/sse_parser.js' in HTML
    assert "new SseParser" in HTML
    assert "buffer.split('\\n\\n')" not in HTML


def test_frontend_has_home_and_history_navigation():
    assert '/static/chat_history.js?v=4' in HTML
    for element_id in (
        'homeBtn',
        'historyBtn',
        'newChatBtn',
        'historyDrawer',
        'historySearch',
        'historyList',
        'historyBackdrop',
    ):
        assert f'id="{element_id}"' in HTML
    assert "event.key === 'Escape'" in HTML
    assert "setNavigationDisabled" in HTML


def test_frontend_connects_history_storage_search_restore_and_delete():
    assert "ChatHistory.loadState" in HTML
    assert "ChatHistory.saveState" in HTML
    assert "ChatHistory.appendMessage" in HTML
    assert "ChatHistory.searchConversations" in HTML
    assert "ChatHistory.deleteConversation" in HTML
    assert "restoreConversation" in HTML
    assert "persistAssistantMessage" in HTML


def test_frontend_batches_stream_updates_and_renders_trace_summary():
    assert '/static/stream_observer.js' in HTML
    assert "new FrameTextBuffer" in HTML
    assert "new TraceViewState" in HTML
    assert "requestAnimationFrame" in HTML
    assert "data.type === 'trace'" in HTML
    assert "observability-drawer" in HTML
    assert "observability-step" in HTML
    assert "observability-summary" in HTML
    assert "总耗时" in HTML


def test_frontend_removes_only_the_user_role_label():
    assert "role === 'user' ? '你' : '智护台'" not in HTML
    assert "label.textContent = '智护台'" in HTML
    assert "mark.textContent = '护'" in HTML


def test_observability_uses_a_right_overlay_outside_the_composer():
    for element_id in (
        "observabilityBtn",
        "observabilityDrawer",
        "observabilityBackdrop",
        "observabilityCloseBtn",
        "observabilitySteps",
        "observabilitySummary",
    ):
        assert f'id="{element_id}"' in HTML

    composer = HTML.split('<div class="composer">', 1)[1].split("</div>", 1)[0]
    assert "observabilityBtn" not in composer
    assert 'role="dialog"' in HTML
    assert "aria-expanded" in HTML
    assert "openObservability" in HTML
    assert "closeObservability" in HTML
    assert "event.key === 'Escape'" in HTML


def test_messages_no_longer_contain_observability_panels():
    assert "attachTracePanel" not in HTML
    assert "renderTracePanel" not in HTML
    assert "trace-panel" not in HTML
    assert "new TraceViewState" in HTML
    assert "new FrameTextBuffer" in HTML


def test_frontend_sends_memory_without_duplicating_current_query():
    assert "ChatHistory.buildMemoryWindow" in HTML
    assert "JSON.stringify({ query, history })" in HTML
    memory_index = HTML.index("ChatHistory.buildMemoryWindow")
    persist_index = HTML.index("persistUserMessage(query)")
    assert memory_index < persist_index


def test_frontend_has_distinct_home_new_and_conversation_states():
    for element_id in (
        "homeRecentList",
        "homeRecentEmpty",
        "homeHistoryBtn",
        "newConversationEmpty",
        "composerArea",
    ):
        assert f'id="{element_id}"' in HTML

    assert "let viewState = 'home'" in HTML
    assert "isHomeView" not in HTML
    assert "function setViewState(nextState)" in HTML
    assert "setViewState('home')" in HTML
    assert "setViewState('new')" in HTML
    assert "setViewState('conversation')" in HTML
    assert 'composerArea.hidden = isHome' in HTML
    assert '[hidden] {' in HTML
    assert 'display: none !important' in HTML
    assert '.nav-button[aria-current="page"]' in HTML


def test_home_renders_three_recent_conversations_and_opens_history():
    assert "ChatHistory.recentConversations(historyState, 3)" in HTML
    assert "renderHomeRecentConversations" in HTML
    assert "homeRecentEmpty.hidden = conversations.length > 0" in HTML
    assert "homeHistoryBtn.addEventListener('click', openHistory)" in HTML


def test_navigation_transitions_keep_home_and_new_conversation_distinct():
    home = function_body("showHome")
    assert "currentConversationId = null" in home
    assert "ChatHistory.setActiveConversation(historyState, null)" in home
    assert "persistHistoryState()" in home
    assert "clearRenderedMessages()" in home
    assert "setViewState('home')" in home
    assert "renderHomeRecentConversations()" in home
    assert "ChatHistory.deleteConversation" not in home

    new = function_body("startNewConversation")
    assert "currentConversationId = null" in new
    assert "ChatHistory.setActiveConversation(historyState, null)" in new
    assert "persistHistoryState()" in new
    assert "clearRenderedMessages()" in new
    assert "setViewState('new')" in new
    assert "ChatHistory.createConversation" not in new
    assert "userInput.focus()" in new

    restore = function_body("restoreConversation")
    assert restore.index("setViewState('conversation')") < restore.index("createMessage(")

    send = function_body("sendMessage")
    assert "ensureActiveConversation()" in send
    assert "setViewState('conversation')" in send
    assert send.index("ensureActiveConversation()") < send.index("setViewState('conversation')")

    assert "startNewConversation();\n                sendMessage(button.dataset.query);" in HTML


def test_frontend_preserves_partial_stream_content_and_shows_retries():
    assert "let streamErrorPartial = false" in HTML
    assert "streamErrorPartial = data.partial === true" in HTML
    assert "if (streamErrorPartial && assistantContent)" in HTML
    assert "finalizePartialAssistant(assistantContent, streamErrorMessage)" in HTML
    partial = function_body("finalizePartialAssistant")
    assert "persistAssistantMessage(content)" in partial
    assert "notice.textContent = noticeText" in partial
    assert "persistAssistantMessage(noticeText)" not in partial
    assert "自动恢复 ${retries} 次" in HTML
