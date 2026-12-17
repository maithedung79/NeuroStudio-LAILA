import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import type { AuthMe } from '../client/types';
import { AuthClientError } from '../client/http';
import { getLanguage, localizePayload, setLanguagePreference, t } from '../../i18n';
import type { Language } from '../../i18n';
import { Welcome } from './Welcome';
import { EmailFlow } from './EmailFlow';
import { bootstrap, confirmSession, emailLink, workspaceApi, WorkspaceError } from './session';
import type { BrowserSession, WorkspaceSession } from './session';
import {
  clearAccountDrafts, clearOtherAccountDrafts, defaultSessionStorage, draftStorageKey,
  pruneExpiredAccountDrafts,
} from '../../projects/draftStorage';

export type Preferences = {
  language: Language;
  setLanguage: (language: Language) => void;
  theme: string;
  setTheme: (theme: string) => void;
};

export type Announcement = 'password' | 'expired' | 'logout' | 'verified' | 'closed' | 'pendingFiles' | 'everywhere' | null;
const signalKey = 'neurostudio-session-change';

function announce(change: 'account' | 'profile') {
  // Storage events are delivered only to other tabs. No account or session data is persisted.
  try {
    localStorage.setItem(signalKey, change + '-' + crypto.randomUUID());
  } catch { /* storage blocked */ }
}

export function SessionGate({ children }: { children: (props: WorkspaceSession & Preferences) => ReactNode }) {
  const [browser, setBrowser] = useState<BrowserSession | null>(null);
  const [offline, setOffline] = useState(false);
  const [message, setMessage] = useState<Announcement>(null);
  const [language, changeLanguage] = useState(getLanguage);
  const [theme, changeTheme] = useState(document.documentElement.dataset.theme || 'light');
  const generation = useRef(0);
  const [visit, setVisit] = useState(0);
  const [link, setLink] = useState(() => emailLink(location.hash));
  const [forgot, setForgot] = useState(false);
  useEffect(() => {
    function readFragment() {
      if (!/^#(verify|reset|change)=/.test(location.hash)) return;
      const found = emailLink(location.hash);
      history.replaceState(history.state, '', location.pathname + location.search);
      if (found) { setLink(found); setForgot(false); }
    }
    readFragment();
    window.addEventListener('hashchange', readFragment);
    return () => window.removeEventListener('hashchange', readFragment);
  }, []);

  const preferences = {
    theme,
    language,
    setLanguage(next: Language) {
      setLanguagePreference(next);
      changeLanguage(next);
    },
    setTheme(next: string) {
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem('neurostudio-theme', next); } catch { /* storage blocked */ }
      changeTheme(next);
    },
  };

  const sync = useCallback(async (reset = true) => {
    const request = ++generation.current;
    if (reset) setBrowser(null);
    setOffline(false);
    try {
      const session = await bootstrap(fetch);
      if (generation.current !== request) return;
      if (session.current) clearOtherAccountDrafts(defaultSessionStorage(), session.current);
      else clearAccountDrafts();
      setBrowser(session);
      if (session.current || !session.accounts) setMessage(null);
      else if (session.expired) setMessage('expired');
    } catch {
      if (request === generation.current && reset) setOffline(true);
    }
  }, []);

  useEffect(() => {
    void sync();
    function onChange(event: StorageEvent) {
      if (event.key !== signalKey) return;
      if (!event.newValue?.startsWith('profile-')) clearAccountDrafts(defaultSessionStorage());
      setMessage(null);
      setForgot(false);
      void sync(!event.newValue?.startsWith('profile-'));
    }
    function onReturn(event: PageTransitionEvent) {
      if (event.persisted) { setVisit(v => v + 1); void sync(); }
    }
    window.addEventListener('storage', onChange);
    window.addEventListener('pageshow', onReturn);
    return () => {
      generation.current++;
      window.removeEventListener('storage', onChange);
      window.removeEventListener('pageshow', onReturn);
    };
  }, [sync]);

  useEffect(() => {
    if (!browser?.current) {
      let timer: number | undefined;
      const prune = () => {
        const next = pruneExpiredAccountDrafts();
        if (next !== undefined) {
          timer = window.setTimeout(prune, Math.min(2147483647, Math.max(1, next - Date.now())));
        }
      };
      prune();
      return () => window.clearTimeout(timer);
    }
    const deadline = browser.current.expires_at * 1000;
    let timer: number;
    function checkExpiry() {
      const remaining = deadline - Date.now();
      if (remaining > 0) {
        timer = window.setTimeout(checkExpiry, Math.min(2147483647, remaining + 100));
        return;
      }
      clearAccountDrafts();
      void sync();
    }
    timer = window.setTimeout(checkExpiry, Math.min(2147483647, Math.max(1000, deadline - Date.now() + 100)));
    function onVisible() {
      if (document.visibilityState !== 'visible') return;
      if (Date.now() >= deadline) checkExpiry();
      else void sync(false);
    }
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [browser, sync]);

  const mode = browser?.emailEnabled && (link?.purpose ?? (browser.current?.user.email_verified === false
    ? 'pending' : !browser.current && forgot ? 'forgot' : null));
  if (!browser || (browser.accounts && (!browser.current || mode))) {
    return (
      <Welcome
        key={mode || 'auth'}
        {...preferences}
        client={browser?.client}
        onForgot={browser?.emailEnabled ? () => {setMessage(null); setForgot(true);} : undefined}
        panel={mode && browser ? (
          <EmailFlow key={mode + (link?.token || '')} session={browser} start={mode} link={link} en={language === 'en'}
            back={() => { setLink(null); setForgot(false); void sync(); }}
            done={reason => {
              setLink(null); setForgot(false); setMessage(reason); void sync(); announce('account');
            }}
          />
        ) : null}
        offline={offline}
        message={message}
        retry={() => void sync()}
        onAuthenticated={async ({ user }) => {
          if (!browser) return;
          clearAccountDrafts();
          const request = ++generation.current;
          try {
            const current = await confirmSession(browser, user.id);
            if (generation.current !== request) return;
            setBrowser({ ...browser, current, expired: false });
            setMessage(null);
            announce('account');
          } catch {
            if (generation.current === request) void sync();
          }
        }}
      />
    );
  }

  const identity = browser.current ? browser.current.user.id + ':' + browser.current.expires_at : 'local';
  return (
    <BoundWorkspace
      key={`${identity}:${visit}`}
      session={browser}
      sync={sync}
      onProfile={(current) => {
        setBrowser({ ...browser, current });
        announce('profile');
      }}
      onExit={(reason) => {
        clearAccountDrafts(defaultSessionStorage());
        setMessage(reason);
        void sync();
        announce('account');
      }}
    >
      {(props) => children({ ...props, ...preferences })}
    </BoundWorkspace>
  );
}

function BoundWorkspace({
  session,
  sync,
  children,
  onProfile,
  onExit,
}: {
  session: BrowserSession;
  sync: () => Promise<void>;
  children: (props: WorkspaceSession) => ReactNode;
  onProfile: (profile: AuthMe) => void;
  onExit: (reason: Announcement) => void;
}) {
  // A new account gets an entirely new workspace, including editor state, polls and event streams.
  const [controller] = useState(() => new AbortController());
  const backgroundRequests = useRef(new Set<AbortController>());
  useEffect(() => {
    const abortBackground = () => {
      for (const req of backgroundRequests.current) req.abort();
      backgroundRequests.current.clear();
    };
    const stop = () => {
      abortBackground();
      controller.abort();
    };
    // WebKit may cancel in-flight fetches during document teardown before pagehide fires.
    window.addEventListener('beforeunload', abortBackground);
    window.addEventListener('pagehide', stop);
    return () => {
      window.removeEventListener('beforeunload', abortBackground);
      window.removeEventListener('pagehide', stop);
      stop();
    };
  }, [controller]);
  const api = useMemo<WorkspaceSession['api']>(() => {
    const trackedFetch: typeof fetch = (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method || 'GET').toUpperCase();
      const isBackground =
        method === 'GET' || url.includes('/api/v1/local/state') || url.includes('/api/v1/graphs/validate');
      if (!isBackground) return fetch(input, init);
      const reqController = new AbortController();
      const parentSignal = init?.signal;
      const onParentAbort = () => reqController.abort();
      if (parentSignal?.aborted) {
        reqController.abort();
      } else {
        parentSignal?.addEventListener('abort', onParentAbort, { once: true });
      }
      backgroundRequests.current.add(reqController);
      return fetch(input, { ...init, signal: reqController.signal }).finally(() => {
        backgroundRequests.current.delete(reqController);
        parentSignal?.removeEventListener('abort', onParentAbort);
      });
    };
    const request = workspaceApi(session, trackedFetch, controller.signal, ended => {
      if (ended) clearAccountDrafts();
      void sync();
    });
    return async <T = unknown>(path: string, body?: unknown, method?: string, signal?: AbortSignal): Promise<T> => {
      try {
        const data = await request<T>(path, body, method, signal);
        if (data && typeof data === 'object' && 'id' in data && 'kind' in data && 'state' in data && (method || (body === undefined ? 'GET' : 'POST')) !== 'GET') {
          window.dispatchEvent(new Event('neurostudio-job-submitted'));
        }
        return (data instanceof Blob ? data : localizePayload(data)) as T;
      } catch (error) {
        if (error instanceof WorkspaceError) error.message = t(error.message);
        throw error;
      }
    };
  }, [session.csrf, controller, sync]);
  return children({
    api,
    user: session.current?.user ?? null,
    accountDraftKey: session.current ? draftStorageKey({ kind: 'account', session: session.current }) : undefined,
    updateProfile: (profile) => {
      if (!controller.signal.aborted) onProfile(profile);
    },
    sessionEnded: (reason) => {
      if (!controller.signal.aborted) onExit(reason);
    },
    passwordChanged: () => {
      if (!controller.signal.aborted) onExit('password');
    },
    logout: async () => {
      try {
        await session.client.logout();
        if (!controller.signal.aborted) onExit('logout');
      } catch (error) {
        if (error instanceof AuthClientError && (error.status === 401 || error.code === 'CSRF_REJECTED')) {
          if (error.status === 401 && error.code !== 'SESSION_REQUIRED') clearAccountDrafts();
          await sync();
        } else throw error;
      }
    },
  });
}
