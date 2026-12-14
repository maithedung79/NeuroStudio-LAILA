import type { AuthClient, AuthMe, AuthSession } from './contracts';

export const scenarios = ['success', 'invalid', 'conflict', 'network', 'server', 'slow'] as const;
export type Scenario = typeof scenarios[number];

function failure(code: string, status: number, detail: string) {
  return Object.assign(new Error(detail), { code, status, detail });
}

export function createMockAuthClient(scenario: Scenario = 'success'): AuthClient {
  let current: AuthMe | null = null;

  async function authenticate(username: string, email: string, displayName = username): Promise<AuthSession> {
    await new Promise(resolve => setTimeout(resolve, scenario === 'slow' ? 3000 : 350));
    switch (scenario) {
      case 'invalid': throw failure('INVALID_CREDENTIALS', 401, 'Invalid credentials.');
      case 'conflict': throw failure('USER_ALREADY_EXISTS', 409, 'Account already exists.');
      case 'network': throw failure('NETWORK_ERROR', 0, 'Network unavailable.');
      case 'server': throw failure('HTTP_ERROR', 503, 'Service unavailable.');
    }
    const now = Math.floor(Date.now() / 1000);
    current = {
      user: { id: 'usr_demo', username, email, display_name: displayName, created_at: now },
      expires_at: now + 86400,
    };
    return { ...current, access_token: 'demo-only', token_type: 'bearer' };
  }

  return {
    login({ identifier }) {
      const username = identifier.split('@')[0];
      return authenticate(username, identifier.includes('@') ? identifier : username + '@example.com');
    },
    register({ username, email, display_name }) {
      return authenticate(username, email, display_name);
    },
    async me() {
      if (!current) throw failure('AUTH_REQUIRED', 401, 'Sign in first.');
      return current;
    },
    async logout() {
      current = null;
      return { logged_out: true };
    },
  };
}
