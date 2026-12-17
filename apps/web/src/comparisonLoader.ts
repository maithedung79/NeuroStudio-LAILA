import type { StudioApi } from './auth/bootstrap/session.js';
import type { RunDetail, RunEvent } from './types/run.js';
export type PartState = 'waiting' | 'loading' | 'ready' | 'error';
export interface ComparisonSlot {
  id: string;
  detail: PartState;
  history: PartState;
  run?: RunDetail;
  events?: RunEvent[];
}
export function comparisonLoader(api: StudioApi, project: string, ids: string[], changed: (slots: ComparisonSlot[]) => void) {
  if (ids.length < 2 || ids.length > 6 || new Set(ids).size !== ids.length) throw Error('COMPARISON_SELECTION');
  const slots: ComparisonSlot[] = ids.map(id => ({id, detail:'waiting', history:'waiting'}));
  const controller = new AbortController();
  const queue = ids.map(id => ({id, part:'detail' as 'detail' | 'history'}));
  let running = 0;
  const notify = () => { if (!controller.signal.aborted) changed(slots.map(slot => ({...slot}))); };
  async function fetchPart(id: string, part: 'detail' | 'history') {
    const slot = slots.find(s => s.id === id)!;
    slot[part] = 'loading'; notify(); running++;
    try {
      if (part === 'detail') {
        const run = await api<RunDetail>('/runs/' + id, undefined, 'GET', controller.signal);
        if (run.id !== id || run.project_id !== project || run.kind !== 'train') throw Error('RUN_MISMATCH');
        slot.run = run;
        if (slot.history === 'waiting') queue.push({id, part:'history'});
      } else {
        const events = await api<RunEvent[]>('/runs/' + id + '/events', undefined, 'GET', controller.signal);
        if (!Array.isArray(events) || events.some(event => event.run_id !== id)) throw Error('EVENT_MISMATCH');
        slot.events = events;
      }
      slot[part] = 'ready';
    } catch { slot[part] = 'error'; }
    finally { running--; notify(); pump(); }
  }
  function pump() {
    while (!controller.signal.aborted && running < 3 && queue.length) {
      const item = queue.shift()!;
      void fetchPart(item.id, item.part);
    }
  }
  pump();
  return {
    retry(id: string, part: 'detail' | 'history') {
      const slot = slots.find(s => s.id === id);
      if (!slot || slot[part] !== 'error' || controller.signal.aborted) return;
      slot[part] = 'waiting'; queue.unshift({id,part}); pump();
    },
    cancel() { controller.abort(); queue.length = 0; },
  };
}
