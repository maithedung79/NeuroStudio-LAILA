import type { AuthClient, AuthSession } from '../client/types';
export type { AuthClient, AuthMe, AuthSession, AuthUser, LoginInput, RegisterInput } from '../client/types';

export type AuthMode = 'login' | 'register';
export type Locale = 'vi' | 'en';

export interface AuthPanelProps {
  client: AuthClient;
  locale: Locale;
  onAuthenticated?: (session: AuthSession) => void | Promise<void>;
  initialMode?: AuthMode;
  onModeChange?: (mode: AuthMode) => void;
}
