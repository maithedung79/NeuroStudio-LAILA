import { useCallback, useEffect, useRef, useState } from 'react';
import type { Dispatch, MutableRefObject, SetStateAction } from 'react';
import { WorkspaceError } from '../../auth/bootstrap/session';
import { useLocalDraft, validSplit } from '../../projects/LocalDraft';
import type { Project, SavedProjectRecord, TransformPreview, ValidationResult } from '../../types';
import { clone, langTxt } from '../components';
import type { Act, Api } from '../contracts';

interface UseWorkspaceAutosaveOptions {
  api: Api;
  act: Act;
  draftScopeKey: string | undefined;
  experimentDraftsDirty: boolean;
  setProjects: Dispatch<SetStateAction<SavedProjectRecord[]>>;
  setError: Dispatch<SetStateAction<string>>;
  setNotice: Dispatch<SetStateAction<string>>;
  setTransformPreview: Dispatch<SetStateAction<TransformPreview | null>>;
  setValidation: Dispatch<SetStateAction<ValidationResult | null>>;
  setValidationGeneration: Dispatch<SetStateAction<number>>;
  onError: (error: unknown) => void;
  onResetRun: () => void;
  onResetProfile: () => void;
  onOpenStudio: (initialLab: number) => void;
  onNavigateHome: () => void;
  refreshLibrary: () => Promise<void>;
  copyName: (name: string) => string;
  pendingTrainKeyRef: MutableRefObject<{ sig: string; key: string } | null>;
}

export function useWorkspaceAutosave({
  api,
  act,
  draftScopeKey,
  experimentDraftsDirty,
  setProjects,
  setError,
  setNotice,
  setTransformPreview,
  setValidation,
  setValidationGeneration,
  onError,
  onResetRun,
  onResetProfile,
  onOpenStudio,
  onNavigateHome,
  refreshLibrary,
  copyName,
  pendingTrainKeyRef,
}: UseWorkspaceAutosaveOptions) {
  const [record, setRecord] = useState<SavedProjectRecord | null>(null);
  const [draft, setDraft] = useState<Project | null>(null);
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);
  const [conflict, setConflict] = useState(false);

  const undo = useRef<Project[]>([]);
  const redo = useRef<Project[]>([]);
  const recordRef = useRef<SavedProjectRecord | null>(null);
  const draftRef = useRef<Project | null>(null);
  const savingRef = useRef<Promise<SavedProjectRecord> | null>(null);
  const saveFailedRef = useRef(false);

  const draftUnavailable = useLocalDraft(draftScopeKey, record, draft, dirty);

  const splitSum = draft ? Math.round((draft.data.train + draft.data.validation + draft.data.test) * 100) : 100;
  const splitInvalid = !!draft && !validSplit(draft.data);

  const open = useCallback(
    (entry: SavedProjectRecord, initialLab = 0) => {
      setConflict(false);
      saveFailedRef.current = false;
      setSaveFailed(false);
      setNotice('');
      onResetRun();
      recordRef.current = entry;
      const copy = clone(entry.project);
      draftRef.current = copy;
      setRecord(entry);
      setDraft(clone(entry.project));
      setDirty(false);
      undo.current = [];
      redo.current = [];
      onResetProfile();
      onOpenStudio(initialLab);
      setValidation(null);
      setValidationGeneration((g) => g + 1);
      setTransformPreview(null);
    },
    [onOpenStudio, onResetProfile, onResetRun, setNotice, setTransformPreview, setValidation, setValidationGeneration],
  );

  const edit = useCallback(
    (fn: (project: Project) => void) => {
      if (!draftRef.current) return;
      const next = clone(draftRef.current);
      fn(next);
      undo.current.push(clone(draftRef.current));
      if (undo.current.length > 80) undo.current.shift();
      redo.current = [];
      draftRef.current = next;
      setDraft(next);
      setDirty(true);
      setTransformPreview(null);
      pendingTrainKeyRef.current = null;
    },
    [pendingTrainKeyRef, setTransformPreview],
  );

  const history = useCallback(
    (back: boolean) => {
      const source = back ? undo.current : redo.current;
      const target = back ? redo.current : undo.current;
      if (!source.length || !draftRef.current) return;
      target.push(clone(draftRef.current));
      const next = source.pop();
      if (!next) return;
      draftRef.current = next;
      setDraft(next);
      setDirty(true);
      setTransformPreview(null);
      pendingTrainKeyRef.current = null;
    },
    [pendingTrainKeyRef, setTransformPreview],
  );

  const save = useCallback(async (): Promise<SavedProjectRecord | undefined> => {
    while (savingRef.current) await savingRef.current;
    const current = recordRef.current;
    if (!current || !draftRef.current) return undefined;
    const snapshot = clone(draftRef.current);
    if (JSON.stringify(current.project) === JSON.stringify(snapshot)) {
      setDirty(false);
      saveFailedRef.current = false;
      setSaveFailed(false);
      return current;
    }
    setSaving(true);
    const promise = api<SavedProjectRecord>('/projects/' + current.id, { revision: current.revision, project: snapshot }, 'PUT');
    savingRef.current = promise;
    try {
      const updated = await promise;
      if (saveFailedRef.current) setError('');
      saveFailedRef.current = false;
      setSaveFailed(false);
      recordRef.current = updated;
      setRecord(updated);
      setDirty(JSON.stringify(draftRef.current) !== JSON.stringify(snapshot));
      setProjects((prev) => [updated, ...prev.filter((x) => x.id !== updated.id)]);
      return updated;
    } catch (error) {
      if (error instanceof WorkspaceError && (error.status === 409 || error.status === 404)) setConflict(true);
      saveFailedRef.current = true;
      setSaveFailed(true);
      onError(error);
      throw error;
    } finally {
      savingRef.current = null;
      setSaving(false);
    }
  }, [api, onError, setError, setProjects]);

  useEffect(() => {
    if (!dirty || conflict || splitInvalid) return;
    const id = setTimeout(() => {
      save().catch(() => {});
    }, 800);
    return () => clearTimeout(id);
  }, [draft, dirty, conflict, splitInvalid]);

  useEffect(() => {
    const before = (e: BeforeUnloadEvent) => {
      if (dirty || experimentDraftsDirty) {
        e.preventDefault();
        e.returnValue = '';
      }
    };
    window.addEventListener('beforeunload', before);
    return () => window.removeEventListener('beforeunload', before);
  }, [dirty, experimentDraftsDirty]);

  const addAndOpen = useCallback(
    (entry: SavedProjectRecord) => {
      setProjects((previous) => [entry, ...previous.filter((p) => p.id !== entry.id)]);
      open(entry);
    },
    [open, setProjects],
  );

  const finishCopy = useCallback(
    (entry: SavedProjectRecord, unchanged: boolean) => {
      if (unchanged) return addAndOpen(entry);
      setProjects((previous) => [entry, ...previous.filter((p) => p.id !== entry.id)]);
      setNotice(langTxt('Đã tạo bản sao. Các chỉnh sửa mới hơn vẫn ở bản nháp đang mở.', 'Copy created. Your newer edits are still in the open draft.'));
    },
    [addAndOpen, setNotice, setProjects],
  );

  const saveBeforeOpening = useCallback(async () => {
    const leaving = draftRef.current;
    const current = await save();
    if (draftRef.current !== leaving) {
      throw Error(langTxt('Bản nháp vừa thay đổi. Hãy thử lại.', 'Draft changed. Please try again.'));
    }
    return current;
  }, [save]);

  const recoverDraft = useCallback(
    (asCopy: boolean) =>
      act(async () => {
        const currentDraft = draftRef.current;
        const source = recordRef.current;
        if (!currentDraft || !source) return;
        const unchanged = () => draftRef.current === currentDraft && recordRef.current === source;
        const keepEdits = () =>
          setNotice(langTxt('Bản nháp vừa thay đổi nên chưa tải lại dự án.', 'The draft changed, so the project was not reloaded.'));
        if (asCopy) {
          const entry = await api<SavedProjectRecord>('/projects', { ...currentDraft, name: copyName(currentDraft.name) });
          finishCopy(entry, unchanged());
          await refreshLibrary();
          return;
        }
        try {
          const entry = await api<SavedProjectRecord>('/projects/' + source.id);
          if (!unchanged()) return keepEdits();
          addAndOpen(entry);
        } catch (error) {
          if (error instanceof WorkspaceError && error.status === 404) {
            if (!unchanged()) return keepEdits();
            setConflict(false);
            setSaveFailed(false);
            setDirty(false);
            recordRef.current = null;
            draftRef.current = null;
            setRecord(null);
            setDraft(null);
            await refreshLibrary();
            onNavigateHome();
            setNotice(
              langTxt(
                'Dự án gốc đã nằm trong thùng rác. Bạn có thể khôi phục từ Thùng rác ở trang Dự án.',
                'The original project is in Trash. You can restore it from Trash on My projects.',
              ),
            );
            return;
          }
          throw error;
        }
        await refreshLibrary();
      }),
    [act, addAndOpen, api, copyName, finishCopy, onNavigateHome, refreshLibrary, setNotice],
  );

  const clearOpenProject = useCallback(() => {
    recordRef.current = null;
    draftRef.current = null;
    setRecord(null);
    setDraft(null);
    setDirty(false);
  }, []);

  return {
    record,
    draft,
    saving,
    dirty,
    saveFailed,
    conflict,
    draftUnavailable,
    splitSum,
    splitInvalid,
    undo,
    redo,
    recordRef,
    draftRef,
    open,
    edit,
    history,
    save,
    addAndOpen,
    finishCopy,
    saveBeforeOpening,
    recoverDraft,
    clearOpenProject,
  };
}
