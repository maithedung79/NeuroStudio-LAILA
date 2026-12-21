/** Jobs, runs, metrics and evaluation payloads mirrored from src/neurostudio/api.py. */
import type { DatasetDescriptor, DatasetProfile } from './dataset.js';
import type { ParamValue, Project } from './project.js';

export type JobState =
  | 'QUEUED'
  | 'PREPARING'
  | 'RUNNING'
  | 'EVALUATING'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED'
  | 'INTERRUPTED'
  | 'CANCEL_REQUESTED'
  | 'STOP_REQUESTED';

export interface RunSummary {
  id: string;
  kind: string;
  state: JobState;
  error?: string | null;
  created: number;
  updated?: number;
  project_id?: string | null;
  parent_id?: string | null;
  project_revision?: number;
  task?: string;
  backend?: string;
  dataset_id?: string | null;
  dataset_name?: string | null;
  model_type?: string | null;
  split_summary?: string;
  name?: string;
  compute_seconds?: number;
  compute_resource?: 'cpu'|'gpu';
  sha256?: string;
  bytes?: number;
  profile?: string;
  platform?: string;
  architecture?: string;
  method?: string;
  projection?: string;
  spec?: RunSpec;
}

export interface RunSpec {
  project?: Project;
  dataset?: DatasetDescriptor;
  project_revision?: number;
  target?: string;
  library?: boolean;
}

export interface RunManifest {
  run_id?: string;
  backend: string;
  task?: string;
  seed?: number;
  effective_device?: string;
  precision?: string;
  fallback_reason?: string | null;
  dataset_hash?: string;
  dataset_sha256?: string;
  split_hash?: string;
  project_revision?: number;
  completed?: boolean;
  labels?: string[];
  features?: string[];
  feature_dtypes?: Record<string, string>;
  input_mode?: string;
  input_shape?: Array<number | string>;
  parameters?: number;
}

export interface ClassificationPrediction {
  index: number;
  actual: string;
  predicted: string;
  correct: boolean;
  confidence: number;
}

export interface ClassificationCurve {
  label: string;
  fpr: number[];
  tpr: number[];
  auc: number;
  precision: number[];
  recall: number[];
}

export interface ClassificationReportRow {
  precision: number;
  recall: number;
  'f1-score': number;
  support: number;
}

export interface RegressionPrediction {
  index: number;
  actual: number;
  predicted: number;
  residual: number;
}

export interface EvaluationResult {
  task?: string;
  split: string;
  accuracy: number;
  macro_f1: number;
  mae?: number;
  rmse?: number;
  r2?: number;
  labels: string[];
  confusion_matrix: number[][];
  report: Record<string, ClassificationReportRow | number>;
  predictions: ClassificationPrediction[] | RegressionPrediction[];
  curves?: ClassificationCurve[];
}

export interface ExplorationPoint {
  x: number;
  y: number;
  cluster: number;
  [key: string]: unknown;
}

export interface ExplorationSupportsNewSamples {
  clustering?: boolean;
  projection?: boolean;
}

export interface ExplorationResult {
  points: ExplorationPoint[];
  cluster_counts?: Record<string, number>;
  metrics: Record<string, number | string>;
  note?: string;
  projection: string;
  supports_new_samples?: ExplorationSupportsNewSamples;
}

export interface TabularInferenceItem {
  label?: string;
  value?: number;
  scores?: number[];
  error?: string;
  column?: string;
}

export interface ProjectExperimentRun {
  state: JobState;
  metrics: string[];
  id: string;
  title: string;
  note: string;
  revision: number;
  model?: string;
  dataset?: string;
  dataset_id?: string;
  project_revision?: number;
  saving?: boolean;
  saveError?: string;
}

export interface ProjectExperimentsResponse {
  runs: ProjectExperimentRun[];
  chosen: string | null;
}

export interface StudyTrial {
  index: number;
  state?: string;
  error?: string;
  accuracy_mean?: number;
  macro_f1_mean?: number;
  r2_mean?: number;
  neg_rmse_mean?: number;
}

export interface StudyReport {
  metric?: string;
  estimator: string;
  trials: StudyTrial[];
  elapsed_seconds: number;
  budget_exhausted?: boolean;
  best?: { parameters: Record<string, ParamValue> };
}

export interface MetricPoint {
  epoch: number;
  train_loss?: number;
  train_accuracy?: number;
  train_r2?: number;
  val_loss?: number;
  val_accuracy?: number;
  val_r2?: number;
  val_rmse?: number;
  samples_per_second?: number;
  elapsed?: number;
  epoch_seconds?: number;
  ram_mb?: number | null;
  vram_mb?: number | null;
  validation?: Record<string, number>;
}

export interface RunEvent {
  seq: number;
  run_id?: string;
  type: string;
  time?: number;
  data: Record<string, unknown> & { state?: string };
}

export interface RunDetail extends RunSummary {
  spec: RunSpec;
  export_ready?: boolean;
  manifest: RunManifest | null;
  evaluation: EvaluationResult | null;
  test_evaluation: EvaluationResult | null;
  test_history: unknown[] | null;
  result: unknown;
  study: StudyReport | null;
  history: unknown[] | null;
  predictions: unknown;
}

export interface RunHistoryPage {
  items: RunSummary[];
  total: number;
  has_more: boolean;
  next_cursor: string | null;
}

export interface FeatureMapItem {
  channel: number;
  min: number;
  max: number;
  image: string;
}

export interface GradientNormItem {
  layer: string;
  gradient_l2: number;
  parameter_l2: number;
}

export interface FeatureMapsResult {
  layer: string;
  shape: number[];
  note: string;
  images: FeatureMapItem[];
  diagnostics?: {
    objective: string;
    elapsed_seconds: number;
    saliency_image: string;
    gradient_norms: GradientNormItem[];
  };
}

export interface ExplanationResult {
  note: string;
  activations: Array<Record<string, number>>;
  input: number[][];
  kernel: number[][];
  convolution: number[][];
  pool: number[][];
}

export type ImportResult = { dataset?: DatasetDescriptor; profile?: DatasetProfile };
