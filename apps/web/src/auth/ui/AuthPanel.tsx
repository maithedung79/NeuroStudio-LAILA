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
  const inFlight = useRef(false);
  useLayoutEffect(() => () => { inFlight.current = false; }, []);

  function selectMode(next: AuthMode) {
    if (inFlight.current || next === mode) return;
    setFeedback(null);
    setMode(next);
    onModeChange?.(next);
  }

  function handleKey(event: KeyboardEvent<HTMLButtonElement>) {
    if (inFlight.current) return;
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

    inFlight.current = true;
    setPending(true);
    setFeedback(null);
    try {
      let session: AuthSession;
      try {
        session = await (result.mode === 'login'
          ? client.login(result.input)
          : client.register(result.input));
      } catch (error) {
        if (inFlight.current) setFeedback({ kind: 'failure', error });
        return;
      }
      if (!inFlight.current) return;
      form.reset();
      // An integration failure cannot turn a successful login into a credential error.
      try {
        await onAuthenticated?.(session);
        if (inFlight.current) setFeedback({ kind: 'success' });
      } catch {
        if (inFlight.current) setFeedback({ kind: 'callbackError' });
      }
    } finally {
      if (inFlight.current) {
        inFlight.current = false;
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
            onKeyDown={handleKey} onClick={() => selectMode(item)} disabled={pending}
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
