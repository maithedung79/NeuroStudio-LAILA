import { bootstrap, confirmSession, workspaceApi, WorkspaceError } from './session.js';

// Keep the browser build independent of Node typings, as in client/http.test.ts.
const loadTest: string = 'node:test';
const loadAssert: string = 'node:assert/strict';
const { test } = await import(loadTest);
const { default: assert } = await import(loadAssert);

const user = { id: 'a', username: 'alice', display_name: 'Alice', email: 'a@example.org', created_at: 1 };
const me = { user, expires_at: 1234 };
const first = { accounts: true, token: 'browser-csrf' };
const publicSession = { ...first, has_account_cookie: false };

function setup(...responses: Response[]) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const fetchImpl: typeof fetch = async (url, init) => {
    calls.push({ url: String(url), init });
    const response = responses.shift();
    if (!response) throw new Error('Unexpected request');
    return response;
  };
  return { calls, fetchImpl };
}

test('legacy mode never requests /auth/me and still sends the local CSRF header', async () => {
  const { calls, fetchImpl } = setup(Response.json({ ...first, accounts: false }), Response.json({ saved: true }));
  const browser = await bootstrap(fetchImpl);
  assert.equal(browser.current, null);
  const api = workspaceApi(browser, fetchImpl, new AbortController().signal, assert.fail);
  await api('/projects', {});
  assert.deepEqual(
    calls.map((c) => c.url),
    ['/api/v1/session', '/api/v1/projects'],
  );
  const headers = new Headers(calls[1].init?.headers);
  assert.equal(headers.get('X-NeuroStudio'), first.token);
  assert.equal(headers.has('X-Neuro-Account'), false);
});

test('registration passes the bootstrap client to the form flow and requires a matching cookie', async () => {
  const { calls, fetchImpl } = setup(
    Response.json(publicSession),
    Response.json({ ...me, access_token: 'example', token_type: 'bearer' }, { status: 201 }),
    Response.json(me),
    Response.json({ logged_out: true }),
  );
  const browser = await bootstrap(fetchImpl);
  assert.equal(calls.length, 1);
  assert.throws(
    () => workspaceApi(browser, fetchImpl, new AbortController().signal, assert.fail),
    /AUTH_REQUIRED/,
  );
  const result = await browser.client.register({
    username: user.username,
    email: user.email,
    password: 'test-only',
    display_name: user.display_name,
  });
  assert.equal(browser.current, null);
  assert.deepEqual(await confirmSession(browser, result.user.id), me);
  assert.equal('access_token' in (browser.current ?? {}), false);
  await browser.client.logout();
  assert.deepEqual(
    calls.map((c) => c.url),
    ['/api/v1/session', '/api/v1/auth/register', '/api/v1/auth/me', '/api/v1/auth/logout'],
  );
  assert.equal(new Headers(calls[1].init?.headers).get('X-NeuroStudio'), first.token);
  assert.equal(new Headers(calls[3].init?.headers).get('X-Neuro-Account'), user.id);
  assert.ok(calls.every((c) => c.init?.credentials === 'same-origin'));
});

test('a different account in the confirmation response cannot open the original workspace', async () => {
  const { fetchImpl } = setup(Response.json(publicSession), Response.json(me));
  const browser = await bootstrap(fetchImpl);
  await assert.rejects(confirmSession(browser, 'b'), /ACCOUNT_CHANGED/);
  assert.equal(browser.current, null);
});

test('expired sessions return to sign-in, other bootstrap failures remain retryable', async () => {
  const expired = setup(Response.json(first), Response.json({ code: 'TOKEN_EXPIRED' }, { status: 401 }));
  const browser = await bootstrap(expired.fetchImpl);
  assert.equal(browser.current, null);
  assert.equal(browser.expired, true);
  await assert.rejects(bootstrap(setup(Response.json({ accounts: true })).fetchImpl), /INVALID_BOOTSTRAP/);
  const failed = setup(Response.json(first), new Response(null, { status: 503 }));
  await assert.rejects(bootstrap(failed.fetchImpl), { status: 503 });
});

test('workspace binds the original identity, signals invalidation once, and never replays stale writes', async () => {
  const { fetchImpl, calls } = setup(
    Response.json(first),
    Response.json(me),
    Response.json({ code: 'ACCOUNT_CHANGED' }, { status: 401 }),
  );
  const browser = await bootstrap(fetchImpl);
  const controller = new AbortController();
  let invalidations = 0;
  const api = workspaceApi(browser, fetchImpl, controller.signal, () => invalidations++);
  browser.current = { ...me, user: { ...user, id: 'b' } };
  await assert.rejects(
    api('/projects/1', { revision: 1 }, 'PUT'),
    (error: unknown) =>
      error instanceof WorkspaceError && error.code === 'ACCOUNT_CHANGED' && error.status === 401,
  );
  assert.equal(invalidations, 1);
  assert.equal(calls.length, 3);
  const last = calls[2].init;
  assert.equal(last?.signal, controller.signal);
  const headers = new Headers(last?.headers);
  assert.equal(headers.get('X-Neuro-Account'), user.id);
  assert.equal(headers.get('X-NeuroStudio'), first.token);
});

test('conflicts keep the session, downloads return a Blob and multipart bodies retain their boundary', async () => {
  const { fetchImpl, calls } = setup(
    Response.json(first),
    Response.json(me),
    Response.json({ code: 'REVISION_CONFLICT' }, { status: 409 }),
    new Response('zip', { headers: { 'Content-Type': 'application/zip' } }),
    Response.json({ created: 1 }),
  );
  const browser = await bootstrap(fetchImpl);
  const api = workspaceApi(browser, fetchImpl, new AbortController().signal, assert.fail);
  await assert.rejects(api('/projects/1', { revision: 1 }, 'PUT'), { status: 409 });
  const zip = await api('/account/export');
  assert.equal(await zip.text(), 'zip');
  const form = new FormData();
  form.set('file', zip);
  await api('/account/import', form);
  assert.equal(calls[4].init?.body, form);
  assert.equal(new Headers(calls[4].init?.headers).has('Content-Type'), false);
});
