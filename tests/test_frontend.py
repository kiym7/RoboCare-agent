"""静态检查：前端关键安全与流式行为是否接线。"""

from pathlib import Path


HTML = Path("static/index.html").read_text(encoding="utf-8")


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
    assert "/static/sse_parser.js" in HTML
    assert "new SseParser" in HTML
    assert "buffer.split('\\n\\n')" not in HTML


def test_frontend_connects_history_storage():
    for name in (
        "ChatHistory.loadState",
        "ChatHistory.saveState",
        "ChatHistory.searchConversations",
        "ChatHistory.deleteConversation",
    ):
        assert name in HTML


def test_frontend_batches_stream_updates_and_renders_trace_summary():
    assert "/static/stream_observer.js" in HTML
    assert "new FrameTextBuffer" in HTML
    assert "new TraceViewState" in HTML
    assert "data.type === 'trace'" in HTML
    assert "observability-drawer" in HTML


def test_frontend_sends_memory_without_duplicating_current_query():
    assert "ChatHistory.buildMemoryWindow" in HTML
    assert "JSON.stringify({ query, history })" in HTML


def test_frontend_preserves_partial_stream_content():
    assert "streamErrorPartial = data.partial === true" in HTML
    assert "finalizePartialAssistant(assistantContent, streamErrorMessage)" in HTML
