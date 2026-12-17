/** TypeScript contracts for Task Studio (8 supervised tasks), mirrored from src/neurostudio/advanced_schema.py and src/neurostudio/api.py. */

export type AdvancedTaskId =
  | 'image_classification'
  | 'segmentation'
  | 'detection'
  | 'image_reconstruction'
  | 'text_classification'
  | 'text_generation'
  | 'audio_classification'
  | 'time_series';

export type TaskJobState =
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

export interface TaskCapabilities {
  engine_torch: boolean;
  engine_nlp: boolean;
  engine_peft: boolean;
}

export interface TaskDatasetCounts {
  train?: number;
  validation?: number;
  test?: number;
}

export interface TaskDatasetSource {
  window?: number;
  horizon?: number;
  sha256?: string;
  [key: string]: unknown;
}

export interface TaskDatasetEntry {
  id: string;
  kind?: string;
  name: string;
  task: AdvancedTaskId;
  path?: string;
  hash?: string;
  counts?: TaskDatasetCounts;
  labels: string[];
  source?: TaskDatasetSource | null;
}

export interface TaskImageSource {
  id: string;
  name: string;
  kind?: string;
  path?: string;
  hash?: string;
}

export interface TaskBenchmarkInfo {
  id: string;
  name: string;
  size_mb: number;
  tasks: AdvancedTaskId[];
  terms: string;
}

export interface TaskCatalog {
  models: Partial<Record<AdvancedTaskId, string[]>>;
  datasets: TaskDatasetEntry[];
  images?: TaskImageSource[];
  benchmark_directory?: string | null;
  capabilities?: TaskCapabilities;
  benchmarks?: TaskBenchmarkInfo[];
}

export type TaskOptimizer = 'AdamW' | 'Adam' | 'SGD';
export type SegmentationMode = 'binary' | 'multiclass';
export type SegmentationLoss = 'bce' | 'bce_dice';
export type TaskPrimaryMode = 'auto' | 'max' | 'min';

export type EditableNumber = number | '';

export interface TaskTrainingConfig {
  name: string;
  task: AdvancedTaskId;
  model: string;
  dataset_id: string;
  epochs: number;
  batch_size: number;
  learning_rate: number;
  weight_decay: number;
  optimizer: TaskOptimizer;
  momentum: number;
  device: string;
  memory_fraction: number;
  image_size: number;
  max_length: number;
  max_vocab: number;
  hidden_size: number;
  latent_size: number;
  kl_weight: number;
  lora_rank: number;
  segmentation_mode: SegmentationMode;
  segmentation_loss: SegmentationLoss;
  dice_weight: number;
  freeze_backbone: boolean;
  pretrained: boolean;
  pretrained_path: string;
  hf_model: string;
  hf_revision: string;
  seed: number;
  patience: number;
  grad_clip: number;
  timeout_seconds: number;
  train_limit: number | null;
  validation_limit: number | null;
  loss: string;
  loss_code: string;
  focal_gamma?: number;
  metrics: string[];
  primary_metric: string | null;
  primary_mode: TaskPrimaryMode;
  metric_formulas: Record<string, string>;
  metric_code: string;
}

export type TaskNumericField =
  | 'epochs'
  | 'batch_size'
  | 'learning_rate'
  | 'weight_decay'
  | 'momentum'
  | 'memory_fraction'
  | 'image_size'
  | 'max_length'
  | 'max_vocab'
  | 'hidden_size'
  | 'latent_size'
  | 'kl_weight'
  | 'lora_rank'
  | 'dice_weight'
  | 'seed'
  | 'patience'
  | 'grad_clip'
  | 'timeout_seconds';

export type TaskNullableNumericField = 'train_limit' | 'validation_limit';

/** Form state allows numeric inputs to be cleared transiently while the user is typing. */
export type TaskTrainingDraft = Omit<
  TaskTrainingConfig,
  TaskNumericField | TaskNullableNumericField
> & {
  [K in TaskNumericField]: EditableNumber;
} & {
  [K in TaskNullableNumericField]: EditableNumber | null;
};

export interface TaskAudioAudit {
  sample_rates_hz: number[];
  channels: number[];
  min_duration_seconds?: number;
  max_duration_seconds?: number;
  used_seconds: number;
  resampled_hz: number;
  mono_policy?: string;
}

export interface TaskRunManifest {
  series_input?: { window: number; horizon: number };
  effective_device?: string;
  fallback_reason?: string | null;
  subset?: boolean;
  trainable_parameters?: number;
  peak_vram_mb?: number;
  epochs_completed?: number;
  labels?: string[];
  audio_audit?: TaskAudioAudit;
}

export interface TaskHistoryPoint {
  epoch: number;
  train_loss: number;
  validation?: Record<string, number>;
}

export type TaskEvaluationMetrics = Record<string, unknown>;

export interface TimeSeriesPreviewRow {
  truth: number;
  predicted: number;
}

export interface ImageReconstructionPreviewRow {
  image: string;
  reconstruction: string;
}

export interface SegmentationPreviewRow {
  image: string;
  truth: number[][];
  mask: number[][];
}

export interface DetectionBoxAnnotation {
  boxes: number[][];
  labels?: number[];
}

export interface DetectionBoxPrediction extends DetectionBoxAnnotation {
  scores: number[];
}

export interface DetectionPreviewRow {
  image: string;
  truth: DetectionBoxAnnotation;
  prediction: DetectionBoxPrediction;
}

export interface ClassificationPreviewRow {
  truth: number;
  predicted: number;
  scores: number[];
}

export type TaskValidationPreviewRow =
  | TimeSeriesPreviewRow
  | ImageReconstructionPreviewRow
  | SegmentationPreviewRow
  | DetectionPreviewRow
  | ClassificationPreviewRow;

export interface TaskPredictionAudioMeta {
  sample_rate_hz: number;
  channels: number;
  used_seconds: number;
  resampled_hz: number;
}

export interface TaskPredictionResult {
  forecast?: number[];
  prediction?: number | number[] | string;
  window?: number;
  horizon?: number;
  prompt?: string;
  text?: string;
  reconstruction?: string;
  mse?: number;
  mae?: number;
  psnr?: number;
  output_shape?: number[];
  label?: string;
  scores?: number[];
  labels?: string[];
  mask?: number[][];
  boxes?: number[][];
  original_size?: number[];
  original_boxes?: number[][];
  label_names?: string[];
  audio?: TaskPredictionAudioMeta;
}

export interface TaskStudyTrial {
  trial: number;
  config: TaskTrainingConfig;
  validation: TaskEvaluationMetrics;
  objective: string;
  score: number;
  maximize: boolean;
  epochs_completed?: number;
}

export interface TaskStudyResult {
  completed: boolean;
  trials: TaskStudyTrial[];
  best_config: TaskTrainingConfig;
  best_trial: number;
  test_used: boolean;
  selection_split: string;
  note?: string;
}

export interface TaskRunSpec {
  config?: TaskTrainingConfig & {
    series_scaler?: { window: number; horizon?: number };
  };
  dataset?: TaskDatasetEntry;
  timeout_seconds?: number;
}

export interface TaskRunSummaryBase {
  id: string;
  kind: string;
  state: TaskJobState | string;
  error?: string | null;
  created: number;
  parent_id?: string | null;
  name?: string;
}

export interface TaskRunDetail extends TaskRunSummaryBase {
  spec?: TaskRunSpec;
  export_ready?: boolean;
  manifest?: TaskRunManifest | null;
  history?: TaskHistoryPoint[] | null;
  evaluation?: TaskEvaluationMetrics | null;
  test_evaluation?: TaskEvaluationMetrics | null;
  predictions?: TaskValidationPreviewRow[] | null;
  result?: unknown;
}

export interface TaskStudyRunDetail extends TaskRunSummaryBase {
  result?: TaskStudyResult | null;
}

export interface TaskChildRunDetail extends TaskRunSummaryBase {
  result?: TaskPredictionResult | TaskEvaluationMetrics | null;
}
