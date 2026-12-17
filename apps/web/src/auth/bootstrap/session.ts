import { AuthClientError, createAuthClient } from '../client/http.js';
import type { AuthClient, AuthMe, AuthUser } from '../client/types.js';

export type BrowserSession = {
  accounts: boolean;
  emailEnabled: boolean;
  client: AuthClient;
  current: AuthMe | null;
  csrf: string;
  expired: boolean;
};

export type StudioApi = <T = unknown>(path: string, body?: unknown, method?: string, requestSignal?: AbortSignal) => Promise<T>;

export type WorkspaceSession = {
  user: AuthUser | null;
  accountDraftKey?: string;
  api: StudioApi;
  logout: () => Promise<void>;
  passwordChanged: () => void;
  sessionEnded: (reason: 'closed' | 'pendingFiles' | 'everywhere') => void;
  updateProfile: (profile: AuthMe) => void;
};

export async function bootstrap(fetchImpl: typeof fetch): Promise<BrowserSession> {
  const response = await fetchImpl('/api/v1/session', {
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'error',
  });
  if (!response.ok) throw new Error('BOOTSTRAP_FAILED');
  const data = await response.json();
  if (!data || typeof data.token !== 'string' || !data.token || typeof data.accounts !== 'boolean') {
    throw new Error('INVALID_BOOTSTRAP');
  }

  const csrf: string = data.token;
  const session: BrowserSession = {
    accounts: data.accounts,
    emailEnabled: data.email_enabled === true,
    csrf,
    expired: false,
    current: null,
    client: createAuthClient({
      getCsrfToken: () => csrf,
      fetchImpl: (input, init) => {
        // A tab left in the background must not sign out a newly selected account.
        if (session.current && init?.method === 'POST') {
          const headers = new Headers(init.headers);
          headers.set('X-Neuro-Account', session.current.user.id);
          return fetchImpl(input, { ...init, headers });
        }
        return fetchImpl(input, init);
      },
    }),
  };
  // A cookie hint skips an unnecessary 401 on first visit. Only /auth/me can confirm identity.
  if (session.accounts && data.has_account_cookie !== false) {
    try {
      session.current = await session.client.me();
    } catch (error) {
      if (!(error instanceof AuthClientError) || error.status !== 401 || error.code === 'SESSION_REQUIRED')
        throw error;
      session.expired = error.code === 'TOKEN_EXPIRED' || error.code === 'TOKEN_INVALID';
    }
  }
  return session;
}

export async function confirmSession(session: BrowserSession, expectedId: string): Promise<AuthMe> {
  const confirmed = await session.client.me();
  if (confirmed.user.id !== expectedId) throw new Error('ACCOUNT_CHANGED');
  session.current = confirmed;
  return confirmed;
}

export type EmailLink = { purpose: 'verify' | 'change' | 'reset'; token: string };

export function emailLink(hash: string): EmailLink | null {
  const match = /^#(verify|reset|change)=([A-Za-z0-9_-]{43})$/.exec(hash);
  return match ? { purpose: match[1] as EmailLink['purpose'], token: match[2] } : null;
}

export async function emailRequest(
  session: BrowserSession, fetchImpl: typeof fetch, action: string, body: unknown, signal: AbortSignal,
) {
  if (!session.accounts || !session.emailEnabled || !session.csrf) throw new Error('EMAIL_DISABLED');
  const headers = new Headers({'Content-Type': 'application/json', 'X-NeuroStudio': session.csrf});
  if (session.current) headers.set('X-Neuro-Account', session.current.user.id);
  const response = await fetchImpl('/api/v1/auth/' + action, {
    method: 'POST', body: JSON.stringify(body), signal, credentials: 'same-origin',
    redirect: 'error', cache: 'no-store', headers,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || !(data?.accepted === true || data?.completed === true)) {
    throw new WorkspaceError(data?.code || 'EMAIL_FAILED', response.status, data?.detail || 'EMAIL_FAILED');
  }
}

export class WorkspaceError extends Error {
  readonly code: string;
  readonly status: number;
  readonly payload?: Record<string, unknown>;

  constructor(code: string, status: number, message: string, payload?: Record<string, unknown>) {
    super(message);
    this.code = code;
    this.status = status;
    this.payload = payload;
  }
}

/** All requests from this workspace (including timers) retain the original account id. */
export function workspaceApi(
  session: BrowserSession,
  fetchImpl: typeof fetch,
  signal: AbortSignal,
  invalidate: (ended: boolean) => void,
): StudioApi {
  const account = session.current?.user.id;
  if (session.accounts && !account) throw new Error('AUTH_REQUIRED');
  return async <T = unknown>(
    path: string,
    body?: unknown,
    method: string = body === undefined ? 'GET' : 'POST',
    requestSignal?: AbortSignal,
  ): Promise<T> => {
    const form = body instanceof FormData;
    const headers = new Headers();
    if (account) headers.set('X-Neuro-Account', account);
    if (method !== 'GET') headers.set('X-NeuroStudio', session.csrf);
    if (body !== undefined && !form) headers.set('Content-Type', 'application/json');
    const response = await fetchImpl('/api/v1' + path, {
      method,
      headers,
      signal: requestSignal ? AbortSignal.any([signal, requestSignal]) : signal,
      credentials: 'same-origin',
      cache: 'no-store',
      redirect: 'error',
      body: body === undefined ? undefined : form ? body : JSON.stringify(body),
    });
    if (response.ok && response.headers.get('Content-Type')?.startsWith('application/zip')) {
      return (await response.blob()) as unknown as T;
    }
    const data = (await response.json().catch(() => null)) as Record<string, unknown> | null;
    if (!response.ok || data == null) {
      // Do not replay a write after a restart, an expired session or an account switch.
      if (!signal.aborted && (response.status === 401 || data?.code === 'CSRF_REJECTED')) {
        // Refreshing the local CSRF handshake does not end an account session.
        invalidate(!!account && response.status === 401 && data?.code !== 'SESSION_REQUIRED');
      }
      const firstDetail = Array.isArray(data?.detail) ? (data.detail[0] as { msg?: unknown } | undefined)?.msg : undefined;
      const detail =
        typeof data?.detail === 'string'
          ? data.detail
          : typeof firstDetail === 'string'
            ? firstDetail
            : undefined;
      const code = typeof data?.code === 'string' ? data.code : 'HTTP_ERROR';
      throw new WorkspaceError(code, response.status, detail || 'HTTP ' + response.status, data ?? undefined);
    }
    return data as T;
  };
}
