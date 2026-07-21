(function exposeChatHistory(root, factory) {
    const api = factory();
    if (typeof module === 'object' && module.exports) {
        module.exports = api;
    }
    root.ChatHistory = api;
}(typeof globalThis !== 'undefined' ? globalThis : this, function createApi() {
    const STORAGE_KEY = 'robot-care-chat-history-v1';
    const VERSION = 1;
    const MAX_CONVERSATIONS = 50;
    const MAX_TITLE_LENGTH = 32;
    const MAX_MEMORY_MESSAGES = 20;
    const MAX_MEMORY_MESSAGE_CHARS = 4000;
    const MAX_MEMORY_TOTAL_CHARS = 20000;

    function emptyState() {
        return { version: VERSION, activeConversationId: null, conversations: [] };
    }

    function titleFrom(content) {
        return Array.from(String(content).trim()).slice(0, MAX_TITLE_LENGTH).join('') || '新对话';
    }

    function sortAndTrim(state) {
        state.conversations.sort((left, right) => right.updatedAt.localeCompare(left.updatedAt));
        state.conversations = state.conversations.slice(0, MAX_CONVERSATIONS);
        if (!state.conversations.some(item => item.id === state.activeConversationId)) {
            state.activeConversationId = null;
        }
        return state;
    }

    function normalizeState(value) {
        if (!value || value.version !== VERSION || !Array.isArray(value.conversations)) {
            return emptyState();
        }
        const conversations = value.conversations.flatMap(item => {
            if (!item || typeof item.id !== 'string') return [];
            const messages = Array.isArray(item.messages)
                ? item.messages.filter(message => (
                    message
                    && (message.role === 'user' || message.role === 'assistant')
                    && typeof message.content === 'string'
                )).map(message => ({ role: message.role, content: message.content }))
                : [];
            const createdAt = typeof item.createdAt === 'string' ? item.createdAt : new Date(0).toISOString();
            const updatedAt = typeof item.updatedAt === 'string' ? item.updatedAt : createdAt;
            return [{
                id: item.id,
                title: typeof item.title === 'string' ? titleFrom(item.title) : '新对话',
                createdAt,
                updatedAt,
                messages,
            }];
        });
        return sortAndTrim({
            version: VERSION,
            activeConversationId: typeof value.activeConversationId === 'string'
                ? value.activeConversationId
                : null,
            conversations,
        });
    }

    function loadState(storage) {
        try {
            const raw = storage.getItem(STORAGE_KEY);
            return raw ? normalizeState(JSON.parse(raw)) : emptyState();
        } catch (_error) {
            return emptyState();
        }
    }

    function saveState(storage, state) {
        try {
            storage.setItem(STORAGE_KEY, JSON.stringify(normalizeState(state)));
            return true;
        } catch (_error) {
            return false;
        }
    }

    function getConversation(state, id) {
        return state.conversations.find(item => item.id === id) || null;
    }

    function createConversation(state, options = {}) {
        const cryptoApi = typeof globalThis !== 'undefined' ? globalThis.crypto : null;
        const id = options.id || (
            cryptoApi && typeof cryptoApi.randomUUID === 'function'
                ? cryptoApi.randomUUID()
                : `chat-${Date.now()}-${Math.random().toString(16).slice(2)}`
        );
        const now = options.now || new Date().toISOString();
        const conversation = { id, title: '新对话', createdAt: now, updatedAt: now, messages: [] };
        state.conversations.push(conversation);
        state.activeConversationId = id;
        sortAndTrim(state);
        return conversation;
    }

    function appendMessage(state, id, role, content, now = new Date().toISOString()) {
        const conversation = getConversation(state, id);
        if (!conversation) throw new Error(`Conversation not found: ${id}`);
        if (role !== 'user' && role !== 'assistant') throw new Error(`Unsupported role: ${role}`);
        const normalizedContent = String(content).trim();
        if (!normalizedContent) return conversation;
        conversation.messages.push({ role, content: normalizedContent });
        if (role === 'user' && !conversation.messages.some((message, index) => index < conversation.messages.length - 1 && message.role === 'user')) {
            conversation.title = titleFrom(normalizedContent);
        }
        conversation.updatedAt = now;
        state.activeConversationId = id;
        sortAndTrim(state);
        return conversation;
    }

    function setActiveConversation(state, id) {
        state.activeConversationId = getConversation(state, id) ? id : null;
        return state.activeConversationId;
    }

    function deleteConversation(state, id) {
        state.conversations = state.conversations.filter(item => item.id !== id);
        if (state.activeConversationId === id) state.activeConversationId = null;
        return state;
    }

    function searchConversations(state, query) {
        const normalizedQuery = String(query || '').trim().toLocaleLowerCase();
        const ordered = [...state.conversations].sort((left, right) => right.updatedAt.localeCompare(left.updatedAt));
        if (!normalizedQuery) return ordered;
        return ordered.filter(conversation => (
            conversation.title.toLocaleLowerCase().includes(normalizedQuery)
            || conversation.messages.some(message => message.content.toLocaleLowerCase().includes(normalizedQuery))
        ));
    }

    function recentConversations(state, limit = 3) {
        return [...state.conversations]
            .filter(conversation => conversation.messages.length > 0)
            .sort((left, right) => right.updatedAt.localeCompare(left.updatedAt))
            .slice(0, Math.max(0, limit));
    }

    function buildMemoryWindow(messages, options = {}) {
        const maxMessages = options.maxMessages || MAX_MEMORY_MESSAGES;
        const maxMessageChars = options.maxMessageChars || MAX_MEMORY_MESSAGE_CHARS;
        const maxTotalChars = options.maxTotalChars || MAX_MEMORY_TOTAL_CHARS;
        const selected = [];
        let totalChars = 0;

        for (let index = messages.length - 1; index >= 0; index -= 1) {
            if (selected.length >= maxMessages || totalChars >= maxTotalChars) break;
            const message = messages[index];
            if (
                !message
                || (message.role !== 'user' && message.role !== 'assistant')
                || typeof message.content !== 'string'
            ) continue;

            const contentChars = Array.from(message.content.trim())
                .slice(0, maxMessageChars);
            const remaining = maxTotalChars - totalChars;
            const content = contentChars.slice(0, remaining).join('');
            if (!content) continue;
            selected.unshift({ role: message.role, content });
            totalChars += contentChars.slice(0, remaining).length;
        }
        return selected;
    }

    return {
        STORAGE_KEY,
        emptyState,
        loadState,
        saveState,
        createConversation,
        appendMessage,
        searchConversations,
        recentConversations,
        deleteConversation,
        getConversation,
        setActiveConversation,
        buildMemoryWindow,
    };
}));
