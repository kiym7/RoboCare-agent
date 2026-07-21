const test = require('node:test');
const assert = require('node:assert/strict');

const {
  FrameTextBuffer,
  TraceViewState,
} = require('../static/stream_observer.js');


test('coalesces multiple chunks into one animation-frame render', () => {
  const callbacks = [];
  const renders = [];
  const buffer = new FrameTextBuffer(
    text => renders.push(text),
    callback => callbacks.push(callback),
  );

  buffer.append('你');
  buffer.append('好');
  buffer.append('。');

  assert.equal(callbacks.length, 1);
  assert.deepEqual(renders, []);
  callbacks[0]();
  assert.deepEqual(renders, ['你好。']);
});


test('finish flushes pending text synchronously', () => {
  const callbacks = [];
  const renders = [];
  const buffer = new FrameTextBuffer(
    text => renders.push(text),
    callback => callbacks.push(callback),
  );

  buffer.append('完整回答');

  assert.equal(buffer.finish(), '完整回答');
  assert.deepEqual(renders, ['完整回答']);
  callbacks[0]();
  assert.deepEqual(renders, ['完整回答']);
});


test('merges backend trace steps and summary', () => {
  const state = new TraceViewState();

  state.apply({
    type: 'trace', phase: 'start', step_id: 1,
    kind: 'llm', name: 'qwen3-max', status: 'running',
  });
  state.apply({
    type: 'trace', phase: 'end', step_id: 1,
    kind: 'llm', name: 'qwen3-max', status: 'success',
    duration_ms: 1364, tokens: 2151,
  });
  state.apply({
    type: 'trace', phase: 'summary', status: 'success',
    duration_ms: 1364, tokens: 2151, steps: 1,
  });

  assert.deepEqual(state.orderedSteps(), [{
    type: 'trace', phase: 'end', step_id: 1,
    kind: 'llm', name: 'qwen3-max', status: 'success',
    duration_ms: 1364, tokens: 2151,
  }]);
  assert.equal(state.summary.duration_ms, 1364);
  assert.equal(state.summary.tokens, 2151);
  assert.equal(state.summary.steps, 1);
});


test('cancel keeps completed backend values and marks running steps only', () => {
  const state = new TraceViewState();
  state.apply({
    type: 'trace', phase: 'end', step_id: 1,
    kind: 'tool', name: 'rag_summarize', status: 'success',
    duration_ms: 320, tokens: null,
  });
  state.apply({
    type: 'trace', phase: 'start', step_id: 2,
    kind: 'llm', name: 'qwen3-max', status: 'running',
  });

  state.cancel();

  assert.equal(state.orderedSteps()[0].status, 'success');
  assert.equal(state.orderedSteps()[1].status, 'cancelled');
  assert.equal(state.summary.duration_ms, null);
  assert.equal(state.summary.steps, 1);
});


test('preserves the backend retry count in the summary', () => {
  const state = new TraceViewState();

  state.apply({
    type: 'trace', phase: 'summary', status: 'success',
    duration_ms: 640, tokens: 80, steps: 1, retries: 1,
  });

  assert.equal(state.summary.retries, 1);
});
