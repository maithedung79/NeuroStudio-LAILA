import { useEffect, useRef, useState } from 'react';
import type { StudioApi } from './auth/bootstrap/session';
import { terminal } from './jobLabels';

export interface StudioRunBase {
  id: string;
  state: string;
  parent_id?: string | null;
  kind?: string;
  error?: string | null;
}

function errorName(error: unknown): string | undefined {
  return typeof error === 'object' && error !== null && 'name' in error && typeof error.name === 'string'
    ? error.name
    : undefined;
}

function errorStatus(error: unknown): number | undefined {
  return typeof error === 'object' && error !== null && 'status' in error && typeof error.status === 'number'
    ? error.status
    : undefined;
}

/** A selection has its own lifetime, even when the user goes from A to B to A. */
export function useStudioRun<T extends StudioRunBase = StudioRunBase>(
  api: StudioApi,
  onError: (error: unknown) => void,
) {
  const [selection, setSelection] = useState({ id: '', version: 0 });
  const [run, setRun] = useState<T | null>(null);
  const version = useRef(0);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const current = () => mounted.current && version.current === selection.version;
  const select = (id: string, initial: T | null = null) => {
    setSelection({ id, version: ++version.current });
    setRun(initial);
  };

  useEffect(() => {
    if (!selection.id) return;
    let live = true;
    let timer: number | undefined;
    const stop = () => {
      live = false;
      window.clearTimeout(timer);
    };
    window.addEventListener('pagehide', stop);

    async function read() {
      try {
        const detail = (await api('/runs/' + selection.id)) as T;
        if (!live || !current()) return;
        if (detail.id !== selection.id) {
          setRun(null);
          onError(Error('RUN_ID_MISMATCH'));
          return;
        }
        setRun(detail);
        if (terminal.includes(detail.state)) return;
      } catch (error: unknown) {
        if (!live || !current() || errorName(error) === 'AbortError') return;
        onError(error);
        const status = errorStatus(error);
        if (status !== undefined && status >= 400 && status < 500) {
          setRun(null);
          return;
        }
      }
      // Never overlap reads. A delayed RUNNING response must not win over COMPLETED.
      if (live) timer = window.setTimeout(read, 1500);
    }
    void read();
    return () => {
      window.removeEventListener('pagehide', stop);
      stop();
    };
  }, [api, selection]);

  return { run, select, current, id: selection.id };
}
