import { bootstrap, confirmSession, emailLink, emailRequest, workspaceApi, WorkspaceError } from './session.js';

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

test('only an account rejection ends a draft session, not a bootstrap or CSRF refresh', async () => {
  const { fetchImpl } = setup(
    Response.json(first), Response.json(me),
    Response.json({ code: 'CSRF_REJECTED' }, { status: 403 }),
    Response.json({ code: 'SESSION_REQUIRED' }, { status: 401 }),
    Response.json({ code: 'TOKEN_EXPIRED' }, { status: 401 }),
    Response.json({ code: 'ACCOUNT_CHANGED' }, { status: 401 }),
  );
  const browser = await bootstrap(fetchImpl);
  const ended: boolean[] = [];
  const api = workspaceApi(browser, fetchImpl, new AbortController().signal, value => ended.push(value));
  for (const status of [403, 401, 401, 401]) await assert.rejects(api('/projects'), { status });
  assert.deepEqual(ended, [false, false, true, true]);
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
  const zip = await api<Blob>('/account/export');
  assert.equal(await zip.text(), 'zip');
  const form = new FormData();
  form.set('file', zip);
  await api('/account/import', form);
  assert.equal(calls[4].init?.body, form);
  assert.equal(new Headers(calls[4].init?.headers).has('Content-Type'), false);
});

test('email verification is optional and false survives client normalization', async () => {
  const {fetchImpl} = setup(Response.json({...first,email_enabled:true}),Response.json({...me,user:{...user,email_verified:false}}));
  const session = await bootstrap(fetchImpl);
  assert.equal(session.emailEnabled,true);
  assert.equal(session.current?.user.email_verified,false);
});

test('mail links only accept a single well-formed fragment for a known action', () => {
  const token = 'b'.repeat(43);
  for(const purpose of ['reset','verify','change'])
    assert.deepEqual(emailLink('#'+purpose+'='+token),{purpose,token});
  for(const hash of ['#unknown='+token, '?reset='+token, '#reset=short', '#change='+token+'&a=2', '#verify='+token+'/'])
    assert.equal(emailLink(hash),null);
});

test('email requests carry CSRF and account context and keep the token out of the URL', async () => {
  const {fetchImpl,calls} = setup(Response.json({...first,email_enabled:true}),Response.json(me),Response.json({completed:true}));
  const session = await bootstrap(fetchImpl);
  const token = 'k'.repeat(43);
  await emailRequest(session,fetchImpl,'verify-email',{token,password:'synthetic'},new AbortController().signal);
  const call = calls[2];
  assert.equal(call.url,'/api/v1/auth/verify-email');
  assert.equal(call.init?.method,'POST');
  assert.equal(call.init?.redirect,'error');
  assert.equal(new Headers(call.init?.headers).get('X-NeuroStudio'),session.csrf);
  assert.equal(new Headers(call.init?.headers).get('X-Neuro-Account'),user.id);
  assert.deepEqual(JSON.parse(String(call.init?.body)),{token,password:'synthetic'});
});

test('mail requests stay disabled without a configured server', async () => {
  const {fetchImpl,calls} = setup(Response.json(publicSession));
  const browser = await bootstrap(fetchImpl);
  await assert.rejects(emailRequest(browser,fetchImpl,'forgot-password',{},new AbortController().signal),/EMAIL_DISABLED/);
  assert.equal(calls.length,1);
});

test('changing runs cancels only the old history request, leaving session cancellation intact', async () => {
  const { calls, fetchImpl } = setup(Response.json({ ...first, accounts: false }), Response.json([]), Response.json([]));
  const browser = await bootstrap(fetchImpl);
  const session = new AbortController();
  const api = workspaceApi(browser, fetchImpl, session.signal, assert.fail);
  const old = new AbortController();
  const next = new AbortController();
  const requests = [
    api('/runs/a/events', undefined, 'GET', old.signal),
    api('/runs/b/events', undefined, 'GET', next.signal),
  ];
  old.abort();
  assert.equal(calls[1].init?.signal?.aborted, true);
  assert.equal(calls[2].init?.signal?.aborted, false);
  session.abort();
  assert.equal(calls[2].init?.signal?.aborted, true);
  await Promise.all(requests);
});
