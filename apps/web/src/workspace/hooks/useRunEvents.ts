import { useEffect } from 'react';
import type { Dispatch, MutableRefObject, SetStateAction } from 'react';
import { terminal } from '../../jobLabels';
import type { RunDetail, RunEvent } from '../../types';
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
  const runState = run?.state;

  useEffect(() => {
    if (!runId) return;
    setEvents([]);
    let after = 0;
    let disposed = false;
    let unloading = false;
    let resumeTimer: number | undefined;
    let source: EventSource | undefined;

    const pauseForUnload = () => {
      unloading = true;
      source?.close();
      source = undefined;
      window.clearTimeout(resumeTimer);
      resumeTimer = window.setTimeout(() => {
        unloading = false;
      }, 3000);
    };
    const stop = () => {
      disposed = true;
      unloading = true;
      window.clearTimeout(resumeTimer);
      source?.close();
      source = undefined;
    };
    const eventError = (error: unknown) => {
      if (!disposed && !unloading && selectedRunRef.current === runId) onError(error);
    };

    window.addEventListener('beforeunload', pauseForUnload);
    window.addEventListener('pagehide', stop);

    async function load() {
      const old = await api<RunEvent[]>('/runs/' + runId + '/events');
      if (disposed || unloading) return;
      setEvents(old);
      after = old.at(-1)?.seq || 0;
      if (runState && terminal.includes(runState)) return;

      source = new EventSource('/api/v1/runs/' + runId + '/events?stream=true&after_seq=' + after);
      source.onmessage = (event) => {
        const parsed = JSON.parse(event.data) as RunEvent;
        setEvents((prev) => (prev.some((v) => v.seq === parsed.seq) ? prev : [...prev, parsed]));
        if (parsed.type === 'status' && parsed.data.state && terminal.includes(parsed.data.state)) {
          source?.close();
          api<RunDetail>('/runs/' + runId)
            .then((detail) => {
              if (!disposed && !unloading && selectedRunRef.current === detail.id) setRun(detail);
            })
            .catch(eventError);
        }
      };
      source.onerror = () => {
        source?.close();
        if (disposed || unloading) return;
        api<RunEvent[]>('/runs/' + runId + '/events')
          .then((list) => {
            if (!disposed && !unloading) setEvents(list);
          })
          .catch(eventError);
      };
    }

    load().catch(eventError);
    return () => {
      window.removeEventListener('beforeunload', pauseForUnload);
      window.removeEventListener('pagehide', stop);
      stop();
    };
  }, [runId]);
}
