/** Project, graph and block contracts mirrored from src/neurostudio/core/{schema,registry,validation}.py. */

export type TaskKind = 'classification' | 'regression';
export type BackendKind = 'sklearn' | 'torch';
export type InputMode = 'image' | 'tabular' | 'sequence_cl' | 'sequence_lf';
export type GraphKind = 'data' | 'model' | 'experiment';

export type ParamValue = string | number | boolean | null | ParamValue[] | { [key: string]: ParamValue };

export interface NodePosition {
  x: number;
  y: number;
  group?: string;
}

export interface GraphNode {
  id: string;
  type: string;
  version: number;
  params: Record<string, ParamValue>;
  position: NodePosition;
}

export interface GraphEdge {
  source: string;
  target: string;
  source_port: string;
  target_port: string;
  order: number;
}

export interface Graph {
  kind: GraphKind;
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface DataConfig {
  dataset_id: string;
  target: string;
  features: string[];
  input_mode: 'auto' | InputMode;
  train: number;
  validation: number;
  test: number;
  stratify: boolean;
  image_size: number;
  augment_flip: boolean;
  augment_crop: boolean;
  normalize: boolean;
  sample_limit: number | null;
}

export interface TrainingConfig {
  epochs: number;
  batch_size: number;
  learning_rate: number;
  optimizer: 'SGD' | 'Adam' | 'AdamW' | 'RMSprop' | 'Adagrad';
  weight_decay: number;
  momentum: number;
  adam_beta1: number;
  adam_beta2: number;
  optimizer_eps: number;
  amsgrad: boolean;
  dampening: number;
  nesterov: boolean;
  rmsprop_alpha: number;
  centered: boolean;
  label_smoothing: number;
  min_lr: number;
  scheduler_patience: number;
  scheduler: 'none' | 'StepLR' | 'CosineAnnealingLR' | 'ExponentialLR' | 'ReduceLROnPlateau';
  step_size: number;
  gamma: number;
  patience: number;
  seed: number;
  device: string;
  gpu_memory_fraction: number;
  precision: 'fp32' | 'amp';
  deterministic: boolean;
  loader_workers: number;
  drop_last: boolean;
  cpu_threads: number;
  timeout_seconds: number;
  grad_clip: number;
  loss: string;
  metrics: string[];
  primary_metric: string | null;
  primary_mode: 'auto' | 'min' | 'max';
  metric_formulas: Record<string, string>;
  metric_code: string;
  loss_code: string;
  focal_gamma: number;
  segmentation_mode?: string;
}

export interface Project {
  schema_version: '1.0';
  name: string;
  description: string;
  task: TaskKind;
  backend: BackendKind;
  classes: number;
  data: DataConfig;
  training: TrainingConfig;
  graphs: Graph[];
}

/** A stored project revision as returned by /projects. */
export interface SavedProjectRecord {
  id: string;
  revision: number;
  project: Project;
  updated: number;
}

export interface ProjectVersion {
  name: string;
  revision: number;
  created: number;
}

export type TemplateMap = Record<string, Project>;

export interface BlockParamRule {
  default: ParamValue;
  minimum?: number | null;
  maximum?: number | null;
  description?: string;
  options?: ParamValue[] | null;
  type?: string;
  types?: string[];
  item_minimum?: number;
}

export interface BlockSpec {
  type: string;
  version: number;
  kind: GraphKind;
  description: string;
  params: Record<string, BlockParamRule>;
  inputs: number;
  implementation_id: string;
  backend: BackendKind | 'shared';
  task?: TaskKind;
  category?: string;
  documentation_url?: string;
}

export interface ValidationIssue {
  code: string;
  message: string;
  node_id?: string | null;
  graph?: string | null;
}

export interface InferredTensor {
  shape: Array<number | string>;
  dtype?: string;
}

export interface MemoryEstimate {
  weights_mb: number;
  layer_outputs_mb: number;
  batch_size: number;
  note: string;
}

export interface ValidationResult {
  ok: boolean;
  errors: ValidationIssue[];
  warnings?: ValidationIssue[];
  inferred?: Record<string, InferredTensor>;
  parameters?: number;
  parameter_counts?: Record<string, number>;
  orders?: Record<string, string[]>;
  memory_estimate?: MemoryEstimate;
}
