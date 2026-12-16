import { useEffect, useRef, useState } from 'react';
import type { StudioApi } from './auth/bootstrap/session';
import { terminal } from './jobLabels';

/** A selection has its own lifetime, even when the user goes from A to B to A. */
export function useStudioRun(api: StudioApi, onError: (error: unknown) => void) {
  const [selection, setSelection] = useState({ id: '', version: 0 });
  const [run, setRun] = useState<any>(null);
  const version = useRef(0);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  const current = () => mounted.current && version.current === selection.version;
  const select = (id: string, initial: any = null) => {
    setSelection({ id, version: ++version.current });
    setRun(initial);
  };

  useEffect(() => {
    if (!selection.id) return;
    let live = true;
    let timer: number | undefined;
    async function read() {
      try {
        const detail = await api('/runs/' + selection.id);
        if (!live || !current()) return;
        if (detail.id !== selection.id) {
          setRun(null);
          onError(Error('RUN_ID_MISMATCH'));
          return;
        }
        setRun(detail);
        if (terminal.includes(detail.state)) return;
      } catch (error: any) {
        if (!live || !current() || error.name === 'AbortError') return;
        onError(error);
        if (error.status >= 400 && error.status < 500) {
          setRun(null);
          return;
        }
      }
      // Never overlap reads. A delayed RUNNING response must not win over COMPLETED.
      timer = window.setTimeout(read, 1500);
    }
    void read();
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [api, selection]);

  return { run, select, current, id: selection.id };
}
