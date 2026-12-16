export const LOCAL_DRAFT_PREFIX = 'laila:personal-draft:v1:';
export const ACCOUNT_DRAFT_PREFIX = 'laila:account-draft:v1:';

type DraftSession = { user: { id: string }; expires_at: number };

export type DraftScope =
  | { kind: 'local'; folder: string }
  | { kind: 'account'; session: DraftSession };

export type DraftProjectData = {
  dataset_id: string;
  train: number;
  validation: number;
  test: number;
};

export type DraftProject = {
  name: string;
  backend: string;
  task: string;
  data: DraftProjectData;
  graphs: { kind: string; nodes: { type: string }[] }[];
};

export type StoredDraft<P extends DraftProject = DraftProject> = {
  id: string;
  revision: number;
  project: P;
  edited: number;
};

export type StorageLike = Pick<
  Storage,
  'length' | 'key' | 'getItem' | 'setItem' | 'removeItem'
>;

const partitions = ['train', 'validation', 'test'] as const;

export function validSplit(data: DraftProjectData): boolean {
  return (
    partitions.every(key => data[key] > 0 && data[key] < 1) &&
    Math.abs(data.train + data.validation + data.test - 1) <= 1e-6
  );
}

export function defaultSessionStorage(): StorageLike | null {
  try {
    return globalThis.sessionStorage ?? null;
  } catch {
    return null;
  }
}

export function draftStorageKey(scope: DraftScope): string {
  return scope.kind === 'local'
    ? LOCAL_DRAFT_PREFIX + scope.folder
    : ACCOUNT_DRAFT_PREFIX + scope.session.user.id + ':' + scope.session.expires_at;
}

export function clearDraft(
  storageKey: string,
  storage: StorageLike | null = defaultSessionStorage(),
): void {
  try {
    storage?.removeItem(storageKey);
  } catch {
    // Browsers may disable storage. Saving to SQLite remains available.
  }
}

export function saveDraft<P extends DraftProject>(
  storageKey: string,
  item: StoredDraft<P>,
  storage: StorageLike | null = defaultSessionStorage(),
): boolean {
  if (!storage) return false;
  try {
    storage.setItem(storageKey, JSON.stringify(item));
    return true;
  } catch {
    clearDraft(storageKey, storage);
    return false;
  }
}

export function readDraft<P extends DraftProject>(
  storageKey: string,
  projects: { id: string; project: P }[],
  storage: StorageLike | null = defaultSessionStorage(),
): StoredDraft<P> | null {
  if (!storage) return null;
  try {
    const raw = storage.getItem(storageKey);
    if (!raw) return null;
    const item = JSON.parse(raw) as StoredDraft<P>;
    if (
      typeof item.id !== 'string' ||
      !Number.isSafeInteger(item.revision) ||
      item.revision < 1 ||
      !Number.isFinite(item.edited) ||
      typeof item.project?.name !== 'string' ||
      !item.project.data ||
      !Array.isArray(item.project.graphs)
    ) {
      return null;
    }
    const current = projects.find(p => p.id === item.id);
    if (JSON.stringify(current?.project) === JSON.stringify(item.project)) {
      clearDraft(storageKey, storage);
      return null;
    }
    return item;
  } catch {
    return null;
  }
}

function removeMatchingKeys(
  storage: StorageLike | null,
  predicate: (key: string) => boolean,
): void {
  if (!storage) return;
  try {
    const matches: string[] = [];
    for (let i = 0; i < storage.length; i++) {
      const key = storage.key(i);
      if (key && predicate(key)) matches.push(key);
    }
    for (const key of matches) storage.removeItem(key);
  } catch {
    // Storage access may be denied in sandboxed contexts.
  }
}

export function clearAccountDrafts(
  storage: StorageLike | null = defaultSessionStorage(),
): void {
  removeMatchingKeys(storage, key => key.startsWith(ACCOUNT_DRAFT_PREFIX));
}

export function clearOtherAccountDrafts(
  storage: StorageLike | null,
  session: DraftSession,
): void {
  const keep = draftStorageKey({ kind: 'account', session });
  removeMatchingKeys(
    storage,
    key => key.startsWith(ACCOUNT_DRAFT_PREFIX) && key !== keep,
  );
}

/** A reload may start offline. Expire stored drafts even before /auth/me can respond. */
export function pruneExpiredAccountDrafts(
  storage: StorageLike | null = defaultSessionStorage(),
  now = Date.now(),
): number | undefined {
  let next: number | undefined;
  removeMatchingKeys(storage, key => {
    if (!key.startsWith(ACCOUNT_DRAFT_PREFIX)) return false;
    const suffix = key.slice(ACCOUNT_DRAFT_PREFIX.length);
    const separator = suffix.lastIndexOf(':');
    // Old, account-only keys cannot be attributed to an active login.
    if (separator < 1) return true;
    const deadline = Number(suffix.slice(separator + 1)) * 1000;
    if (!Number.isFinite(deadline) || deadline <= now) return true;
    next = next === undefined ? deadline : Math.min(next, deadline);
    return false;
  });
  return next;
}
