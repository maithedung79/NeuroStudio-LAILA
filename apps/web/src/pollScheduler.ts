export interface PollClock {
  set: (callback: () => void, ms: number) => unknown;
  clear: (timer: unknown) => void;
}
/** One request at a time. A refresh during a request coalesces into one follow-up. */
export function pollScheduler(task: () => Promise<void>, delay: () => number, clock: PollClock) {
  let timer: unknown;
  let stopped = false;
  let running = false;
  let again = false;
  let failures = 0;
  const schedule = (ms: number) => { clock.clear(timer); timer = clock.set(() => { void tick(); }, ms); };
  async function tick() {
    if (stopped) return;
    if (running) { again = true; return; }
    running = true;
    try { await task(); failures = 0; }
    catch { failures++; }
    finally {
      running = false;
      if (!stopped) schedule(again ? 0 : Math.min(30000, delay() * 2 ** Math.min(failures, 4)));
      again = false;
    }
  }
  schedule(delay());
  return {
    refresh: () => { clock.clear(timer); void tick(); },
    resume: () => { if (stopped) { stopped = false; void tick(); } },
    stop: () => { stopped = true; clock.clear(timer); },
  };
}
