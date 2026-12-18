/** Dataset descriptors and profiles mirrored from src/neurostudio/engine/data.py. */
import type { TaskKind } from './project.js';

export type DatasetKind = 'iris' | 'diabetes' | 'csv' | 'images' | 'cifar10' | 'task_bundle';

export interface DatasetDescriptor {
  id: string;
  kind: DatasetKind;
  name: string;
  hash?: string;
  path?: string;
  task?: TaskKind;
  rows?: number;
  target?: string;
  split_counts?: Record<string, number>;
  splits?: Record<string, number[]>;
  counts?: Record<string, number>;
  labels?: string[];
}

export interface DatasetColumnStat {
  name: string;
  dtype: string;
  missing: number;
  nonfinite?: number;
}

export interface DatasetHistogram {
  bins: number[];
  counts: number[];
}

export type DatasetPreviewRow = Record<string, string | number | boolean | null>;

export interface DatasetProfile {
  kind: 'tabular' | 'image';
  rows: number;
  classes?: number;
  columns?: DatasetColumnStat[];
  class_counts?: Record<string, number>;
  summary?: Record<string, unknown>;
  histograms?: Record<string, DatasetHistogram>;
  correlation?: Record<string, Record<string, number | null>>;
  correlation_policy?: string;
  preview?: DatasetPreviewRow[] | string[];
  duplicates?: number;
  feature_duplicates?: number;
  warnings?: string[];
  target_missing?: number;
  resolutions?: Record<string, number>;
}

export interface TransformPreview {
  kind: 'tabular' | 'image';
  before: DatasetPreviewRow[] | string;
  after: number[][] | string;
  features?: string[];
}

export type PendingImport =
  | { mode: 'create'; image: boolean; task: TaskKind; target?: string; activeProjectIdAtStart: string | null }
  | { mode: 'attach'; projectId: string; image: boolean }
  | { mode: 'reconnect_preview'; projectId: string; image: false };
