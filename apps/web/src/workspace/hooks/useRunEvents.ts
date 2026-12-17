import { useEffect, useRef } from 'react';
import type { Dispatch, MutableRefObject, SetStateAction } from 'react';
import { terminal } from '../../jobLabels';
import type { RunDetail, RunEvent } from '../../types';
import { WorkspaceError } from '../../auth/bootstrap/session';
import type { Api } from '../contracts';

interface UseRunEventsOptions {
  api: Api;
  run: RunDetail | null;
  selectedRunRef: MutableRefObject<string | null>;
  setEvents: Dispatch<SetStateAction<RunEvent[]>>;
  setRun: Dispatch<SetStateAction<RunDetail | null>>;
  onError: (error: unknown) => void;
}

/**
 * Streams training run events over SSE and tears down the EventSource on unmount and pagehide
 * so WebKit/Safari never raises a spurious pageerror during navigation away.
 */
export function useRunEvents({
  api,
  run,
  selectedRunRef,
  setEvents,
  setRun,
  onError,
}: UseRunEventsOptions): void {
  const runId = run?.id;
  const completeHistory = useRef<string | undefined>(undefined);
  const finished = !!run && terminal.includes(run.state);

  useEffect(() => {
    completeHistory.current = undefined;
    setEvents([]);
  }, [runId]);

  // Polling can observe completion even if the last SSE message was lost.
  // Refresh the history on that transition without opening another stream.
  useEffect(() => {
    // The terminal event is already in the current log when SSE wins the race.
    // Re-fetch only when polling saw completion before the stream did.
    if (!runId || (finished && completeHistory.current === runId)) return;
    let generation = 0;
    let retryDelay = 1000;
    let reportedFailure = false;
    let resumeTimer: number | undefined;
    let source: EventSource | undefined;
    let pending: AbortController | undefined;

    const stop = () => {
      generation++;
      pending?.abort();
      pending = undefined;
      window.clearTimeout(resumeTimer);
      source?.close();
      source = undefined;
    };
    const retry = () => {
      stop();
      resumeTimer = window.setTimeout(load, retryDelay);
      retryDelay = Math.min(10000, retryDelay * 2);
    };
    const pauseForUnload = () => {
      stop();
      // If navigation is declined, replay everything missed while the stream
      // was closed. A real pagehide or a change of selection cancels the retry.
      resumeTimer = window.setTimeout(load, 3000);
    };

    const visibility = () => {
      stop();
      if (document.visibilityState !== 'hidden') void load();
    };
    document.addEventListener('visibilitychange', visibility);
    window.addEventListener('pageshow', visibility);
    window.addEventListener('online', visibility);
    window.addEventListener('beforeunload', pauseForUnload);
    window.addEventListener('pagehide', stop);

    async function load() {
      const request = generation;
      const current = () => generation === request && selectedRunRef.current === runId;
      const eventError = (error: unknown) => {
        if (current()) onError(error);
      };
      if (!current()) return;
      pending = new AbortController();
      const old = await api<RunEvent[]>('/runs/' + runId + '/events', undefined, 'GET', pending.signal).catch((error) => {
        if (!current()) return;
        if (error instanceof WorkspaceError && error.status >= 400 && error.status < 500 && ![408, 429].includes(error.status)) {
          onError(error);
          return;
        }
        if (!reportedFailure && retryDelay >= 4000) {
          onError(error);
          reportedFailure = true;
        }
        retry();
      });
      if (!old || !current()) return;
      pending = undefined;
      reportedFailure = false;
      setEvents(old);
      const last = old.at(-1);
      if (last?.type === 'status' && last.data.state && terminal.includes(last.data.state)) {
        completeHistory.current = runId;
        return;
      }
      if (finished) return;

      const stream = new EventSource('/api/v1/runs/' + runId + '/events?stream=true&after_seq=' + (last?.seq ?? 0));
      source = stream;
      stream.onmessage = (event) => {
        if (!current() || source !== stream) return;
        const parsed = JSON.parse(event.data) as RunEvent;
        retryDelay = 1000;
        setEvents((prev) => (prev.some((v) => v.seq === parsed.seq) ? prev : [...prev, parsed]));
        if (parsed.type === 'status' && parsed.data.state && terminal.includes(parsed.data.state)) {
          completeHistory.current = runId;
          stream.close();
          source = undefined;
          pending = new AbortController();
          api<RunDetail>('/runs/' + runId, undefined, 'GET', pending.signal)
            .then((detail) => {
              if (current() && detail.id === runId) setRun(detail);
            })
            .catch(eventError);
        }
      };
      stream.onerror = () => {
        if (!current() || source !== stream) return;
        // Replay the gap before reopening SSE at the latest sequence number.
        retry();
      };
    }

    void load();
    return () => {
      document.removeEventListener('visibilitychange', visibility);
      window.removeEventListener('pageshow', visibility);
      window.removeEventListener('online', visibility);
      window.removeEventListener('beforeunload', pauseForUnload);
      window.removeEventListener('pagehide', stop);
      stop();
    };
  }, [runId, finished]);
}
