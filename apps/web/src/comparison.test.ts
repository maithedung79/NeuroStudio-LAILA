import { epochRows, parameterDiff } from './comparison.js';
import type { RunDetail, RunEvent } from './types/run.js';

const loadTest = 'node:test' as string;
const loadAssert = 'node:assert/strict' as string;
const { test } = await import(loadTest);
const { default: assert } = await import(loadAssert);

function run(seed: number, c: number): RunDetail {
  return {spec: {project: {
    training: {seed, loss_code: 'hidden-' + seed},
    graphs: [{kind: 'model', nodes: [{type: 'LogisticRegression', params: {C: c}}]}],
  }}} as unknown as RunDetail;
}

test('align six series by recorded epoch without inventing scores or dropping zeros', () => {
  const samples = Array.from({length: 6}, (_, i) => ({
    run: run(i, 1),
    events: [
      {seq: 1, type:'status', data:{epoch:1, val_accuracy:1}},
      {seq: 2, type:'metric', data:{epoch:3, validation:{accuracy: i / 10}, train_loss:0}},
      {seq: 3, type:'metric', data:{epoch:2, val_accuracy:i ? undefined : 0}},
    ] as RunEvent[],
  }));
  const rows = epochRows(samples, 'accuracy');
  assert.deepEqual(rows[0], {epoch:2, series0:0});
  assert.equal(rows[1].series5, 0.5);
  assert.equal(epochRows(samples, 'train_loss')[0].series2, 0);
  assert.deepEqual(epochRows(samples, 'rmse'), []);
});

test('compare training and graph parameters while omitting custom code and constants', () => {
  const changes = parameterDiff([run(1, 1), run(2, 1), run(1, 0.5)]);
  assert.deepEqual(changes, [
    {key:'seed', cells:['1','2','1']},
    {key:'model[0].C', cells:['1','1','0.5']},
  ]);
});
