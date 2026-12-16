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
    let generation = 0;
    let resumeTimer: number | undefined;
    let source: EventSource | undefined;

    const stop = () => {
      generation++;
      window.clearTimeout(resumeTimer);
      source?.close();
      source = undefined;
    };
    const pauseForUnload = () => {
      stop();
      // If navigation is declined, replay everything missed while the stream
      // was closed. A real pagehide or a change of selection cancels the retry.
      resumeTimer = window.setTimeout(load, 3000);
    };

    window.addEventListener('beforeunload', pauseForUnload);
    window.addEventListener('pagehide', stop);

    async function load() {
      const request = generation;
      const current = () => generation === request && selectedRunRef.current === runId;
      const eventError = (error: unknown) => {
        if (current()) onError(error);
      };
      if (!current()) return;
      const old = await api<RunEvent[]>('/runs/' + runId + '/events').catch(eventError);
      if (!old || !current()) return;
      setEvents(old);
      const last = old.at(-1);
      if (runState && terminal.includes(runState)) return;
      if (last?.type === 'status' && last.data.state && terminal.includes(last.data.state)) return;

      const stream = new EventSource('/api/v1/runs/' + runId + '/events?stream=true&after_seq=' + (last?.seq ?? 0));
      source = stream;
      stream.onmessage = (event) => {
        if (!current() || source !== stream) return;
        const parsed = JSON.parse(event.data) as RunEvent;
        setEvents((prev) => (prev.some((v) => v.seq === parsed.seq) ? prev : [...prev, parsed]));
        if (parsed.type === 'status' && parsed.data.state && terminal.includes(parsed.data.state)) {
          stream.close();
          source = undefined;
          api<RunDetail>('/runs/' + runId)
            .then((detail) => {
              if (current() && detail.id === runId) setRun(detail);
            })
            .catch(eventError);
        }
      };
      stream.onerror = () => {
        if (!current() || source !== stream) return;
        stream.close();
        source = undefined;
        api<RunEvent[]>('/runs/' + runId + '/events')
          .then((list) => {
            if (current()) setEvents(list);
          })
          .catch(eventError);
      };
    }

    void load();
    return () => {
      window.removeEventListener('beforeunload', pauseForUnload);
      window.removeEventListener('pagehide', stop);
      stop();
    };
  }, [runId]);
}
