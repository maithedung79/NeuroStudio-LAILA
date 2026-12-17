import type { StudioApi } from './auth/bootstrap/session.js';
import { comparisonLoader, type ComparisonSlot } from './comparisonLoader.js';
const testModule = 'node:test' as string;
const assertModule = 'node:assert/strict' as string;
const { test } = await import(testModule);
const { default: assert } = await import(assertModule);
const flush = () => new Promise(resolve => setTimeout(resolve, 0));

test('keeps six positions with at most three requests and retries only the failed history', async () => {
  const waiting: Array<{path:string; resolve:(v:unknown)=>void; reject:()=>void}> = [];
  const calls: string[] = [];
  let active = 0, maximum = 0;
  const api: StudioApi = async <T>(path: string): Promise<T> => {
    calls.push(path); maximum = Math.max(maximum, ++active);
    try { return await new Promise<unknown>((resolve, reject) => waiting.push({path, resolve, reject: () => reject(Error('offline'))})) as T; }
    finally { active--; }
  };
  let slots: ComparisonSlot[] = [];
  const loader = comparisonLoader(api, 'p', ['a','b','c','d','e','f'], result => { slots = result; });
  assert.equal(waiting.length, 3);
  for (let i=0; i<6; i++) {
    const task = waiting.splice(waiting.findIndex(item => !item.path.endsWith('events')), 1)[0];
    task.resolve({id:task.path.split('/').at(-1), kind:'train', project_id:'p'});
    await flush();
  }
  assert.equal(slots.filter(slot => slot.run).length, 6);
  while (waiting.length) {
    const task = waiting.shift()!;
    if (task.path === '/runs/c/events') task.reject(); else task.resolve([]);
    await flush();
  }
  assert.equal(maximum, 3);
  assert.equal(slots[2].history, 'error');
  const before = calls.length;
  loader.retry('c','history'); loader.retry('c','history');
  assert.equal(calls.length, before + 1);
  waiting.shift()!.resolve([]); await flush();
  assert.deepEqual(slots.map(slot => slot.id), ['a','b','c','d','e','f']);
  assert.ok(slots.every(slot => slot.detail === 'ready' && slot.history === 'ready'));
  loader.cancel();
});

test('rejects wrong run identity and ignores pending responses after cancellation', async () => {
  const calls: string[] = [];
  const api: StudioApi = async <T>(path: string): Promise<T> => {
    calls.push(path);
    return {id:'other', project_id:'p', kind:'train'} as T;
  };
  let slots: ComparisonSlot[] = [];
  const loader = comparisonLoader(api, 'p', ['a','b'], value => { slots = value; });
  await flush();
  assert.ok(slots.every(slot => slot.detail === 'error'));
  assert.equal(calls.length, 2);
  loader.cancel(); loader.retry('a','detail'); assert.equal(calls.length,2);
});
