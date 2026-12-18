const testModule = 'node:test' as string;
const assertModule = 'node:assert/strict' as string;
const { test } = await import(testModule);
const { default: assert } = await import(assertModule);
import { pollScheduler } from './pollScheduler.js';

test('coalesces refreshes, backs off errors and cancels future work', async () => {
  let next: (() => void) | undefined;
  let ms = 0;
  let release: (() => void) | undefined;
  let calls = 0;
  const poll = pollScheduler(async () => { calls++; await new Promise<void>(r => { release = r; }); if (calls === 1) throw Error('offline'); }, () => 10000, {
    set: (cb, wait) => { next = cb; ms = wait; return cb; }, clear: () => { next = undefined; },
  });
  assert.equal(ms, 10000);
  next?.(); poll.refresh(); poll.refresh();
  assert.equal(calls, 1);
  release?.(); await new Promise(r => setTimeout(r, 0));
  assert.equal(ms, 0);
  next?.(); release?.(); await new Promise(r => setTimeout(r, 0));
  assert.equal(calls, 2); assert.equal(ms, 10000);
  poll.refresh(); release?.(); await new Promise(r => setTimeout(r, 0));
  poll.stop(); assert.equal(next, undefined); poll.refresh(); assert.equal(calls, 3);
});

test('caps failure delay and resets it after success', async () => {
  let next: (() => void) | undefined; let ms = 0; let broken = true;
  const poll = pollScheduler(async () => { if (broken) throw Error(); }, () => 10000, {set: (cb, wait) => { next = cb; ms = wait; }, clear: () => {}});
  next?.(); await new Promise(r => setTimeout(r, 0)); assert.equal(ms, 20000);
  next?.(); await new Promise(r => setTimeout(r, 0)); assert.equal(ms, 30000);
  broken = false; next?.(); await new Promise(r => setTimeout(r, 0)); assert.equal(ms, 10000); poll.stop();
});
