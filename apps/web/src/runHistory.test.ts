import {
  buildRunHistoryPath,
  filterLiveJobsForHistory,
  mergeHistoryItems,
} from './runHistory.js';

const loadTest: string = 'node:test';
const loadAssert: string = 'node:assert/strict';
const { test } = await import(loadTest);
const { default: assert } = await import(loadAssert);

test('buildRunHistoryPath serializes kinds, project, state, limit, and cursor cleanly', () => {
  assert.equal(buildRunHistoryPath({}), '/runs/history');
  assert.equal(
    buildRunHistoryPath({
      kinds: ['task_train', 'task_study'],
      projectId: 'proj_123',
      state: 'FAILED',
      limit: 50,
      cursor: 'abc123',
    }),
    '/runs/history?kind=task_train%2Ctask_study&project_id=proj_123&state=FAILED&limit=50&cursor=abc123',
  );
});

test('mergeHistoryItems deduplicates, preserves newest-first order, and breaks equal-timestamp ties by id DESC', () => {
  const page1 = [
    { id: 'c', created: 100, state: 'RUNNING' },
    { id: 'b', created: 100, state: 'COMPLETED' },
  ];
  const page2 = [
    { id: 'a', created: 100, state: 'COMPLETED' },
    { id: 'z', created: 99, state: 'COMPLETED' },
  ];
  const liveUpdate = [
    { id: 'd', created: 101, state: 'QUEUED' },
    { id: 'c', created: 100, state: 'COMPLETED' },
  ];

  const merged = mergeHistoryItems(mergeHistoryItems(page1, page2), liveUpdate);
  assert.deepEqual(
    merged.map((x) => [x.id, x.state]),
    [
      ['d', 'QUEUED'],
      ['c', 'COMPLETED'],
      ['b', 'COMPLETED'],
      ['a', 'COMPLETED'],
      ['z', 'COMPLETED'],
    ],
  );
});

test('filterLiveJobsForHistory respects kind, project_id, and active/exact state filters', () => {
  const jobs = [
    { id: '1', kind: 'exploration', state: 'COMPLETED', project_id: null },
    { id: '2', kind: 'train', state: 'RUNNING', project_id: 'p1' },
    { id: '3', kind: 'train', state: 'FAILED', project_id: 'p1' },
    { id: '4', kind: 'train', state: 'COMPLETED', project_id: 'p2' },
  ];

  assert.deepEqual(
    filterLiveJobsForHistory(jobs, { kinds: ['exploration'] }).map((j) => j.id),
    ['1'],
  );
  assert.deepEqual(
    filterLiveJobsForHistory(jobs, { kinds: ['train'], projectId: 'p1' }).map((j) => j.id),
    ['2', '3'],
  );
  assert.deepEqual(
    filterLiveJobsForHistory(jobs, { state: 'active' }).map((j) => j.id),
    ['2'],
  );
  assert.deepEqual(
    filterLiveJobsForHistory(jobs, { state: 'FAILED' }).map((j) => j.id),
    ['3'],
  );
});
