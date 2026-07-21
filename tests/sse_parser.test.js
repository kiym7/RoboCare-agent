const test = require('node:test');
const assert = require('node:assert/strict');

const { SseParser } = require('../static/sse_parser.js');


test('preserves an event split across network chunks', () => {
  const parser = new SseParser();

  assert.deepEqual(parser.push('data: {"content":"hel'), []);
  assert.deepEqual(parser.push('lo"}\n\n'), ['{"content":"hello"}']);
});


test('returns multiple complete events from one chunk', () => {
  const parser = new SseParser();

  assert.deepEqual(
    parser.push('data: one\n\ndata: two\n\n'),
    ['one', 'two'],
  );
});


test('supports CRLF frames and joins multiple data lines', () => {
  const parser = new SseParser();

  assert.deepEqual(
    parser.push('event: message\r\ndata: first\r\ndata: second\r\n\r\n'),
    ['first\nsecond'],
  );
});


test('surfaces the done sentinel as a complete event', () => {
  const parser = new SseParser();

  assert.deepEqual(parser.push('data: [DONE]\n\n'), ['[DONE]']);
});
