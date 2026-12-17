import { useCallback, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { StudioApi } from './auth/bootstrap/session';
import { getLanguage } from './i18n';
import type { RunHistoryPage, RunSummary } from './types';
import {
  buildRunHistoryPath,
  filterLiveJobsForHistory,
  mergeHistoryItems,
} from './runHistory';

export interface UseRunHistoryOptions {
  api: StudioApi;
  kinds?: readonly string[];
  projectId?: string | null;
  state?: string | null;
  limit?: number;
  enabled?: boolean;
  liveJobs?: readonly RunSummary[];
}

export interface RunHistoryState {
  items: RunSummary[];
  total: number;
  hasMore: boolean;
  loading: boolean;
  loadingMore: boolean;
  error: string;
  loadMore: () => Promise<void>;
  refresh: () => Promise<void>;
}

function errorText(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'message' in error && typeof error.message === 'string') {
    return error.message;
  }
  return getLanguage() === 'en' ? 'Could not load run history.' : 'Không tải được lịch sử lần chạy.';
}

function isAbortError(error: unknown): boolean {
  return typeof error === 'object' && error !== null && 'name' in error && error.name === 'AbortError';
}

/**
 * Fetches paginated, filtered run history from /api/v1/runs/history independently of the
 * 1.5s status poll loop, merging fresher live updates without refetching history on every tick.
 */
export function useRunHistory({
  api,
  kinds,
  projectId,
  state,
  limit = 50,
  enabled = true,
  liveJobs = [],
}: UseRunHistoryOptions): RunHistoryState {
  const kindsKey = kinds ? kinds.join(',') : '';
  const stableKinds = useMemo(
    () => (kindsKey ? kindsKey.split(',') : undefined),
    [kindsKey],
  );

  const [fetched, setFetched] = useState<RunSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState('');

  const ticketRef = useRef(0);
  const unloadingRef = useRef(false);

  const fetchFirstPage = useCallback(async () => {
    if (!enabled || unloadingRef.current) return;
    const ticket = ++ticketRef.current;
    setLoading(true);
    setLoadingMore(false);
    setError('');
    try {
      const path = buildRunHistoryPath({
        kinds: stableKinds,
        projectId,
        state,
        limit,
      });
      const page = (await api(path)) as RunHistoryPage;
      if (ticket !== ticketRef.current || unloadingRef.current) return;
      setFetched(Array.isArray(page.items) ? page.items : []);
      setTotal(typeof page.total === 'number' ? page.total : 0);
      setHasMore(Boolean(page.has_more));
      setNextCursor(page.next_cursor ?? null);
    } catch (err) {
      if (ticket !== ticketRef.current || unloadingRef.current || isAbortError(err)) return;
      setError(errorText(err));
    } finally {
      if (ticket === ticketRef.current && !unloadingRef.current) {
        setLoading(false);
      }
    }
  }, [api, enabled, limit, projectId, stableKinds, state]);

  useLayoutEffect(() => {
    // Never render a previous project/filter's rows or cursor during a new request.
    setFetched([]);
    setTotal(0);
    setHasMore(false);
    setNextCursor(null);
    setError('');
    setLoading(false);
    setLoadingMore(false);
    const onHide = () => {
      unloadingRef.current = true;
      ticketRef.current++;
    };
    const onShow = () => {
      if (!unloadingRef.current) return;
      unloadingRef.current = false;
      void fetchFirstPage();
    };
    window.addEventListener('pagehide', onHide);
    window.addEventListener('pageshow', onShow);
    void fetchFirstPage();
    return () => {
      window.removeEventListener('pagehide', onHide);
      window.removeEventListener('pageshow', onShow);
      ticketRef.current++;
    };
  }, [fetchFirstPage]);

  const loadMore = useCallback(async () => {
    if (!enabled || !hasMore || !nextCursor || loading || loadingMore) return;
    const ticket = ticketRef.current;
    setLoadingMore(true);
    setError('');
    try {
      const path = buildRunHistoryPath({
        kinds: stableKinds,
        projectId,
        state,
        limit,
        cursor: nextCursor,
      });
      const page = (await api(path)) as RunHistoryPage;
      if (ticket !== ticketRef.current || unloadingRef.current) return;
      setFetched((prev) => mergeHistoryItems(prev, Array.isArray(page.items) ? page.items : []));
      setTotal(typeof page.total === 'number' ? page.total : 0);
      setHasMore(Boolean(page.has_more));
      setNextCursor(page.next_cursor ?? null);
    } catch (err) {
      if (ticket !== ticketRef.current || unloadingRef.current || isAbortError(err)) return;
      setError(errorText(err));
    } finally {
      if (ticket === ticketRef.current && !unloadingRef.current) {
        setLoadingMore(false);
      }
    }
  }, [api, enabled, hasMore, limit, loading, loadingMore, nextCursor, projectId, stableKinds, state]);

  const matchingLive = useMemo(
    () =>
      enabled
        ? filterLiveJobsForHistory(liveJobs, {
            kinds: stableKinds,
            projectId,
            state,
          })
        : [],
    [enabled, liveJobs, projectId, stableKinds, state],
  );

  const items = useMemo(() => {
    if (!enabled) return [];
    if (!matchingLive.length) return fetched;
    return mergeHistoryItems(fetched, matchingLive);
  }, [enabled, fetched, matchingLive]);

  const effectiveTotal = Math.max(total, items.length);

  return {
    items,
    total: effectiveTotal,
    hasMore,
    loading,
    loadingMore,
    error,
    loadMore,
    refresh: fetchFirstPage,
  };
}
