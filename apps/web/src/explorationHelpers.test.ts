import {
  BUILTIN_EXPLORATION_COLUMNS,
  coerceTabularOnlyProjection,
  extractDatasetColumnsFromRun,
  formatExplorationMetricValue,
  groupPointsByCluster,
  toggleFeatureSelection,
} from './explorationHelpers.js';

const loadTest: string = 'node:test';
const loadAssert: string = 'node:assert/strict';
const { test } = await import(loadTest);
const { default: assert } = await import(loadAssert);

test('extractDatasetColumnsFromRun handles both profile and import run payload shapes', () => {
  const fromProfile = extractDatasetColumnsFromRun(
    {
      spec: { dataset: { id: 'ds_1' } },
      result: { columns: [{ name: 'a' }, { name: 'b' }, { name: 'target' }] },
    },
    'ds_1',
  );
  assert.deepEqual(fromProfile, ['a', 'b', 'target']);

  const fromImport = extractDatasetColumnsFromRun(
    {
      result: {
        dataset: { id: 'ds_2' },
        profile: { columns: [{ name: 'x1' }, { name: 'x2' }] },
      },
    },
    'ds_2',
  );
  assert.deepEqual(fromImport, ['x1', 'x2']);

  assert.equal(
    extractDatasetColumnsFromRun(
      { result: { dataset: { id: 'other' }, columns: [{ name: 'x' }] } },
      'ds_2',
    ),
    null,
  );
  assert.equal(extractDatasetColumnsFromRun(null), null);
});

test('toggleFeatureSelection prevents emptying all features and collapses full selection to []', () => {
  const avail = BUILTIN_EXPLORATION_COLUMNS.iris;
  const oneRemoved = toggleFeatureSelection(avail[0], false, [], avail);
  assert.deepEqual(oneRemoved, avail.slice(1));

  // Re-adding the missing column restores "all selected" shorthand [].
  const allRestored = toggleFeatureSelection(avail[0], true, oneRemoved ?? [], avail);
  assert.deepEqual(allRestored, []);

  // Removing the last remaining column returns null (no-op).
  assert.equal(toggleFeatureSelection('a', false, ['a'], ['a', 'b']), null);
});

test('coerceTabularOnlyProjection downgrades umap to pca only in tabularOnly mode', () => {
  assert.equal(coerceTabularOnlyProjection('umap', true), 'pca');
  assert.equal(coerceTabularOnlyProjection('tsne', true), 'tsne');
  assert.equal(coerceTabularOnlyProjection('umap', false), 'umap');
});

test('groupPointsByCluster sorts noise (-1) first and preserves cluster groups', () => {
  const groups = groupPointsByCluster([
    { x: 2, y: 2, cluster: 1 },
    { x: 0, y: 0, cluster: -1 },
    { x: 1, y: 1, cluster: 0 },
    { x: 3, y: 3, cluster: 1 },
  ]);
  assert.deepEqual(
    groups.map((g) => ({ cluster: g.cluster, count: g.points.length })),
    [
      { cluster: -1, count: 1 },
      { cluster: 0, count: 1 },
      { cluster: 1, count: 2 },
    ],
  );
});

test('formatExplorationMetricValue rounds floats and keeps ints/strings exact', () => {
  assert.equal(formatExplorationMetricValue(150), '150');
  assert.equal(formatExplorationMetricValue(0.6812349), '0.6812');
  assert.equal(formatExplorationMetricValue('kmeans'), 'kmeans');
});
