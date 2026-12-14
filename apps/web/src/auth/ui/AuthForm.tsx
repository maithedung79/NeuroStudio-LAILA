import { useId, useLayoutEffect, useRef } from 'react';
import type { FormEventHandler } from 'react';
import type { AuthMode, Locale } from './contracts';
import { AUTH_COPY, authErrorMessage } from './copy';
import type { Field, InvalidField } from './validation';

export type Feedback =
  | { kind: 'invalid'; invalid: InvalidField }
  | { kind: 'failure'; error: unknown }
  | { kind: 'success' | 'callbackError' };

export interface FormProps {
  locale: Locale;
  pending: boolean;
  feedback: Feedback | null;
  onSubmit: FormEventHandler<HTMLFormElement>;
  onInput: FormEventHandler<HTMLFormElement>;
}

interface FieldSpec {
  name: Field;
  type?: 'text' | 'email' | 'password';
  autoComplete: string;
}

export function AuthForm({
  mode, fields, locale, pending, feedback, onSubmit, onInput,
}: FormProps & { mode: AuthMode; fields: FieldSpec[] }) {
  const id = useId();
  const form = useRef<HTMLFormElement>(null);
  const copy = AUTH_COPY[locale];
  const text = copy[mode];
  const invalid = feedback?.kind === 'invalid' ? feedback.invalid : null;
  useLayoutEffect(() => {
    if (feedback?.kind === 'invalid') {
      form.current?.querySelector<HTMLInputElement>('[aria-invalid="true"]')?.focus();
    } else if (feedback?.kind === 'failure' && document.activeElement === document.body) {
      // Disabling the submit button can drop keyboard focus. Do not steal it from another panel.
      form.current?.querySelector<HTMLElement>('[role="alert"]')?.focus();
    }
  }, [feedback]);

  return (
    <form ref={form} className="auth-form" onSubmit={onSubmit} onInput={onInput}
      aria-labelledby={id + '-title'} aria-busy={pending} noValidate>
      <div className="auth-header">
        <h2 id={id + '-title'} className="auth-title">{text.title}</h2>
        <p className="auth-subtitle">{text.subtitle}</p>
      </div>

      {feedback?.kind === 'failure' && (
        <div role="alert" tabIndex={-1} className="auth-banner-error">{authErrorMessage(feedback.error, locale)}</div>
      )}
      {(feedback?.kind === 'success' || feedback?.kind === 'callbackError') && (
        <div role="status" className={feedback.kind === 'success' ? 'auth-banner-status' : 'auth-banner-warning'}>
          {feedback.kind === 'success' ? text.success : copy.callbackError}
        </div>
      )}

      {fields.map(({ name, type = 'text', autoComplete }) => {
        const fieldId = id + '-' + name;
        const message = invalid?.field === name ? copy.validation[invalid.reason] : null;
        const placeholder = name === 'password' && mode === 'register' ? 'newPassword' : name;
        return (
          <div className="auth-field" key={name}>
            <label className="auth-label" htmlFor={fieldId}>{copy.labels[name]}</label>
            <input
              id={fieldId} className="auth-input" name={name} type={type}
              autoComplete={autoComplete} placeholder={copy.placeholders[placeholder]}
              required={name !== 'display_name'} disabled={pending}
              aria-invalid={message ? true : undefined}
              aria-describedby={message ? fieldId + '-error' : undefined}
            />
            {message && (
              <span id={fieldId + '-error'} className="auth-field-error" role="alert">{message}</span>
            )}
          </div>
        );
      })}
      <button className="auth-submit" type="submit" disabled={pending}>
        {pending ? text.pending : text.submit}
      </button>
    </form>
  );
}
