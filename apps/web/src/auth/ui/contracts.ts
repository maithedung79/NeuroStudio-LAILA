// Structural copy of the T2 client contract. The UI needs no HTTP implementation.
export type AuthUser = {
  id: string;
  username: string;
  email: string;
  display_name: string;
  created_at: number;
};

export type AuthMe = { user: AuthUser; expires_at: number };
export type AuthSession = AuthMe & { access_token: string; token_type: 'bearer' };
export type LoginInput = { identifier: string; password: string };
export type RegisterInput = {
  username: string;
  email: string;
  password: string;
  display_name?: string;
};

export interface AuthClient {
  login(input: LoginInput): Promise<AuthSession>;
  register(input: RegisterInput): Promise<AuthSession>;
  me(): Promise<AuthMe>;
  logout(): Promise<{ logged_out: true }>;
}

export type AuthMode = 'login' | 'register';
export type Locale = 'vi' | 'en';

export interface AuthPanelProps {
  client: AuthClient;
  locale: Locale;
  onAuthenticated?: (session: AuthSession) => void;
  initialMode?: AuthMode;
  onModeChange?: (mode: AuthMode) => void;
}
