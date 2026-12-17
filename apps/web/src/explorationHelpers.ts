import type { ExplorationPoint } from './types/run.js';

export type ExplorationMethod = 'kmeans' | 'dbscan' | 'agglomerative';
export type ExplorationProjection = 'pca' | 'tsne' | 'umap';

export interface ExplorationConfig {
  dataset_id: string;
  target: string;
  features: string[];
  method: ExplorationMethod;
  projection: ExplorationProjection;
  clusters: number | '';
  eps: number | '';
  min_samples: number | '';
  neighbors: number | '';
  perplexity: number | '';
  sample_limit: number | '';
  seed: number | '';
}

export const BUILTIN_EXPLORATION_COLUMNS: Record<string, string[]> = {
  iris: ['sepal length (cm)', 'sepal width (cm)', 'petal length (cm)', 'petal width (cm)'],
  diabetes: ['age', 'sex', 'bmi', 'bp', 's1', 's2', 's3', 's4', 's5', 's6'],
};

interface ProfileColumnLike {
  name?: unknown;
}

interface ExplorationRunDetailLike {
  result?: {
    profile?: { columns?: ProfileColumnLike[] };
    columns?: ProfileColumnLike[];
    dataset?: { id?: unknown };
  };
  spec?: {
    dataset?: { id?: unknown };
  };
}

export function extractDatasetColumnsFromRun(detail: unknown, expectedDatasetId?: string): string[] | null {
  if (!detail || typeof detail !== 'object') return null;
  const parsed = detail as ExplorationRunDetailLike;
  const dsId = parsed.result?.dataset?.id ?? parsed.spec?.dataset?.id;
  if (expectedDatasetId && typeof dsId === 'string' && dsId !== expectedDatasetId) {
    return null;
  }
  const cols = parsed.result?.profile?.columns ?? parsed.result?.columns;
  if (!Array.isArray(cols)) return null;
  const names = cols
    .map((c) => (typeof c?.name === 'string' ? c.name : null))
    .filter((name): name is string => name !== null);
  return names.length > 0 ? names : [];
}

export function toggleFeatureSelection(
  col: string,
  checked: boolean,
  selectedFeatures: string[],
  availableFeatures: string[],
): string[] | null {
  const base = selectedFeatures.length ? selectedFeatures : availableFeatures;
  const next = checked ? [...new Set([...base, col])] : base.filter((c) => c !== col);
  if (next.length === 0) return null;
  return next.length === availableFeatures.length ? [] : next;
}

export function coerceTabularOnlyProjection(
  projection: ExplorationProjection,
  tabularOnly: boolean,
): ExplorationProjection {
  return tabularOnly && projection === 'umap' ? 'pca' : projection;
}

export function groupPointsByCluster(
  points: ExplorationPoint[],
): Array<{ cluster: number; points: ExplorationPoint[] }> {
  const buckets = new Map<number, ExplorationPoint[]>();
  for (const point of points) {
    const bucket = buckets.get(point.cluster);
    if (bucket) bucket.push(point);
    else buckets.set(point.cluster, [point]);
  }
  return Array.from(buckets.keys())
    .sort((a, b) => a - b)
    .map((cluster) => ({ cluster, points: buckets.get(cluster) ?? [] }));
}

export function formatExplorationMetricValue(value: number | string): string {
  if (typeof value !== 'number') return String(value);
  return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(4)));
}
