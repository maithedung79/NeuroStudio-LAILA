import { ArrowRight, Eye, EyeOff, LoaderCircle, LockKeyhole, Mail, UserRound } from 'lucide-react';
import { useId, useLayoutEffect, useRef, useState } from 'react';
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
  mode,
  fields,
  locale,
  pending,
  feedback,
  onSubmit,
  onInput,
}: FormProps & { mode: AuthMode; fields: FieldSpec[] }) {
  const id = useId();
  const form = useRef<HTMLFormElement>(null);
  const copy = AUTH_COPY[locale];
  const text = copy[mode];
  const invalid = feedback?.kind === 'invalid' ? feedback.invalid : null;
  const failure = feedback?.kind === 'failure' ? (feedback.error as { field?: string; code?: string }) : null;
  const serverField =
    failure?.code === 'INVALID_CREDENTIALS' ? 'password' : fields.find((f) => f.name === failure?.field)?.name;
  const [shown, setShown] = useState<Partial<Record<Field, boolean>>>({});
  const en = locale === 'en';
  useLayoutEffect(() => {
    if (feedback?.kind === 'invalid' || serverField) {
      form.current?.querySelector<HTMLInputElement>('[aria-invalid="true"]')?.focus();
    } else if (feedback?.kind === 'failure' && document.activeElement === document.body) {
      // Disabling the submit button can drop keyboard focus. Do not steal it from another panel.
      form.current?.querySelector<HTMLElement>('[role="alert"]')?.focus();
    }
  }, [feedback, serverField]);

  return (
    <form
      ref={form}
      className="auth-form"
      onSubmit={onSubmit}
      onInput={onInput}
      aria-labelledby={id + '-title'}
      aria-busy={pending}
      noValidate
    >
      <div className="auth-header">
        <h2 id={id + '-title'} className="auth-title">
          {text.title}
        </h2>
        <p className="auth-subtitle">{text.subtitle}</p>
      </div>

      {feedback?.kind === 'failure' && !serverField && (
        <div role="alert" tabIndex={-1} className="auth-banner-error">
          {authErrorMessage(feedback.error, locale)}
        </div>
      )}
      {(feedback?.kind === 'success' || feedback?.kind === 'callbackError') && (
        <div role="status" className={feedback.kind === 'success' ? 'auth-banner-status' : 'auth-banner-warning'}>
          {feedback.kind === 'success' ? text.success : copy.callbackError}
        </div>
      )}

      {fields.map(({ name, type = 'text', autoComplete }) => {
        const fieldId = id + '-' + name;
        const message =
          invalid?.field === name
            ? copy.validation[invalid.reason]
            : serverField === name
              ? authErrorMessage(failure, locale)
              : null;
        const Icon = type === 'password' ? LockKeyhole : type === 'email' ? Mail : UserRound;
        const visibility = shown[name] ? (en ? 'Hide' : 'Ẩn') : en ? 'Show' : 'Hiện';
        const placeholder = name === 'password' && mode === 'register' ? 'newPassword' : name;
        return (
          <div className="auth-field" key={name}>
            <label className="auth-label" htmlFor={fieldId}>
              {copy.labels[name]}
            </label>
            <div className="auth-control">
              <Icon size={17} aria-hidden="true" />
              <input
                id={fieldId}
                className="auth-input"
                name={name}
                type={shown[name] ? 'text' : type}
                autoComplete={autoComplete}
                placeholder={copy.placeholders[placeholder]}
                required={name !== 'display_name'}
                disabled={pending}
                aria-invalid={message ? true : undefined}
                aria-describedby={message ? fieldId + '-error' : undefined}
              />
              {type === 'password' && (
                <button
                  type="button"
                  className="peek"
                  disabled={pending}
                  aria-label={visibility + ' ' + copy.labels[name].toLowerCase()}
                  aria-pressed={!!shown[name]}
                  onClick={() => setShown((current) => ({ ...current, [name]: !current[name] }))}
                >
                  {shown[name] ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              )}
            </div>
            {message && (
              <span id={fieldId + '-error'} className="auth-field-error" role="alert">
                {message}
              </span>
            )}
          </div>
        );
      })}
      <button className="auth-submit" type="submit" disabled={pending}>
        {pending ? (
          <>
            <LoaderCircle className="spin" size={17} />
            {text.pending}
          </>
        ) : (
          <>
            {failure?.code === 'NETWORK_ERROR' ? (en ? 'Try again' : 'Thử lại') : text.submit}
            <ArrowRight size={18} />
          </>
        )}
      </button>
    </form>
  );
}
