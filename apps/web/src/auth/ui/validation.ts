import type { AuthMode, LoginInput, RegisterInput } from './contracts';
import type { AUTH_COPY } from './copy';

export type Field = keyof typeof AUTH_COPY.vi.labels;
export type InvalidField = { field: Field; reason: keyof typeof AUTH_COPY.vi.validation };
type Result =
  | { mode: 'login'; input: LoginInput }
  | { mode: 'register'; input: RegisterInput }
  | { invalid: InvalidField };

const usernamePattern = /^[a-zA-Z0-9_.-]{3,32}$/;
const localPart = /^[a-zA-Z0-9.!#$%&'*+/=?^_`{}|~-]+$/;
const domainLabel = /^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$/;

function validEmail(email: string) {
  if (email.length > 254) return false;
  const parts = email.split('@');
  if (parts.length !== 2) return false;
  const [local, domain] = parts;
  const labels = domain.split('.');
  return localPart.test(local) && !local.startsWith('.') && !local.endsWith('.') &&
    !local.includes('..') && labels.length >= 2 && labels.every(label => domainLabel.test(label));
}

export function readAuthInput(mode: AuthMode, data: FormData): Result {
  const value = (name: Field) => String(data.get(name) ?? '');
  const password = value('password');

  if (mode === 'login') {
    const identifier = value('identifier').trim();
    if (!identifier) return { invalid: { field: 'identifier', reason: 'identifier' } };
    if (!password.trim()) return { invalid: { field: 'password', reason: 'password' } };
    return { mode, input: { identifier, password } };
  }

  const username = value('username').trim();
  const email = value('email').trim().toLowerCase();
  const displayName = value('display_name').trim();
  if (!usernamePattern.test(username)) return { invalid: { field: 'username', reason: 'username' } };
  if (!validEmail(email)) return { invalid: { field: 'email', reason: 'email' } };
  if (Array.from(displayName).length > 80) {
    return { invalid: { field: 'display_name', reason: 'display_name' } };
  }
  // Match Python's Unicode character count without changing the submitted password.
  const length = Array.from(password).length;
  if (length < 8 || length > 128 || !password.trim()) {
    return { invalid: { field: 'password', reason: 'newPassword' } };
  }
  if (password !== value('confirmPassword')) {
    return { invalid: { field: 'confirmPassword', reason: 'confirmPassword' } };
  }
  const input: RegisterInput = { username, email, password };
  if (displayName) input.display_name = displayName;
  return { mode, input };
}
