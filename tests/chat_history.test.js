const test = require('node:test');
const assert = require('node:assert/strict');

const ChatHistory = require('../static/chat_history.js');


function memoryStorage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem(key) { return values.has(key) ? values.get(key) : null; },
    setItem(key, value) { values.set(key, value); },
    removeItem(key) { values.delete(key); },
  };
}


test('creates a conversation and derives its title from the first user message', () => {
  const state = ChatHistory.emptyState();
  ChatHistory.createConversation(state, { id: 'c1', now: '2026-07-21T12:00:00.000Z' });
  const longQuestion = '一二三四五六七八九十一二三四五六七八九十一二三四五六七八九十一二三四五六七八九十';

  ChatHistory.appendMessage(state, 'c1', 'user', `  ${longQuestion}  `, '2026-07-21T12:01:00.000Z');

  assert.equal(state.activeConversationId, 'c1');
  assert.equal(ChatHistory.getConversation(state, 'c1').title, Array.from(longQuestion).slice(0, 32).join(''));
  assert.equal(ChatHistory.getConversation(state, 'c1').messages[0].content, longQuestion);
});


test('creates a usable id when the browser does not provide one', () => {
  const state = ChatHistory.emptyState();

  const conversation = ChatHistory.createConversation(state, {
    now: '2026-07-21T12:00:00.000Z',
  });

  assert.equal(typeof conversation.id, 'string');
  assert.ok(conversation.id.length > 8);
  assert.equal(state.activeConversationId, conversation.id);
});


test('sorts by update time and searches titles or message bodies', () => {
  const state = ChatHistory.emptyState();
  ChatHistory.createConversation(state, { id: 'old', now: '2026-07-21T10:00:00.000Z' });
  ChatHistory.appendMessage(state, 'old', 'user', '边刷不转', '2026-07-21T10:01:00.000Z');
  ChatHistory.createConversation(state, { id: 'new', now: '2026-07-21T11:00:00.000Z' });
  ChatHistory.appendMessage(state, 'new', 'user', '日常清洁建议', '2026-07-21T11:01:00.000Z');
  ChatHistory.appendMessage(state, 'new', 'assistant', '记得清理滤网', '2026-07-21T11:02:00.000Z');

  assert.deepEqual(ChatHistory.searchConversations(state, '').map(item => item.id), ['new', 'old']);
  assert.deepEqual(ChatHistory.searchConversations(state, '边刷').map(item => item.id), ['old']);
  assert.deepEqual(ChatHistory.searchConversations(state, '滤网').map(item => item.id), ['new']);
});


test('returns the three most recent non-empty conversations without mutating state', () => {
  const state = ChatHistory.emptyState();
  const items = [
    ['older', '2026-07-21T08:00:00.000Z', true],
    ['empty', '2026-07-21T12:00:00.000Z', false],
    ['newest', '2026-07-21T11:00:00.000Z', true],
    ['oldest', '2026-07-21T07:00:00.000Z', true],
    ['middle', '2026-07-21T10:00:00.000Z', true],
  ];
  for (const [id, now, hasMessage] of items) {
    ChatHistory.createConversation(state, { id, now });
    if (hasMessage) ChatHistory.appendMessage(state, id, 'user', id, now);
  }
  const originalOrder = state.conversations.map(item => item.id);

  const recent = ChatHistory.recentConversations(state, 3);

  assert.deepEqual(recent.map(item => item.id), ['newest', 'middle', 'older']);
  assert.ok(recent.every(item => item.messages.length > 0));
  assert.notEqual(recent, state.conversations);
  assert.deepEqual(state.conversations.map(item => item.id), originalOrder);
});


test('deleting the active conversation clears the active id', () => {
  const state = ChatHistory.emptyState();
  ChatHistory.createConversation(state, { id: 'c1', now: '2026-07-21T12:00:00.000Z' });

  ChatHistory.deleteConversation(state, 'c1');

  assert.equal(state.activeConversationId, null);
  assert.equal(state.conversations.length, 0);
});


test('keeps only the 50 most recently updated conversations', () => {
  const state = ChatHistory.emptyState();
  for (let index = 0; index < 51; index += 1) {
    const time = new Date(Date.UTC(2026, 0, 1, 0, index)).toISOString();
    ChatHistory.createConversation(state, { id: `c${index}`, now: time });
    ChatHistory.appendMessage(state, `c${index}`, 'user', `question ${index}`, time);
  }

  assert.equal(state.conversations.length, 50);
  assert.equal(ChatHistory.getConversation(state, 'c0'), null);
  assert.equal(ChatHistory.searchConversations(state, '')[0].id, 'c50');
});


test('persists valid state and recovers from corrupted storage', () => {
  const storage = memoryStorage();
  const state = ChatHistory.emptyState();
  ChatHistory.createConversation(state, { id: 'c1', now: '2026-07-21T12:00:00.000Z' });
  ChatHistory.appendMessage(state, 'c1', 'user', '你好', '2026-07-21T12:01:00.000Z');
  ChatHistory.saveState(storage, state);

  assert.equal(ChatHistory.loadState(storage).conversations[0].messages[0].content, '你好');

  const broken = memoryStorage({ [ChatHistory.STORAGE_KEY]: '{not-json' });
  assert.deepEqual(ChatHistory.loadState(broken), ChatHistory.emptyState());
});


test('builds a chronological memory window from the latest 20 messages', () => {
  const messages = Array.from({ length: 25 }, (_, index) => ({
    role: index % 2 === 0 ? 'user' : 'assistant',
    content: `message-${index}`,
  }));

  const memory = ChatHistory.buildMemoryWindow(messages);

  assert.equal(memory.length, 20);
  assert.equal(memory[0].content, 'message-5');
  assert.equal(memory[19].content, 'message-24');
  assert.deepEqual(memory.map(item => item.role), messages.slice(5).map(item => item.role));
});


test('memory window enforces per-message and total character limits', () => {
  const messages = Array.from({ length: 8 }, (_, index) => ({
    role: index % 2 === 0 ? 'user' : 'assistant',
    content: String(index).repeat(5000),
  }));

  const memory = ChatHistory.buildMemoryWindow(messages);
  const totalCharacters = memory.reduce((total, item) => total + item.content.length, 0);

  assert.ok(memory.every(item => item.content.length <= 4000));
  assert.ok(totalCharacters <= 20000);
  assert.equal(memory.at(-1).content, '7'.repeat(4000));
});


test('memory window uses only the selected conversation', () => {
  const state = ChatHistory.emptyState();
  ChatHistory.createConversation(state, { id: 'first' });
  ChatHistory.appendMessage(state, 'first', 'user', 'first-secret');
  ChatHistory.createConversation(state, { id: 'second' });
  ChatHistory.appendMessage(state, 'second', 'user', 'second-secret');

  const firstMemory = ChatHistory.buildMemoryWindow(
    ChatHistory.getConversation(state, 'first').messages,
  );
  const secondMemory = ChatHistory.buildMemoryWindow(
    ChatHistory.getConversation(state, 'second').messages,
  );

  assert.deepEqual(firstMemory, [{ role: 'user', content: 'first-secret' }]);
  assert.deepEqual(secondMemory, [{ role: 'user', content: 'second-secret' }]);
});
