import {
  clearAccountDrafts,
  clearDraft,
  clearOtherAccountDrafts,
  draftStorageKey,
  readDraft,
  saveDraft,
  validSplit,
} from './draftStorage.js';
import type { DraftProject, StorageLike } from './draftStorage.js';

const loadTest: string = 'node:test';
const loadAssert: string = 'node:assert/strict';
const { test } = await import(loadTest);
const { default: assert } = await import(loadAssert);

function memoryStorage(): StorageLike {
  const map = new Map<string, string>();
  return {
    get length() {
      return map.size;
    },
    key(index: number) {
      return Array.from(map.keys())[index] ?? null;
    },
    getItem(key: string) {
      return map.get(key) ?? null;
    },
    setItem(key: string, value: string) {
      map.set(key, String(value));
    },
    removeItem(key: string) {
      map.delete(key);
    },
  };
}

function sampleProject(name = 'Iris Demo'): DraftProject {
  return {
    name,
    backend: 'sklearn',
    task: 'classification',
    data: { dataset_id: 'iris', train: 0.7, validation: 0.15, test: 0.15 },
    graphs: [{ kind: 'model', nodes: [{ type: 'LogisticRegression' }] }],
  };
}

test('draftStorageKey separates local folders and user accounts cleanly', () => {
  const localKey = draftStorageKey({ kind: 'local', folder: '/tmp/ws' });
  const aliceKey = draftStorageKey({ kind: 'account', userId: 'usr_alice' });
  const bobKey = draftStorageKey({ kind: 'account', userId: 'usr_bob' });
  assert.equal(localKey, 'laila:personal-draft:v1:/tmp/ws');
  assert.equal(aliceKey, 'laila:account-draft:v1:usr_alice');
  assert.notEqual(aliceKey, bobKey);
  assert.notEqual(aliceKey, localKey);
});

test('account drafts are isolated per user and cleared on logout or user switch without erasing local drafts', () => {
  const storage = memoryStorage();
  const localKey = draftStorageKey({ kind: 'local', folder: '/home/user/ws' });
  const aliceKey = draftStorageKey({ kind: 'account', userId: 'usr_alice' });
  const bobKey = draftStorageKey({ kind: 'account', userId: 'usr_bob' });

  const localDraft = { id: 'p_local', revision: 1, project: sampleProject('Local unsaved'), edited: 100 };
  const aliceDraft = { id: 'p_alice', revision: 2, project: sampleProject('Alice unsaved'), edited: 200 };
  const bobDraft = { id: 'p_bob', revision: 3, project: sampleProject('Bob unsaved'), edited: 300 };

  assert.equal(saveDraft(localKey, localDraft, storage), true);
  assert.equal(saveDraft(aliceKey, aliceDraft, storage), true);
  assert.equal(saveDraft(bobKey, bobDraft, storage), true);

  // Alice only sees Alice's draft; Bob's view does not see Alice's key even on the same storage
  assert.equal(readDraft(aliceKey, [], storage)?.project.name, 'Alice unsaved');
  assert.equal(readDraft(bobKey, [], storage)?.project.name, 'Bob unsaved');

  // Switching active account to Bob discards Alice's stale account draft while preserving Bob and local
  clearOtherAccountDrafts(storage, 'usr_bob');
  assert.equal(storage.getItem(aliceKey), null);
  assert.equal(readDraft(bobKey, [], storage)?.project.name, 'Bob unsaved');
  assert.equal(readDraft(localKey, [], storage)?.project.name, 'Local unsaved');

  // Full logout/session end removes all account drafts but preserves local folder drafts
  clearAccountDrafts(storage);
  assert.equal(storage.getItem(bobKey), null);
  assert.equal(readDraft(localKey, [], storage)?.project.name, 'Local unsaved');
});

test('readDraft validates payload, removes no-op drafts and tolerates quota errors', () => {
  const storage = memoryStorage();
  const aliceKey = draftStorageKey({ kind: 'account', userId: 'usr_alice' });
  const saved = sampleProject('Saved');
  assert.equal(saveDraft(aliceKey, { id: 'p1', revision: 1, project: saved, edited: 500 }, storage), true);
  // Matches server copy -> returns null and clears entry
  assert.equal(readDraft(aliceKey, [{ id: 'p1', project: saved }], storage), null);
  assert.equal(storage.getItem(aliceKey), null);

  // Corrupted JSON is safely ignored
  storage.setItem(aliceKey, '{broken');
  assert.equal(readDraft(aliceKey, [], storage), null);
  clearDraft(aliceKey, storage);

  // Storage throwing on setItem clears partial entry and returns false
  const failingStorage: StorageLike = {
    ...storage,
    setItem() {
      throw new Error('QuotaExceededError');
    },
  };
  failingStorage.removeItem = (k) => storage.removeItem(k);
  storage.setItem(aliceKey, 'stale');
  assert.equal(saveDraft(aliceKey, { id: 'p1', revision: 1, project: saved, edited: 1 }, failingStorage), false);
  assert.equal(storage.getItem(aliceKey), null);
});

test('validSplit enforces strictly positive fractions summing to 1', () => {
  assert.equal(validSplit({ dataset_id: 'iris', train: 0.7, validation: 0.15, test: 0.15 }), true);
  assert.equal(validSplit({ dataset_id: 'iris', train: 0.0, validation: 0.5, test: 0.5 }), false);
  assert.equal(validSplit({ dataset_id: 'iris', train: 0.7, validation: 0.2, test: 0.2 }), false);
});
