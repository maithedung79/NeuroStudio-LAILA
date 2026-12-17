import { useCallback, useEffect, useRef, useState } from 'react';
import type { Api } from '../contracts';

/** SessionGate remounts the workspace when the session changes. Each lesson
 * resource can fail and retry independently of the project bootstrap. */
export function useLessonResource<T>(api: Api, path: '/curriculum' | '/learning', initial: T) {
  const [value, setValue] = useState(initial);
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading');
  const pending = useRef<AbortController | null>(null);

  const reload = useCallback(() => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setStatus('loading');
    api<T>(path, undefined, 'GET', controller.signal).then(
      (result) => {
        if (controller.signal.aborted) return;
        setValue(result);
        setStatus('ready');
      },
      () => {
        if (!controller.signal.aborted) setStatus('failed');
      },
    );
  }, [api, path]);

  useEffect(() => {
    reload();
    return () => pending.current?.abort();
  }, [reload]);

  return { value, setValue, status, reload };
}
