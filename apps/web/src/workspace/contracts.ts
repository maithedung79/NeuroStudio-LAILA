/** Shared typed contracts between the Workspace orchestrator, its hooks and lab modules. */
import type { StudioApi } from '../auth/bootstrap/session';

/** Typed wrapper around the session API. Callers choose the response type explicitly. */
export type Api = <T = unknown>(path: string, body?: unknown, method?: string) => Promise<T>;

/** Runs a busy-guarded async action; errors are surfaced by the orchestrator. */
export type Act = <T>(fn: () => Promise<T>) => Promise<T | undefined>;

export function typedApi(api: StudioApi): Api {
  return api as Api;
}
