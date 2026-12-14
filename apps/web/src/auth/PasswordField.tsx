import { Eye, EyeOff, KeyRound } from 'lucide-react';
import { useState } from 'react';
import { getLanguage } from '../i18n';

export function PasswordField({ label, name, error }: { label: string; name: string; error?: string }) {
  const [visible, setVisible] = useState(false);
  const en = getLanguage() === 'en';
  return (
    <div className="auth-field">
      <label className="auth-label" htmlFor={name}>{label}</label>
      <div className="auth-control">
        <KeyRound size={16} />
        <input
          className="auth-input"
          name={name}
          id={name}
          required
          maxLength={128}
          type={visible ? 'text' : 'password'}
          autoComplete={name.includes('current') ? 'current-password' : 'new-password'}
          aria-invalid={!!error}
          aria-describedby={error ? name + '-error' : undefined}
        />
        <button
          type="button"
          className="peek"
          onClick={() => setVisible(!visible)}
          aria-label={(visible ? (en ? 'Hide' : 'Ẩn') : en ? 'Show' : 'Hiện') + ' ' + label.toLowerCase()}
        >
          {visible ? <EyeOff size={17} /> : <Eye size={17} />}
        </button>
      </div>
      {error && (
        <span className="auth-field-error" role="alert" id={name + '-error'}>
          {error}
        </span>
      )}
    </div>
  );
}
