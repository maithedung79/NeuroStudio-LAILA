import { useCallback, useRef, useState } from 'react';
import type { Dispatch, MutableRefObject, SetStateAction } from 'react';
import { t } from '../../i18n';
import type {
  DatasetDescriptor,
  DatasetProfile,
  ImportResult,
  PendingImport,
  Project,
  RunDetail,
  RunSummary,
  SavedProjectRecord,
  TaskKind,
  TemplateMap,
} from '../../types';
import { clone, effectiveInputMode, formatWorkspaceError, langTxt, storageErrorMessage } from '../components';
import type { Api } from '../contracts';

interface UseDatasetImportsOptions {
  api: Api;
  pageRef: MutableRefObject<string>;
  navigationRef: MutableRefObject<number>;
  recordRef: MutableRefObject<SavedProjectRecord | null>;
  draftRef: MutableRefObject<Project | null>;
  templatesRef: MutableRefObject<TemplateMap>;
  seenRef: MutableRefObject<Set<string>>;
  save: () => Promise<SavedProjectRecord | undefined>;
  edit: (fn: (project: Project) => void) => void;
  addAndOpen: (entry: SavedProjectRecord) => void;
  setProjects: Dispatch<SetStateAction<SavedProjectRecord[]>>;
  setTemplates: Dispatch<SetStateAction<TemplateMap>>;
  setJobs: Dispatch<SetStateAction<RunSummary[]>>;
  setProfile: Dispatch<SetStateAction<DatasetProfile | null>>;
  setBusy: Dispatch<SetStateAction<boolean>>;
  setError: Dispatch<SetStateAction<string>>;
  setNotice: Dispatch<SetStateAction<string>>;
  openStudioDataLab: () => void;
  onReconnectCandidate: (projectId: string, datasetId: string) => void;
}

export function useDatasetImports({
  api,
  pageRef,
  navigationRef,
  recordRef,
  draftRef,
  templatesRef,
  seenRef,
  save,
  edit,
  addAndOpen,
  setProjects,
  setTemplates,
  setJobs,
  setProfile,
  setBusy,
  setError,
  setNotice,
  openStudioDataLab,
  onReconnectCandidate,
}: UseDatasetImportsOptions) {
  const importReads = useRef(new Map<string, number>());
  const [pausedImports, setPausedImports] = useState<string[]>([]);
  const importContext = useRef(new Map<string, { page: number; draft: Project | null }>());
  const pendingImports = useRef<Record<string, PendingImport>>({});
  const activeHomeImport = useRef<string | null>(null);
  const importSubmitting = useRef(false);
  const [importing, setImporting] = useState(false);

  const importErrorMessage = useCallback((error: unknown): string => {
    const base = formatWorkspaceError(error);
    const hint = langTxt(
      'Không có thay đổi dự án nào được lưu. Kiểm tra hoặc sửa tệp rồi thử nhập lại.',
      'No project changes were saved. Check or fix the file and try importing again.',
    );
    return base.includes(hint) ? base : `${base} ${hint}`;
  }, []);

  const buildImportedProject = useCallback(
    (image: boolean, task: TaskKind, data: DatasetDescriptor, preview?: DatasetProfile | null, preferredTarget?: string): Project => {
      const sourceTemplates = templatesRef.current;
      const template = sourceTemplates[image ? 'cifar10' : task === 'regression' ? 'regression' : 'iris'];
      if (!template) throw Error(langTxt('Mẫu dự án chưa sẵn sàng. Hãy thử lại.', 'Project template is not ready. Please retry.'));
      const project = clone(template);
      project.name = image
        ? t('Phân loại ảnh của tôi')
        : task === 'regression'
          ? langTxt('Hồi quy dữ liệu của tôi', 'My regression project')
          : t('Phân loại dữ liệu của tôi');
      project.data.dataset_id = data.id;
      project.data.features = [];
      const columns = preview?.columns || [];
      if (preferredTarget && (!columns.length || columns.some((c) => c.name === preferredTarget))) {
        project.data.target = preferredTarget;
      } else if (preview?.kind === 'tabular' && columns.length && !columns.some((c) => c.name === project.data.target)) {
        project.data.target = columns[columns.length - 1].name;
      }
      if (project.task !== 'regression' && preview?.classes && preview.classes > 1) {
        project.classes = preview.classes;
        if (project.backend === 'torch') {
          const model = project.graphs.find((g) => g.kind === 'model');
          const head = model ? [...model.nodes].reverse().find((n) => n.type === 'Linear') : undefined;
          if (head) head.params.out_features = project.classes;
        }
      }
      return project;
    },
    [templatesRef],
  );

  const prepareImportIntent = useCallback(
    (image: boolean, task: TaskKind = 'classification', target?: string): PendingImport => {
      if (pageRef.current !== 'home' && draftRef.current && recordRef.current) {
        if ((effectiveInputMode(draftRef.current) === 'image') !== image) {
          throw Error(t('Chọn CSV cho dự án bảng hoặc chuỗi 1D, ZIP/thư mục ảnh cho dự án ảnh PyTorch.'));
        }
        return { mode: 'attach', projectId: recordRef.current.id, image };
      }
      return { mode: 'create', image, task, target, activeProjectIdAtStart: recordRef.current?.id ?? null };
    },
    [draftRef, pageRef, recordRef],
  );

  const runImportSubmission = useCallback(
    async (intent: PendingImport, submit: () => Promise<RunSummary>, noticeText: string) => {
      if (importSubmitting.current) return;
      importSubmitting.current = true;
      setError('');
      setNotice('');
      setBusy(true);
      try {
        const context = { page: navigationRef.current, draft: draftRef.current };
        if (intent.mode === 'create') {
          const key = intent.image ? 'cifar10' : intent.task === 'regression' ? 'regression' : 'iris';
          if (!templatesRef.current[key]) {
            const available = await api<TemplateMap>('/templates');
            if (!available[key]) throw Error(langTxt('Mẫu dự án chưa sẵn sàng. Hãy thử lại.', 'Project template is not ready. Please retry.'));
            templatesRef.current = available;
            setTemplates(available);
          }
        }
        const job = await submit();
        importContext.current.set(job.id, context);
        seenRef.current.delete(job.id);
        pendingImports.current[job.id] = intent;
        if (intent.mode === 'create') {
          activeHomeImport.current = job.id;
          setImporting(true);
        }
        setNotice(noticeText);
        setJobs((prev) => [job, ...prev.filter((x) => x.id !== job.id)]);
      } catch (error) {
        setNotice('');
        setError(importErrorMessage(error));
      } finally {
        importSubmitting.current = false;
        setBusy(false);
      }
    },
    [api, draftRef, importErrorMessage, navigationRef, seenRef, setBusy, setError, setJobs, setNotice, setTemplates, templatesRef],
  );

  const upload = useCallback(
    async (file?: File) => {
      if (!file) return;
      try {
        const intent = prepareImportIntent(file.name.toLowerCase().endsWith('.zip'));
        const form = new FormData();
        form.append('file', file);
        await runImportSubmission(intent, () => api<RunSummary>('/datasets/import', form), t('Đang nhập và kiểm tra dữ liệu…'));
      } catch (error) {
        setNotice('');
        setError(importErrorMessage(error));
      }
    },
    [api, importErrorMessage, prepareImportIntent, runImportSubmission, setError, setNotice],
  );

  const uploadForReconnect = useCallback(
    async (file?: File) => {
      if (!file) return;
      try {
        if (!recordRef.current || pageRef.current !== 'studio') return;
        if (!file.name.toLowerCase().endsWith('.csv')) {
          throw Error(langTxt('Chỉ chấp nhận tệp .csv khi gắn lại dữ liệu bảng.', 'Choose a .csv file to reconnect tabular data.'));
        }
        const intent: PendingImport = { mode: 'reconnect_preview', projectId: recordRef.current.id, image: false };
        const form = new FormData();
        form.append('file', file);
        await runImportSubmission(intent, () => api<RunSummary>('/datasets/import', form), t('Đang nhập và kiểm tra dữ liệu…'));
      } catch (error) {
        setNotice('');
        setError(importErrorMessage(error));
      }
    },
    [api, importErrorMessage, pageRef, recordRef, runImportSubmission, setError, setNotice],
  );

  const uploadFolder = useCallback(
    async (files: File[]) => {
      if (!files.length) return;
      try {
        const intent = prepareImportIntent(true);
        const data = new FormData();
        for (const f of files) {
          const rel = (f as File & { webkitRelativePath?: string }).webkitRelativePath;
          data.append('files', f, rel || f.name);
        }
        await runImportSubmission(intent, () => api<RunSummary>('/datasets/folder', data), t('Đang nhập và kiểm tra thư mục ảnh…'));
      } catch (error) {
        setNotice('');
        setError(importErrorMessage(error));
      }
    },
    [api, importErrorMessage, prepareImportIntent, runImportSubmission, setError, setNotice],
  );

  const uploadSplits = useCallback(
    async (data: FormData, image: boolean, task: string) => {
      try {
        const normalizedTask: TaskKind = task === 'regression' ? 'regression' : 'classification';
        const intent = prepareImportIntent(image, normalizedTask, String(data.get('target') || 'target'));
        await runImportSubmission(intent, () => api<RunSummary>('/datasets/import-splits', data), t('Đang nhập và kiểm tra dữ liệu…'));
      } catch (error) {
        setNotice('');
        setError(importErrorMessage(error));
      }
    },
    [api, importErrorMessage, prepareImportIntent, runImportSubmission, setError, setNotice],
  );

  const handleImportFailure = useCallback(
    (job: RunSummary): boolean => {
      const intent = pendingImports.current[job.id];
      if (!intent) return false;
      importContext.current.delete(job.id);
      delete pendingImports.current[job.id];
      if (activeHomeImport.current === job.id) {
        activeHomeImport.current = null;
        setImporting(false);
      }
      setNotice('');
      if (job.state === 'CANCELLED') {
        setError('');
        setNotice(
          intent.mode === 'create'
            ? langTxt(
                'Đã hủy nhập dữ liệu. Không có dự án mới nào được tạo; bạn có thể chọn tệp và thử lại.',
                'Data import cancelled. No new project was created; choose a file and try again.',
              )
            : langTxt(
                'Đã hủy nhập dữ liệu. Dự án hiện tại được giữ nguyên; bạn có thể thử lại.',
                'Data import cancelled. Your current project is unchanged; you can try again.',
              ),
        );
      } else {
        const raw = job.error?.startsWith('WORKER_UNAVAILABLE')
          ? langTxt(
              'Tác vụ bị gián đoạn. Hãy kiểm tra trạng thái dịch vụ CPU trước khi chạy lại.',
              'Job interrupted. Check the CPU service before retrying.',
            )
          : job.error?.startsWith('STORAGE_LIMIT')
            ? storageErrorMessage()
            : job.error || t('Tác vụ thất bại. Xem Máy & cài đặt.');
        setError(importErrorMessage(raw));
      }
      return true;
    },
    [importErrorMessage, setError, setNotice],
  );

  const handleImportReadError = useCallback(
    (jobId: string): boolean => {
      if (!pendingImports.current[jobId]) return false;
      const attempts = (importReads.current.get(jobId) ?? 0) + 1;
      importReads.current.set(jobId, attempts);
      if (attempts >= 3) {
        seenRef.current.add(jobId);
        setPausedImports((ids) => [...ids, jobId]);
        if (activeHomeImport.current === jobId) {
          activeHomeImport.current = null;
          setImporting(false);
        }
        setNotice('');
      }
      return true;
    },
    [seenRef, setNotice],
  );

  const handleImportCompleted = useCallback(
    async (job: RunSummary, detail: RunDetail) => {
      importReads.current.delete(job.id);
      const context = importContext.current.get(job.id);
      importContext.current.delete(job.id);
      const unchanged = () => context?.page === navigationRef.current && context.draft === draftRef.current;
      const intent = pendingImports.current[job.id];
      delete pendingImports.current[job.id];
      if (activeHomeImport.current === job.id) {
        activeHomeImport.current = null;
        setImporting(false);
      }
      const result = detail.result as ImportResult | null | undefined;
      const data = result?.dataset;
      const preview = result?.profile;

      if (intent?.mode === 'create' && data) {
        const stillOnHome = unchanged() && pageRef.current === 'home' && (recordRef.current?.id ?? null) === intent.activeProjectIdAtStart;
        if (stillOnHome) {
          if (recordRef.current) await save();
          if (!unchanged()) return;
          const project = buildImportedProject(intent.image, intent.task, data, preview, intent.target);
          // The server may have committed before the response was lost. Never replay the POST.
          let saved: SavedProjectRecord | undefined;
          try {
            saved = await api<SavedProjectRecord>('/projects?import_job=' + encodeURIComponent(job.id), project);
          } catch (error) {
            // Different projects can share this CSV. Only the import's own link is authoritative.
            const linked = await api<RunDetail>('/runs/' + job.id);
            const entries = await api<SavedProjectRecord[]>('/projects');
            setProjects(entries);
            saved = entries.find((p) => p.id === linked.project_id);
            if (!saved) {
              setNotice('');
              throw error;
            }
          }
          if (!unchanged()) {
            setProjects((prev) => [saved!, ...prev.filter((p) => p.id !== saved!.id)]);
            setNotice(langTxt('Dự án đã có trong Dự án của tôi.', 'The project is available in My projects.'));
            return;
          }
          addAndOpen(saved);
          setProfile(preview || null);
          openStudioDataLab();
          setNotice(t('Đã chọn dữ liệu vừa nhập. Kiểm tra nhãn, số lớp và chia tập trước khi huấn luyện.'));
          if (preview?.kind === 'tabular' && !preview.classes && saved.project.task !== 'regression') {
            await api('/datasets/' + data.id + '/profile', { target: saved.project.data.target });
          }
        } else {
          setNotice(
            langTxt(
              `Dữ liệu "${data.name}" đã nhập xong và có sẵn trong danh sách dataset để chọn khi cần.`,
              `Dataset "${data.name}" finished importing and is ready in the dataset list.`,
            ),
          );
        }
      } else if (intent?.mode === 'reconnect_preview' && data && unchanged() && intent.projectId === recordRef.current?.id && pageRef.current === 'studio') {
        // Never silently mutate or autosave the project on upload; route through DatasetReconnect preview & confirmation.
        onReconnectCandidate(intent.projectId, data.id);
        setNotice(
          langTxt(
            `Đã tải "${data.name}". Kiểm tra cột nhãn và đặc trưng rồi xác nhận gắn vào dự án.`,
            `Uploaded "${data.name}". Verify target and features before confirming attachment.`,
          ),
        );
      } else if (intent?.mode === 'attach' && data && unchanged() && intent.projectId === recordRef.current?.id && pageRef.current === 'studio') {
        const prev = draftRef.current;
        const cols: string[] = preview?.kind === 'tabular' && Array.isArray(preview.columns) ? preview.columns.map((c) => c.name) : [];
        const nextTarget = !cols.length || (prev && cols.includes(prev.data.target)) ? prev?.data.target || 'target' : cols[cols.length - 1];
        const savedFeatures: string[] = Array.isArray(prev?.data.features) ? prev.data.features : [];
        const missingFeatures = savedFeatures.length && cols.length ? savedFeatures.filter((f) => !cols.includes(f) || f === nextTarget) : [];
        const nextFeatures = missingFeatures.length === 0 ? savedFeatures : [];
        const previewMatchesTarget = preview?.kind !== 'tabular' || nextTarget === 'target';
        edit((p) => {
          p.data.dataset_id = data.id;
          p.data.target = nextTarget;
          p.data.features = nextFeatures;
          if (previewMatchesTarget && p.task !== 'regression' && preview?.classes && preview.classes > 1) {
            p.classes = preview.classes;
            if (p.backend === 'torch') {
              const model = p.graphs.find((g) => g.kind === 'model');
              const head = model ? [...model.nodes].reverse().find((n) => n.type === 'Linear') : undefined;
              if (head) head.params.out_features = p.classes;
            }
          }
        });
        setProfile(previewMatchesTarget ? preview || null : null);
        openStudioDataLab();
        setNotice(
          missingFeatures.length
            ? langTxt(
                `Đã gắn "${data.name}". Một số đặc trưng đã lưu (${missingFeatures.join(', ')}) không có trong tệp mới nên đã đặt lại danh sách đặc trưng.`,
                `Attached "${data.name}". Saved features missing in this file (${missingFeatures.join(', ')}) were reset.`,
              )
            : t('Đã chọn dữ liệu vừa nhập. Kiểm tra nhãn, số lớp và chia tập trước khi huấn luyện.'),
        );
        const currentDraft = draftRef.current;
        if (preview?.kind === 'tabular' && currentDraft && (!previewMatchesTarget || (!preview.classes && currentDraft.task !== 'regression'))) {
          await api('/datasets/' + data.id + '/profile', { target: currentDraft.data.target });
        }
      } else {
        if (preview && data?.id === draftRef.current?.data.dataset_id) setProfile(preview);
        setNotice(
          data
            ? langTxt(`Dữ liệu "${data.name}" đã sẵn sàng trong danh sách dataset.`, `Dataset "${data.name}" is ready in the dataset list.`)
            : t('Dữ liệu đã sẵn sàng trong danh sách dataset.'),
        );
      }
    },
    [
      addAndOpen,
      api,
      buildImportedProject,
      draftRef,
      edit,
      navigationRef,
      onReconnectCandidate,
      openStudioDataLab,
      pageRef,
      recordRef,
      save,
      setNotice,
      setProfile,
      setProjects,
    ],
  );

  const retryPausedImport = useCallback(
    (id: string) => {
      importReads.current.delete(id);
      seenRef.current.delete(id);
      setPausedImports((ids) => ids.filter((v) => v !== id));
      setNotice(langTxt('Đang đọc lại kết quả…', 'Retrieving import result…'));
    },
    [seenRef, setNotice],
  );

  const clearImportRead = useCallback((id: string) => {
    importReads.current.delete(id);
  }, []);

  return {
    importing,
    pausedImports,
    buildImportedProject,
    upload,
    uploadForReconnect,
    uploadFolder,
    uploadSplits,
    handleImportFailure,
    handleImportReadError,
    handleImportCompleted,
    retryPausedImport,
    clearImportRead,
  };
}
