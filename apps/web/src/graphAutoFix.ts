/** Pure ModelGraph shape propagation and one-click parameter auto-fix helpers (#112). */

import type { ParamValue, Project, ValidationResult } from './types/project.js';

export type ShapeTensor = Array<number | string>;

export interface ShapeFix {
  nodeId: string;
  nodeType: string;
  param: string;
  from: ParamValue | undefined;
  to: ParamValue;
}

const CHANNEL_LAYERS = new Set([
  'Conv1D',
  'Conv2D',
  'Conv3D',
  'ConvTranspose1D',
  'ConvTranspose2D',
  'ConvTranspose3D',
]);

const NORM_NUM_FEATURES = new Set([
  'BatchNorm1D',
  'BatchNorm2D',
  'BatchNorm3D',
  'InstanceNorm1D',
  'InstanceNorm2D',
  'InstanceNorm3D',
]);

const RECURRENT_LAYERS = new Set(['RNN', 'GRU', 'LSTM']);

const SHAPE_PRESERVING_LAYERS = new Set([
  'ReLU',
  'ReLU6',
  'LeakyReLU',
  'PReLU',
  'RReLU',
  'ELU',
  'CELU',
  'SELU',
  'GELU',
  'SiLU',
  'Mish',
  'Hardswish',
  'Hardsigmoid',
  'Hardtanh',
  'Softplus',
  'Softshrink',
  'Hardshrink',
  'Threshold',
  'Sigmoid',
  'Tanh',
  'Softsign',
  'LogSigmoid',
  'Tanhshrink',
  'Identity',
  'Dropout',
  'Dropout1D',
  'Dropout2D',
  'Dropout3D',
  'AlphaDropout',
  'FeatureAlphaDropout',
  'BatchNorm1D',
  'BatchNorm2D',
  'BatchNorm3D',
  'InstanceNorm1D',
  'InstanceNorm2D',
  'InstanceNorm3D',
  'GroupNorm',
  'LayerNorm',
  'RMSNorm',
  'LocalResponseNorm',
  'SelfAttention',
  'TransformerEncoderLayer',
]);

function effectiveInputMode(project: Project): 'image' | 'tabular' | 'sequence_cl' | 'sequence_lf' {
  if (project.backend === 'sklearn') return 'tabular';
  const mode = project.data.input_mode;
  return mode === 'tabular' || mode === 'sequence_cl' || mode === 'sequence_lf' || mode === 'image'
    ? mode
    : 'image';
}

function asPositiveIntDims(shape: unknown): number[] | null {
  if (!Array.isArray(shape) || shape.length < 2 || shape[0] !== 'B') return null;
  const nums: number[] = [];
  for (let i = 1; i < shape.length; i++) {
    const val = shape[i];
    if (typeof val !== 'number' || !Number.isInteger(val) || val < 1) return null;
    nums.push(val);
  }
  return nums;
}

function chooseHeads(dim: number, current: unknown): number {
  if (typeof current === 'number' && Number.isInteger(current) && current >= 1 && dim % current === 0) {
    return current;
  }
  return [4, 2, 1].find((h) => dim % h === 0) ?? 1;
}

function predictDownstreamShape(
  nodeType: string,
  params: Record<string, ParamValue>,
  inShapes: readonly (ShapeTensor | undefined)[],
): ShapeTensor | undefined {
  const first = inShapes[0];
  if (!first) return undefined;
  const dims = asPositiveIntDims(first);
  if (!dims) return undefined;

  if (SHAPE_PRESERVING_LAYERS.has(nodeType)) {
    return [...first];
  }
  if (nodeType === 'Linear') {
    const outFeatures = params.out_features;
    if (typeof outFeatures === 'number' && Number.isInteger(outFeatures) && outFeatures >= 1) {
      return [...first.slice(0, -1), outFeatures];
    }
    return undefined;
  }
  if (nodeType === 'Flatten') {
    const start = typeof params.start_dim === 'number' ? params.start_dim : 1;
    if (start === 1 && (params.end_dim === undefined || params.end_dim === -1)) {
      const flat = dims.reduce((acc, v) => acc * v, 1);
      return ['B', flat];
    }
    return undefined;
  }
  if (RECURRENT_LAYERS.has(nodeType)) {
    const hidden = typeof params.hidden_size === 'number' ? params.hidden_size : 32;
    const dirs = params.bidirectional === true ? 2 : 1;
    const outFeat = hidden * dirs;
    if (first.length === 3 && typeof first[1] === 'number') {
      return params.output_mode === 'last' ? ['B', outFeat] : ['B', first[1], outFeat];
    }
    return undefined;
  }
  if (nodeType === 'Add' || nodeType === 'Multiply') {
    const second = inShapes[1];
    if (second && JSON.stringify(first) === JSON.stringify(second)) return [...first];
    return undefined;
  }
  if (nodeType === 'Concatenate') {
    const rawDim = typeof params.dim === 'number' ? params.dim : 1;
    const dim = rawDim < 0 ? first.length + rawDim : rawDim;
    const second = inShapes[1];
    if (!second || second.length !== first.length || dim < 1 || dim >= first.length) return undefined;
    const a = first[dim];
    const b = second[dim];
    if (typeof a !== 'number' || typeof b !== 'number') return undefined;
    const next = [...first];
    next[dim] = a + b;
    return next;
  }
  return undefined;
}

export function computeShapeFixes(
  project: Project | null | undefined,
  validation?: ValidationResult | null,
): ShapeFix[] {
  if (!project || project.backend !== 'torch') return [];
  const model = project.graphs.find((g) => g.kind === 'model');
  if (!model) return [];

  const nodes = new Map(model.nodes.map((n) => [n.id, n]));
  const incoming = new Map<string, typeof model.edges>();
  const outgoing = new Map<string, string[]>();
  const inDegree = new Map<string, number>();

  for (const n of model.nodes) {
    incoming.set(n.id, []);
    outgoing.set(n.id, []);
    inDegree.set(n.id, 0);
  }
  for (const edge of model.edges) {
    if (!nodes.has(edge.source) || !nodes.has(edge.target)) continue;
    incoming.get(edge.target)!.push(edge);
    outgoing.get(edge.source)!.push(edge.target);
    inDegree.set(edge.target, (inDegree.get(edge.target) ?? 0) + 1);
  }

  const queue: string[] = [];
  for (const [id, deg] of inDegree.entries()) {
    if (deg === 0) queue.push(id);
  }
  const order: string[] = [];
  while (queue.length > 0) {
    const cur = queue.shift()!;
    order.push(cur);
    for (const nextId of outgoing.get(cur) ?? []) {
      const rem = (inDegree.get(nextId) ?? 0) - 1;
      inDegree.set(nextId, rem);
      if (rem === 0) queue.push(nextId);
    }
  }
  if (order.length !== model.nodes.length) return [];

  const shapes = new Map<string, ShapeTensor>();
  const fixes: ShapeFix[] = [];
  const mode = effectiveInputMode(project);
  const expectedOutDim = project.task === 'regression' ? 1 : project.classes;

  for (const id of order) {
    const node = nodes.get(id)!;
    const params: Record<string, ParamValue> = { ...node.params };

    if (node.type === 'Input') {
      let curShape: ParamValue = params.shape;
      if (mode === 'image') {
        const expected: ShapeTensor = ['B', 3, project.data.image_size, project.data.image_size];
        if (JSON.stringify(curShape) !== JSON.stringify(expected)) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'shape',
            from: curShape,
            to: expected,
          });
          curShape = expected;
        }
      }
      if (Array.isArray(curShape)) {
        shapes.set(id, curShape as ShapeTensor);
      }
      continue;
    }

    const sources = [...(incoming.get(id) ?? [])].sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
    const parentShapes = sources.map((e) => shapes.get(e.source) ?? validation?.inferred?.[e.source]?.shape);
    const firstIn = parentShapes[0];
    const dims = asPositiveIntDims(firstIn);

    if (dims && firstIn) {
      if (node.type === 'Linear') {
        const expectedIn = dims[dims.length - 1];
        if (params.in_features !== expectedIn) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'in_features',
            from: params.in_features,
            to: expectedIn,
          });
          params.in_features = expectedIn;
        }
        const targets = outgoing.get(id) ?? [];
        const feedsOutput = targets.some((tid) => nodes.get(tid)?.type === 'Output');
        if (feedsOutput && params.out_features !== expectedOutDim) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'out_features',
            from: params.out_features,
            to: expectedOutDim,
          });
          params.out_features = expectedOutDim;
        }
      } else if (CHANNEL_LAYERS.has(node.type)) {
        const ch = dims[0];
        if (params.in_channels !== ch) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'in_channels',
            from: params.in_channels,
            to: ch,
          });
          params.in_channels = ch;
        }
      } else if (NORM_NUM_FEATURES.has(node.type)) {
        const ch = dims[0];
        if (params.num_features !== ch) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'num_features',
            from: params.num_features,
            to: ch,
          });
          params.num_features = ch;
        }
      } else if (node.type === 'GroupNorm') {
        const ch = dims[0];
        if (params.num_channels !== ch) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'num_channels',
            from: params.num_channels,
            to: ch,
          });
          params.num_channels = ch;
        }
      } else if (RECURRENT_LAYERS.has(node.type)) {
        const feat = dims[dims.length - 1];
        if (params.input_size !== feat) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'input_size',
            from: params.input_size,
            to: feat,
          });
          params.input_size = feat;
        }
      } else if (node.type === 'SelfAttention') {
        const feat = dims[dims.length - 1];
        if (params.embed_dim !== feat) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'embed_dim',
            from: params.embed_dim,
            to: feat,
          });
          params.embed_dim = feat;
        }
        const heads = chooseHeads(feat, params.num_heads);
        if (params.num_heads !== heads) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'num_heads',
            from: params.num_heads,
            to: heads,
          });
          params.num_heads = heads;
        }
      } else if (node.type === 'TransformerEncoderLayer') {
        const feat = dims[dims.length - 1];
        if (params.d_model !== feat) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'd_model',
            from: params.d_model,
            to: feat,
          });
          params.d_model = feat;
        }
        const nhead = chooseHeads(feat, params.nhead);
        if (params.nhead !== nhead) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'nhead',
            from: params.nhead,
            to: nhead,
          });
          params.nhead = nhead;
        }
      } else if (node.type === 'LayerNorm' || node.type === 'RMSNorm') {
        const feat = dims[dims.length - 1];
        const expectedNorm = [feat];
        if (JSON.stringify(params.normalized_shape) !== JSON.stringify(expectedNorm)) {
          fixes.push({
            nodeId: id,
            nodeType: node.type,
            param: 'normalized_shape',
            from: params.normalized_shape,
            to: expectedNorm,
          });
          params.normalized_shape = expectedNorm;
        }
      }
    }

    const simulated = predictDownstreamShape(node.type, params, parentShapes) ?? validation?.inferred?.[id]?.shape;
    if (simulated) {
      shapes.set(id, simulated);
    }
  }

  return fixes;
}

export function applyShapeFixes(project: Project, fixes: readonly ShapeFix[]): void {
  const model = project.graphs.find((g) => g.kind === 'model');
  if (!model || !fixes.length) return;
  const byId = new Map(model.nodes.map((n) => [n.id, n]));
  for (const fix of fixes) {
    const target = byId.get(fix.nodeId);
    if (target) {
      target.params[fix.param] = structuredClone(fix.to);
    }
  }
}
