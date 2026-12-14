import assert from 'node:assert/strict';
import test from 'node:test';
import { AUTH_COPY, authErrorMessage } from './copy.ts';
import { createMockAuthClient } from './mockClient.ts';
import { readAuthInput } from './validation.ts';

const password = '  Sample  ';
const credentials = {
  username: '  review.user ', email: ' A+tag@Example.ORG ', password, confirmPassword: password,
};

function read(values, mode = 'register') {
  const data = new FormData();
  for (const [name, value] of Object.entries(values)) data.set(name, value);
  return readAuthInput(mode, data);
}

function registration(overrides) {
  return read({ ...credentials, ...overrides });
}

test('login sends only identifier and the original password', () => {
  assert.deepEqual(read({ identifier: '  demo ', password, extra: 'ignore' }, 'login'), {
    mode: 'login', input: { identifier: 'demo', password },
  });
  assert.equal(read({ identifier: ' ', password }, 'login').invalid.field, 'identifier');
  assert.equal(read({ identifier: 'demo', password: '' }, 'login').invalid.field, 'password');
});

test('registration normalizes identifiers and omits confirmation and blank display names', () => {
  const input = { username: 'review.user', email: 'a+tag@example.org', password };
  assert.deepEqual(registration({ display_name: '  ' }).input, input);
  assert.deepEqual(registration({ display_name: '  Hoàng Anh  ' }).input, {
    ...input, display_name: 'Hoàng Anh',
  });
});

test('username accepts dots and the inclusive 3–32 range', () => {
  for (const username of ['a.b', 'A-Z_90', 'b'.repeat(32)]) {
    assert.equal(registration({ username }).input.username, username);
  }
  for (const username of ['ab', 'x'.repeat(33), 'a@b', 'a b']) {
    assert.equal(registration({ username }).invalid.field, 'username');
  }
});

test('email rejects malformed addresses and lengths over 254', () => {
  const label = 'b'.repeat(62);
  const email = 'a'.repeat(61) + '@' + [label, label, label, 'org'].join('.');
  assert.equal(email.length, 254);
  assert.equal(registration({ email }).input.email, email);
  for (const invalid of ['a@', '@a.b', 'a@b..c', 'a b@c.org', 'a@@b.com', 'x@-a.com', 'b' + email]) {
    assert.equal(registration({ email: invalid }).invalid.field, 'email');
  }
});

test('display name, password length and password confirmation follow the API', () => {
  const display_name = '🪴'.repeat(80);
  assert.equal(registration({ display_name }).input.display_name, display_name);
  assert.equal(registration({ display_name: display_name + 'x' }).invalid.field, 'display_name');
  for (const value of ['12345678', 'a'.repeat(128), '✨'.repeat(8)]) {
    assert.equal(registration({ password: value, confirmPassword: value }).input.password, value);
  }
  for (const value of [' '.repeat(8), 'x'.repeat(7), 'x'.repeat(129), '🪴'.repeat(7)]) {
    assert.equal(registration({ password: value, confirmPassword: value }).invalid.field, 'password');
  }
  assert.equal(registration({ confirmPassword: password.trim() }).invalid.field, 'confirmPassword');
});

test('client errors localize by code, with detail or translated fallback for unknown failures', () => {
  for (const locale of ['vi', 'en']) {
    const copy = AUTH_COPY[locale];
    for (const [code, message] of Object.entries(copy.errors)) {
      assert.equal(authErrorMessage({ code, detail: 'other' }, locale), message);
      assert.equal(authErrorMessage(Object.assign(new Error('other'), { code }), locale), message);
    }
    assert.equal(authErrorMessage({ code: 'CUSTOM', detail: 'Notice' }, locale), 'Notice');
    assert.equal(authErrorMessage(null, locale), copy.fallback);
  }
});

test('demo creates a complete session, supports me and clears it on logout', async () => {
  const client = createMockAuthClient();
  const session = await client.register(registration({ display_name: 'Demo' }).input);
  assert.equal(session.token_type, 'bearer');
  assert.ok(session.access_token);
  assert.equal(session.user.display_name, 'Demo');
  assert.ok(session.expires_at > session.user.created_at);
  assert.deepEqual(await client.me(), { user: session.user, expires_at: session.expires_at });
  assert.deepEqual(await client.logout(), { logged_out: true });
  await assert.rejects(client.me(), { code: 'AUTH_REQUIRED', status: 401 });
});

test('demo rejects with code, detail and status for each failure scenario', async () => {
  await Promise.all([
    ['invalid', 'INVALID_CREDENTIALS', 401], ['conflict', 'USER_ALREADY_EXISTS', 409],
    ['network', 'NETWORK_ERROR', 0], ['server', 'HTTP_ERROR', 503],
  ].map(async ([scenario, code, status]) => {
    const client = createMockAuthClient(scenario);
    const request = scenario === 'conflict'
      ? client.register(registration({}).input)
      : client.login({ identifier: 'demo', password });
    await assert.rejects(request, error =>
      error instanceof Error && error.code === code && error.status === status && !!error.detail);
  }));
});
