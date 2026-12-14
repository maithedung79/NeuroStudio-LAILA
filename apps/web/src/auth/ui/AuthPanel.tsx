import { useId, useLayoutEffect, useRef, useState } from 'react';
import type { FormEvent, KeyboardEvent } from 'react';
import type { AuthMode, AuthPanelProps, AuthSession } from './contracts';
import type { Feedback } from './AuthForm';
import { AUTH_COPY } from './copy';
import { LoginForm } from './LoginForm';
import { RegisterForm } from './RegisterForm';
import { readAuthInput } from './validation';
import './auth.css';

const modes = ['login', 'register'] as const;

export function AuthPanel({
  initialMode = 'login', client, locale, onAuthenticated, onModeChange,
}: AuthPanelProps) {
  const id = useId();
  const copy = AUTH_COPY[locale];
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [pending, setPending] = useState(false);
  // Lock synchronously, including events in the same render. Invalidate late results on unmount.
  const inFlight = useRef<AbortController | null>(null);
  const [confirming, setConfirming] = useState(false);
  useLayoutEffect(() => () => {
    inFlight.current?.abort();
    inFlight.current = null;
  }, []);

  function selectMode(next: AuthMode) {
    if (confirming || next === mode) return;
    inFlight.current?.abort();
    inFlight.current = null;
    setPending(false);
    setFeedback(null);
    setMode(next);
    onModeChange?.(next);
  }

  function handleKey(event: KeyboardEvent<HTMLButtonElement>) {
    if (confirming) return;
    let next: AuthMode;
    switch (event.key) {
      case 'ArrowLeft':
      case 'ArrowRight': next = mode === 'login' ? 'register' : 'login'; break;
      case 'Home': next = 'login'; break;
      case 'End': next = 'register'; break;
      default: return;
    }
    event.preventDefault();
    selectMode(next);
    document.getElementById(id + '-tab-' + next)?.focus();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const form = event.currentTarget;
    const result = readAuthInput(mode, new FormData(form));
    if ('invalid' in result) {
      setFeedback({ kind: 'invalid', invalid: result.invalid });
      return;
    }

    const request = new AbortController();
    inFlight.current = request;
    setPending(true);
    setFeedback(null);
    try {
      let session: AuthSession;
      try {
        session = await (result.mode === 'login'
          ? client.login(result.input, request.signal)
          : client.register(result.input, request.signal));
      } catch (error) {
        if (inFlight.current === request) setFeedback({ kind: 'failure', error });
        return;
      }
      if (inFlight.current !== request) return;
      // Once the server has set its cookie, finish /me before allowing another write.
      setConfirming(true);
      form.reset();
      // An integration failure cannot turn a successful login into a credential error.
      try {
        await onAuthenticated?.(session);
        if (inFlight.current === request) setFeedback({ kind: 'success' });
      } catch {
        if (inFlight.current === request) setFeedback({ kind: 'callbackError' });
      }
    } finally {
      if (inFlight.current === request) {
        inFlight.current = null;
        setConfirming(false);
        setPending(false);
      }
    }
  }

  function handleInput(event: FormEvent<HTMLFormElement>) {
    if (!feedback) return;
    if (feedback.kind === 'invalid' && event.target instanceof HTMLInputElement) {
      const field = feedback.invalid.field;
      if (event.target.name !== field &&
          !(field === 'confirmPassword' && event.target.name === 'password')) return;
    }
    setFeedback(null);
  }

  const Form = mode === 'login' ? LoginForm : RegisterForm;
  return (
    <section className="auth-panel" lang={locale} aria-label={copy.panel}>
      <div className="auth-tabs" role="tablist" aria-label={copy.tabs}>
        {modes.map(item => (
          <button
            key={item} type="button" className="auth-tab" role="tab"
            id={id + '-tab-' + item} aria-controls={id + '-panel-' + item}
            aria-selected={item === mode} tabIndex={item === mode ? 0 : -1}
            onKeyDown={handleKey} onClick={() => selectMode(item)} disabled={confirming}
          >
            {copy[item].tab}
          </button>
        ))}
      </div>
      {modes.map(item => (
        <div key={item} role="tabpanel" id={id + '-panel-' + item}
          aria-labelledby={id + '-tab-' + item} hidden={item !== mode}>
          {item === mode && (
            <Form locale={locale} pending={pending} feedback={feedback}
              onSubmit={handleSubmit} onInput={handleInput} />
          )}
        </div>
      ))}
    </section>
  );
}
