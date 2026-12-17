/** Pure helpers for paginated, filtered run history queries and stable merging (#105). */

const TERMINAL = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED']);

export interface RunHistoryQuery {
  kinds?: readonly string[];
  projectId?: string | null;
  state?: string | null;
  limit?: number;
  cursor?: string | null;
}

export function buildRunHistoryPath(query: RunHistoryQuery): string {
  const params = new URLSearchParams();
  if (query.kinds && query.kinds.length > 0) {
    params.set('kind', query.kinds.join(','));
  }
  if (query.projectId) {
    params.set('project_id', query.projectId);
  }
  if (query.state) {
    params.set('state', query.state);
  }
  if (query.limit !== undefined) {
    params.set('limit', String(query.limit));
  }
  if (query.cursor) {
    params.set('cursor', query.cursor);
  }
  const qs = params.toString();
  return qs ? '/runs/history?' + qs : '/runs/history';
}

export function compareRunOrder(
  a: { created: number; id: string },
  b: { created: number; id: string },
): number {
  if (a.created !== b.created) return b.created - a.created;
  if (a.id === b.id) return 0;
  return b.id > a.id ? 1 : -1;
}

export function mergeHistoryItems<T extends { id: string; created: number }>(
  existing: readonly T[],
  incoming: readonly T[],
): T[] {
  const map = new Map<string, T>();
  for (const item of existing) map.set(item.id, item);
  for (const item of incoming) map.set(item.id, item);
  return Array.from(map.values()).sort(compareRunOrder);
}

export function filterLiveJobsForHistory<
  T extends { id: string; kind: string; state: string; project_id?: string | null },
>(
  liveJobs: readonly T[],
  filter: { kinds?: readonly string[]; projectId?: string | null; state?: string | null },
): T[] {
  const kindSet = filter.kinds && filter.kinds.length > 0 ? new Set(filter.kinds) : null;
  return liveJobs.filter((job) => {
    if (kindSet && !kindSet.has(job.kind)) return false;
    if (filter.projectId && job.project_id !== filter.projectId) return false;
    if (filter.state) {
      if (filter.state === 'active') {
        if (TERMINAL.has(job.state)) return false;
      } else if (job.state !== filter.state) {
        return false;
      }
    }
    return true;
  });
}
