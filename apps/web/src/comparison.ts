import type { RunDetail, RunEvent } from './types/run.js';

export type Snapshot = { run: RunDetail; events: RunEvent[] };
export type ChartRow = { epoch: number; [series: string]: number };

export function epochRows(snapshots: Snapshot[], metric: string): ChartRow[] {
  const rows = new Map<number, ChartRow>();
  snapshots.forEach(({ events }, index) => {
    for (const { type, data } of events) {
      if (type !== 'metric' || typeof data.epoch !== 'number') continue;
      const validation = data.validation as Record<string, unknown> | undefined;
      const value = metric === 'train_loss' ? data.train_loss : validation?.[metric] ?? data['val_' + metric];
      if (typeof value !== 'number' || !Number.isFinite(value)) continue;
      const row = rows.get(data.epoch) ?? { epoch: data.epoch };
      row['series' + index] = value;
      rows.set(data.epoch, row);
    }
  });
  return [...rows.values()].sort((a, b) => a.epoch - b.epoch);
}

export function parameterDiff(runs: RunDetail[]) {
  const configs = runs.map(({ spec }) => {
    const project = spec.project;
    const values = new Map<string, string>();
    for (const [key, value] of Object.entries(project?.training ?? {})) {
      if (!key.includes('code') && key !== 'metric_formulas') values.set(key, JSON.stringify(value));
    }
    for (const graph of project?.graphs ?? []) {
      if (graph.kind === 'experiment') continue;
      graph.nodes.forEach((node, index) => {
        const prefix = graph.kind + '[' + index + ']';
        values.set(prefix, node.type);
        for (const [key, value] of Object.entries(node.params)) {
          values.set(prefix + '.' + key, JSON.stringify(value));
        }
      });
    }
    return values;
  });
  return [...new Set(configs.flatMap(config => [...config.keys()]))]
    .map(key => ({ key, cells: configs.map(config => config.get(key) ?? '—') }))
    .filter(row => new Set(row.cells).size > 1);
}
