import { applyShapeFixes, computeShapeFixes } from './graphAutoFix.js';
import type { Project } from './types/project.js';

const loadTest: string = 'node:test';
const loadAssert: string = 'node:assert/strict';
const { test } = await import(loadTest);
const assert = (await import(loadAssert)).default;

function baseTorchProject(overrides: Partial<Project> = {}): Project {
  return {
    schema_version: '1.0',
    name: 'Test Torch',
    description: '',
    task: 'classification',
    backend: 'torch',
    classes: 3,
    data: {
      dataset_id: 'iris',
      target: 'target',
      features: [],
      input_mode: 'tabular',
      train: 0.7,
      validation: 0.15,
      test: 0.15,
      stratify: true,
      image_size: 32,
      augment_flip: true,
      augment_crop: false,
      normalize: true,
      sample_limit: null,
    },
    training: {
      epochs: 5,
      batch_size: 16,
      learning_rate: 0.01,
      optimizer: 'AdamW',
      weight_decay: 0.0001,
      momentum: 0.9,
      adam_beta1: 0.9,
      adam_beta2: 0.999,
      optimizer_eps: 1e-8,
      amsgrad: false,
      dampening: 0,
      nesterov: false,
      rmsprop_alpha: 0.99,
      centered: false,
      label_smoothing: 0,
      min_lr: 0,
      scheduler_patience: 3,
      scheduler: 'none',
      step_size: 5,
      gamma: 0.5,
      patience: 5,
      seed: 42,
      device: 'cpu',
      gpu_memory_fraction: 0.2,
      precision: 'fp32',
      deterministic: true,
      loader_workers: 0,
      drop_last: false,
      cpu_threads: 2,
      timeout_seconds: 300,
      grad_clip: 1,
      loss: 'auto',
      metrics: [],
      primary_metric: null,
      primary_mode: 'auto',
      metric_formulas: {},
      metric_code: '',
      loss_code: '',
      focal_gamma: 2,
    },
    graphs: [
      { kind: 'data', nodes: [], edges: [] },
      {
        kind: 'model',
        nodes: [
          { id: 'in0', type: 'Input', version: 1, params: { shape: ['B', 4] }, position: { x: 0, y: 0 } },
          { id: 'l1', type: 'Linear', version: 1, params: { in_features: 99, out_features: 16 }, position: { x: 100, y: 0 } },
          { id: 'r1', type: 'ReLU', version: 1, params: {}, position: { x: 200, y: 0 } },
          { id: 'head', type: 'Linear', version: 1, params: { in_features: 77, out_features: 10 }, position: { x: 300, y: 0 } },
          { id: 'out', type: 'Output', version: 1, params: {}, position: { x: 400, y: 0 } },
        ],
        edges: [
          { source: 'in0', target: 'l1', source_port: 'out', target_port: 'in', order: 0 },
          { source: 'l1', target: 'r1', source_port: 'out', target_port: 'in', order: 0 },
          { source: 'r1', target: 'head', source_port: 'out', target_port: 'in', order: 0 },
          { source: 'head', target: 'out', source_port: 'out', target_port: 'in', order: 0 },
        ],
      },
      { kind: 'experiment', nodes: [], edges: [] },
    ],
    ...overrides,
  };
}

test('computeShapeFixes repairs Linear input/output dimensions and regression Output [B, 1]', () => {
  const clsProj = baseTorchProject();
  const clsFixes = computeShapeFixes(clsProj, null);
  assert.deepEqual(
    clsFixes.map((f) => [f.nodeId, f.param, f.to]),
    [
      ['l1', 'in_features', 4],
      ['head', 'in_features', 16],
      ['head', 'out_features', 3],
    ],
  );
  applyShapeFixes(clsProj, clsFixes);
  assert.equal(computeShapeFixes(clsProj, null).length, 0);

  const regProj = baseTorchProject({ task: 'regression', classes: 2 });
  const regFixes = computeShapeFixes(regProj, null);
  assert.deepEqual(
    regFixes.map((f) => [f.nodeId, f.param, f.to]),
    [
      ['l1', 'in_features', 4],
      ['head', 'in_features', 16],
      ['head', 'out_features', 1],
    ],
  );
  applyShapeFixes(regProj, regFixes);
  assert.equal(computeShapeFixes(regProj, null).length, 0);
});

test('computeShapeFixes handles Concatenate skip branches and image Input mismatch', () => {
  const concatProj = baseTorchProject({
    graphs: [
      { kind: 'data', nodes: [], edges: [] },
      {
        kind: 'model',
        nodes: [
          { id: 'in0', type: 'Input', version: 1, params: { shape: ['B', 4] }, position: { x: 0, y: 0 } },
          { id: 'b1', type: 'Linear', version: 1, params: { in_features: 4, out_features: 8 }, position: { x: 100, y: 0 } },
          { id: 'b2', type: 'Linear', version: 1, params: { in_features: 4, out_features: 8 }, position: { x: 100, y: 100 } },
          { id: 'cat', type: 'Concatenate', version: 1, params: { dim: 1 }, position: { x: 200, y: 50 } },
          { id: 'head', type: 'Linear', version: 1, params: { in_features: 8, out_features: 3 }, position: { x: 300, y: 50 } },
          { id: 'out', type: 'Output', version: 1, params: {}, position: { x: 400, y: 50 } },
        ],
        edges: [
          { source: 'in0', target: 'b1', source_port: 'out', target_port: 'in', order: 0 },
          { source: 'in0', target: 'b2', source_port: 'out', target_port: 'in', order: 0 },
          { source: 'b1', target: 'cat', source_port: 'out', target_port: 'in', order: 0 },
          { source: 'b2', target: 'cat', source_port: 'out', target_port: 'in', order: 1 },
          { source: 'cat', target: 'head', source_port: 'out', target_port: 'in', order: 0 },
          { source: 'head', target: 'out', source_port: 'out', target_port: 'in', order: 0 },
        ],
      },
      { kind: 'experiment', nodes: [], edges: [] },
    ],
  });

  const fixes = computeShapeFixes(concatProj, null);
  assert.deepEqual(fixes.map((f) => [f.nodeId, f.param, f.to]), [['head', 'in_features', 16]]);

  const imgProj = baseTorchProject({
    data: {
      dataset_id: 'cifar10',
      target: 'target',
      features: [],
      input_mode: 'image',
      train: 0.7,
      validation: 0.15,
      test: 0.15,
      stratify: true,
      image_size: 48,
      augment_flip: true,
      augment_crop: false,
      normalize: true,
      sample_limit: null,
    },
    graphs: [
      { kind: 'data', nodes: [], edges: [] },
      {
        kind: 'model',
        nodes: [
          { id: 'in0', type: 'Input', version: 1, params: { shape: ['B', 3, 32, 32] }, position: { x: 0, y: 0 } },
          { id: 'c1', type: 'Conv2D', version: 1, params: { in_channels: 1, out_channels: 16 }, position: { x: 100, y: 0 } },
          { id: 'out', type: 'Output', version: 1, params: {}, position: { x: 200, y: 0 } },
        ],
        edges: [
          { source: 'in0', target: 'c1', source_port: 'out', target_port: 'in', order: 0 },
          { source: 'c1', target: 'out', source_port: 'out', target_port: 'in', order: 0 },
        ],
      },
      { kind: 'experiment', nodes: [], edges: [] },
    ],
  });

  const imgFixes = computeShapeFixes(imgProj, null);
  assert.deepEqual(
    imgFixes.map((f) => [f.nodeId, f.param, f.to]),
    [
      ['in0', 'shape', ['B', 3, 48, 48]],
      ['c1', 'in_channels', 3],
    ],
  );
});
