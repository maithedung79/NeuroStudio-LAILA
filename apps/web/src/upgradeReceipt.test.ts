const testModule = 'node:test' as string;
const assertModule = 'node:assert/strict' as string;
const cryptoModule = 'node:crypto' as string;
const {test} = await import(testModule);
const {default: assert} = await import(assertModule);
const {createHash} = await import(cryptoModule);
import {compareUpgradeReceipt, parseUpgradeReceipt, receiptLimit, upgradeGuide, workspacePathDigest} from './upgradeReceipt.js';
const receipt = {schema_version: 1, operation_id: 'a'.repeat(32), status: 'verified',
  previous_build_id: '0.0.1b1+aaaaaaaaaaaa', build_id: '0.0.1b1+bbbbbbbbbbbb', profile: 'tabular',
  engine_ready: true, workspace_digest: 'c'.repeat(64), backup_sha256: 'd'.repeat(64), release_sequence: 2};
test('compares full Build IDs, profiles and workspace identifiers', () => {
  const parsed = parseUpgradeReceipt(JSON.stringify(receipt));
  assert.deepEqual(compareUpgradeReceipt(parsed, {buildId: receipt.previous_build_id, profile: 'cpu', workspaceDigest: 'e'.repeat(64)}),
    {build: 'different', profile: 'different', workspace: 'different'});
  assert.deepEqual(compareUpgradeReceipt(parsed, {buildId: receipt.build_id, profile: 'tabular', workspaceDigest: receipt.workspace_digest}),
    {build: 'match', profile: 'match', workspace: 'match'});
  assert.deepEqual(compareUpgradeReceipt(parsed, {}), {build: 'unknown', profile: 'unknown', workspace: 'unknown'});
});
test('rejects unknown schemas, HTML, private fields and invalid or missing metadata', () => {
  for (const value of [null, [], '<script>alert(1)</script>', {...receipt, schema_version: 2},
    {...receipt, token: 'private'}, {...receipt, build_id: '<img src=x>'}, {...receipt, profile: 'unknown'},
    {...receipt, profile: ['tabular']}, {...receipt, profile: {value: 'tabular'}},
    {...receipt, workspace_digest: null}, {...receipt, release_sequence: true}, {...receipt, release_sequence: 0},
    {...receipt, release_sequence: Number.MAX_SAFE_INTEGER + 1}, {...receipt, engine_ready: false},
    {...receipt, previous_build_id: undefined}]) assert.throws(() => parseUpgradeReceipt(JSON.stringify(value)));
  assert.throws(() => parseUpgradeReceipt(' '.repeat(receiptLimit + 1)));
  assert.throws(() => parseUpgradeReceipt('é'.repeat(receiptLimit / 2 + 1)));
});
test('Unicode workspace identifiers match Python UTF-8 SHA-256', async () => {
  const path = 'D:\\Kho sao chép có dấu';
  assert.equal(await workspacePathDigest(path), createHash('sha256').update(path, 'utf8').digest('hex'));
});
test('offline instructions preserve the old app/workspace pair and use fixed placeholders', () => {
  for (const en of [false, true]) {
    const guide = upgradeGuide(en);
    for (const value of ['CAN_DIEN', '--confirm', 'upgrade status', 'upgrade rollback', 'OFFLINE_UPGRADE',
      en ? 'OLD APP + OLD WORKSPACE' : 'ỨNG DỤNG CŨ + KHO CŨ']) assert.ok(guide.includes(value));
    const commands = guide.split('\n').filter(line => line.startsWith('& ') || line.startsWith('"/CAN_DIEN/'));
    assert.equal(commands.length, 6);
    assert.ok(commands.every(line => line.includes('offline_bootstrap.py" --maintenance upgrade') && line.includes(' -I -B ')));
  }
});
