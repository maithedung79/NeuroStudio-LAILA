import React, { useState, useEffect, useRef, useCallback } from 'react';
import type { WorkspaceSession } from './auth/bootstrap/session';
import { WorkspaceError } from './auth/bootstrap/session';
import type { Preferences } from './auth/bootstrap/SessionGate';
import { t } from './i18n';
import { WorkspaceNav, WorkspaceHeader, Environment } from './WorkspaceNav';
import { AccountSettings } from './auth/AccountSettings';
import { AccountMode } from './auth/AccountMode';
import { useExperimentDrafts } from './Experiments';
import { RenameProject, TrashProject, VersionHistory } from './projects/ProjectLibrary';
import { LocalDraftRecovery } from './projects/LocalDraft';
import { draftStorageKey } from './projects/draftStorage';
import './workspace.css';
import { ExplorationStudio } from './ExplorationStudio';
import { LearningStudio } from './LearningStudio';
import { TaskStudio } from './TaskStudio';
import { ProjectSwitcher } from './ProjectSwitcher';
import { AboutUs, PrivacyPage, UserGuide } from './ProductPages';
import { TaskManager } from './TaskManager';
import { terminal } from './jobLabels';
import { ContextHelp } from './ContextHelpPanel';
import { classMinorityRatio, type HelpFacts } from './contextHelp';
import { AutomlPanel } from './AutomlPanel';
import {acceleratorLabel} from './deviceOptions';
import { CsvPreflightDialog } from './CsvPreflightDialog';
import { csvCheckKey, type CsvPreflight } from './csvPreflight';
import { pollScheduler } from './pollScheduler';
import '@xyflow/react/dist/style.css';
import {
  History,
  Activity,
  ArrowRight,
  ArrowLeft,
  BookOpen,
  Check,
  Database,
  Download,
  FileCode2,
  FlaskConical,
  FolderOpen,
  GitBranch,
  Leaf,
  LoaderCircle,
  Play,
  Save,
  Settings2,
  X,
  AlertCircle,
  Cpu,
  Trash2,
} from 'lucide-react';
import type {
  BlockSpec,
  Curriculum,
  DatasetDescriptor,
  DatasetProfile,
  DoctorResult,
  EnvironmentHistory,
  ExplanationResult,
  FeatureMapsResult,
  HardwareInfo,
  LearningProgressMap,
  LocalUiState,
  MetricPoint,
  Project,
  RunDetail,
  RunEvent,
  RunHistoryPage,
  RunSummary,
  SavedProjectRecord,
  SystemStatus,
  TemplateMap,
  TransformPreview,
  ValidationResult,
} from './types';
import { typedApi } from './workspace/contracts';
import {
  asErrorLike,
  downloadJson,
  effectiveInputMode,
  formatWorkspaceError,
  langTxt,
  readStepStore,
  storageErrorMessage,
  writeStepStore,
} from './workspace/components';
import { useRunEvents } from './workspace/hooks/useRunEvents';
import { useRunHistory } from './useRunHistory';
import { useWorkspaceAutosave } from './workspace/hooks/useWorkspaceAutosave';
import { useDatasetImports } from './workspace/hooks/useDatasetImports';
import { HomeWorkspace, type TrashedProjectItem } from './workspace/HomeWorkspace';
import { DataLab } from './workspace/DataLab';
import { ModelLab } from './workspace/ModelLab';
import { TrainLab } from './workspace/TrainLab';
import { EvalLab } from './workspace/EvalLab';
import { ExportLab } from './workspace/ExportLab';
import { SystemSetupPage } from './workspace/SystemSetupPage';

const labs = [
  { name: 'Dữ liệu', en: 'Data Lab', icon: Database },
  { name: 'Mô hình', en: 'Model Lab', icon: GitBranch },
  { name: 'Huấn luyện', en: 'Training Lab', icon: Activity },
  { name: 'Đánh giá', en: 'Evaluation Lab', icon: FlaskConical },
  { name: 'Xuất dự án', en: 'Export Lab', icon: FileCode2 },
];

export default function Workspace(props: WorkspaceSession & Preferences) {
  const { user, api: studioApi, theme, setTheme, language } = props;
  const api = typedApi(studioApi);

  const [historySource, setHistorySource] = useState<SavedProjectRecord | null>(null);
  const [offlineLesson, setOfflineLesson] = useState('');
  const helpReturn = useRef<{page:string;lab:number}|null>(null);
  const [explorationStart, setExplorationStart] = useState<{ id: string; target: string }>();
  const [retry, setRetry] = useState(0);
  const [deleteTarget, setDeleteTarget] = useState<SavedProjectRecord | null>(null);
  const [trashed, setTrashed] = useState<TrashedProjectItem[]>([]);
  const [hardware, setHardware] = useState<HardwareInfo | null>(null);

  const navigation = useRef(0);
  const [ready, setReady] = useState(false);
  const [resourceErrors, setResourceErrors] = useState<string[]>([]);
  const resourceRequests = useRef(new Set<string>());
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [taskPreset, setTaskPreset] = useState('segmentation');

  const [projects, setProjects] = useState<SavedProjectRecord[]>([]);
  const [templates, setTemplates] = useState<TemplateMap>({});
  const [registry, setRegistry] = useState<BlockSpec[]>([]);
  const [datasets, setDatasets] = useState<DatasetDescriptor[]>([]);
  const datasetRead = useRef(0);
  const refreshDatasets = useCallback(async () => {
    const request = ++datasetRead.current;
    const list = await api<DatasetDescriptor[]>('/datasets');
    if (request === datasetRead.current) setDatasets(list);
    return list;
  }, [api]);
  const [lab, setLab] = useState(0);
  const [page, setPage] = useState('home');

  const pageRef = useRef(page);
  pageRef.current = page;
  const templatesRef = useRef<TemplateMap>({});
  templatesRef.current = templates;

  const [advanced, setAdvanced] = useState(false);
  const [learning, setLearning] = useState(false);
  const [validationGeneration, setValidationGeneration] = useState(0);
  const [validation, setValidation] = useState<ValidationResult | null>(null);
  const [profile, setProfile] = useState<DatasetProfile | null>(null);
  const [system, setSystem] = useState<SystemStatus | null>(null);
  const [doctor, setDoctor] = useState<DoctorResult | null>(null);

  const [jobs, setJobs] = useState<RunSummary[]>([]);
  const [run, setRun] = useState<RunDetail | null>(null);
  const latestRun = useRef<RunDetail | null>(null);
  latestRun.current = run;
  const activeJobs = useRef(false);
  activeJobs.current = jobs.some(job => !terminal.includes(job.state));
  const pollRefresh = useRef<() => void>(() => {});
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [busy, setBusy] = useState(false);
  const [curriculum, setCurriculum] = useState<Curriculum | null>(null);
  const [progress, setProgress] = useState<LearningProgressMap>({});
  const [lessonPath, setLessonPath] = useState('all');
  const [compare, setCompare] = useState<RunDetail | null>(null);
  const [transformPreview, setTransformPreview] = useState<TransformPreview | null>(null);
  const [explanation, setExplanation] = useState<ExplanationResult | null>(null);
  const [featureMaps, setFeatureMaps] = useState<FeatureMapsResult | null>(null);
  const [backupJobs, setBackupJobs] = useState<RunSummary[]>([]);
  const [environments, setEnvironments] = useState<EnvironmentHistory | null>(null);
  const [filter, setFilter] = useState('');
  const [cell, setCell] = useState<[number, number] | null>(null);
  const [reconnectCandidate, setReconnectCandidate] = useState<{ projectId: string; datasetId: string } | null>(null);

  const importTrigger = useRef<HTMLElement | null>(null);
  const errorBanner = useRef<HTMLDivElement>(null);
  const importRef = useRef<HTMLInputElement>(null);
  const folderRef = useRef<HTMLInputElement>(null);
  const projectImport = useRef<HTMLInputElement>(null);
  const selectedRun = useRef<string | null>(null);
  const seen = useRef(new Set<string>());
  const runRequest = useRef(0);
  const comparisonRequest = useRef(0);
  const [loadingRun, setLoadingRun] = useState('');
  const [loadingComparison, setLoadingComparison] = useState('');
  const trainSubmitting = useRef(false);
  const trainSubmission = useRef<symbol | null>(null);
  const csvAccepted = useRef('');
  const csvRequest = useRef(0);
  const csvController = useRef<AbortController | null>(null);
  const [csvCheck, setCsvCheck] = useState<{key:string; report?:CsvPreflight; error?:string} | null>(null);
  const pendingTrainKey = useRef<{ sig: string; key: string } | null>(null);
  const projectLabsRef = useRef<Record<string, number>>({});
  const syncedLocalRef = useRef<{ projectId: string; labs: Record<string, number> }>({ projectId: '', labs: {} });
  const retryKeys = useRef(new Map<string, string>());
  const retryView = useRef(0);
  const [renaming, setRenaming] = useState(false);

  const workspaceScope = user?.id || system?.data_directory || 'local';
  const draftScopeKey = ready
    ? user
      ? props.accountDraftKey
      : system?.data_directory
        ? draftStorageKey({ kind: 'local', folder: system.data_directory })
        : undefined
    : undefined;
  const experimentDrafts = useExperimentDrafts();

  const alertError = useCallback((err: unknown) => {
    if (asErrorLike(err).name === 'AbortError') return;
    setError(formatWorkspaceError(err));
  }, []);

  const act = useCallback(
    async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
      setError('');
      setBusy(true);
      try {
        return await fn();
      } catch (err) {
        alertError(err);
        return undefined;
      } finally {
        setBusy(false);
      }
    },
    [alertError],
  );

  // All run pickers share one selection. A late read, even after A -> B -> A,
  // must not replace a newer choice or re-enable actions for the wrong model.
  const changeRun = useCallback((detail: RunDetail | null, pending = '') => {
    runRequest.current++;
    comparisonRequest.current++;
    selectedRun.current = detail?.id ?? null;
    setLoadingRun(pending);
    setRun(detail);
    const next = detail?.id ?? pending;
    setLoadingComparison('');
    setCompare((previous) => (next && previous?.id !== next ? previous : null));
    setEvents([]);
    setCell(null);
    setFilter('');
    setExplanation(null);
    setFeatureMaps(null);
  }, []);

  const navigate = useCallback((next: string) => {
    if (next !== pageRef.current) navigation.current++;
    setNotice('');
    setError('');
    pageRef.current = next;
    setPage(next);
  }, []);

  const copyName = useCallback(
    (name: string) => {
      const suffix = language === 'vi' ? ' (bản sao)' : ' (copy)';
      return Array.from(name)
        .slice(0, 120 - suffix.length)
        .join('')
        .trimEnd() + suffix;
    },
    [language],
  );

  const trainHistoryRefreshRef = useRef<() => Promise<void>>(async () => {});

  const refreshLibrary = useCallback(async () => {
    const [entries, trash, lessons, , historyList] = await Promise.all([
      api<SavedProjectRecord[]>('/projects'),
      api<TrashedProjectItem[]>('/project-trash'),
      api<LearningProgressMap>('/learning'),
      refreshDatasets(),
      api<RunSummary[]>('/runs'),
    ]);
    setProjects(entries);
    setTrashed(trash);
    setProgress(lessons);
    setJobs(historyList);
    void trainHistoryRefreshRef.current();
    if (selectedRun.current && !historyList.some((job) => job.id === selectedRun.current)) {
      try {
        await api<RunDetail>('/runs/' + selectedRun.current);
      } catch {
        changeRun(null);
      }
    }
  }, [api, changeRun, refreshDatasets]);

  const onResetRun = useCallback(() => changeRun(null), [changeRun]);
  const onResetProfile = useCallback(() => setProfile(null), []);
  const onOpenStudio = useCallback((initialLab: number) => {
    setLab(initialLab);
    pageRef.current = 'studio';
    setPage('studio');
  }, []);
  const onNavigateHome = useCallback(() => navigate('home'), [navigate]);
  const openStudioDataLab = useCallback(() => {
    setLab(0);
    pageRef.current = 'studio';
    setPage('studio');
  }, []);

  const {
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
  } = useWorkspaceAutosave({
    api,
    act,
    draftScopeKey,
    experimentDraftsDirty: experimentDrafts.dirty,
    setProjects,
    setError,
    setNotice,
    setTransformPreview,
    setValidation,
    setValidationGeneration,
    onError: alertError,
    onResetRun,
    onResetProfile,
    onOpenStudio,
    onNavigateHome,
    refreshLibrary,
    copyName,
    pendingTrainKeyRef: pendingTrainKey,
  });

  const onReconnectCandidate = useCallback((projectId: string, datasetId: string) => {
    setReconnectCandidate({ projectId, datasetId });
  }, []);
  const clearReconnectCandidate = useCallback(() => setReconnectCandidate(null), []);

  const {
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
  } = useDatasetImports({
    api,
    pageRef,
    navigationRef: navigation,
    recordRef,
    draftRef,
    templatesRef,
    seenRef: seen,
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
  });

  useEffect(() => {
    // Disabling the upload button can leave keyboard users stranded on the body.
    if (busy || importing) return;
    if (!error || !importTrigger.current?.isConnected) {
      importTrigger.current = null;
    } else if ((document.activeElement === document.body || document.activeElement === importTrigger.current)) {
      errorBanner.current?.focus();
    }
  }, [busy, importing, error, page]);

  const selectExperiment = useCallback(
    async (id: string) => {
      changeRun(null, id);
      if (!id) return;
      const request = runRequest.current;
      try {
        const detail = await api<RunDetail>('/runs/' + id);
        if (request === runRequest.current) changeRun(detail);
      } catch (err) {
        if (request === runRequest.current) {
          changeRun(null);
          alertError(err);
        }
      }
    },
    [alertError, api, changeRun],
  );

  const selectComparison = useCallback(
    async (id: string) => {
      const request = ++comparisonRequest.current;
      setCompare(null);
      setLoadingComparison(id);
      if (!id) return;
      try {
        const detail = await api<RunDetail>('/runs/' + id);
        if (request === comparisonRequest.current && detail.id !== selectedRun.current) setCompare(detail);
      } catch (err) {
        if (request === comparisonRequest.current) alertError(err);
      } finally {
        if (request === comparisonRequest.current) setLoadingComparison('');
      }
    },
    [alertError, api],
  );

  useEffect(() => {
    let current = true;
    const controller = new AbortController();
    setError('');
    (async () => {
      try {
        const [p, s, j, localState] = await Promise.all([
          api<SavedProjectRecord[]>('/projects', undefined, 'GET', controller.signal),
          api<SystemStatus>('/system/status', undefined, 'GET', controller.signal),
          api<RunSummary[]>('/runs', undefined, 'GET', controller.signal),
          user ? Promise.resolve({} as LocalUiState) : api<LocalUiState>('/local/state', undefined, 'GET', controller.signal),
        ]);
        if (!current) return;
        if (localState.project_labs && typeof localState.project_labs === 'object') {
          projectLabsRef.current = { ...localState.project_labs };
        }
        syncedLocalRef.current = {
          projectId: typeof localState.last_project_id === 'string' ? localState.last_project_id : '',
          labs: { ...projectLabsRef.current },
        };
        const scope = user?.id || s.data_directory || 'local';
        const savedLesson = localState.last_lesson_id || readStepStore<{ id?: string }>('neurostudio-lesson:' + scope)?.id;
        if (typeof savedLesson === 'string' && savedLesson) setLessonPath(savedLesson);
        setProjects(p);
        setSystem(s);
        setJobs(j);
        setBackupJobs(j.filter((x) => x.kind === 'backup'));
        seen.current = new Set(j.filter((x) => terminal.includes(x.state)).map((x) => x.id));
        setReady(true);
        if (p.length) {
          const last = readStepStore<{ projectId?: string; lab?: number }>('neurostudio-last-view:' + scope);
          const activeTrain = j.find(
            (x) => x.kind === 'train' && !terminal.includes(x.state) && p.some((proj) => proj.id === x.project_id),
          );
          const preferredId = activeTrain?.project_id || localState.last_project_id || last?.projectId;
          const initial = p.find((proj) => proj.id === preferredId) || p[0];
          const savedStep =
            projectLabsRef.current[initial.id] ?? (typeof last?.lab === 'number' && last.projectId === initial.id ? last.lab : 0);
          open(initial, activeTrain ? 2 : savedStep);
          pageRef.current = 'home';
          setPage('home');
          const recent = activeTrain || j.find((x) => x.kind === 'train' && x.project_id === initial.id);
          let initialRunId = recent?.id;
          if (!initialRunId) {
            const fallback = await api<RunHistoryPage>(
              `/runs/history?kind=train&project_id=${encodeURIComponent(initial.id)}&limit=1`,
            ).catch(() => null);
            initialRunId = fallback?.items?.[0]?.id;
          }
          if (current && initialRunId && recordRef.current?.id === initial.id && !selectedRun.current) await selectExperiment(initialRunId);
        }
      } catch (err) {
        if (current) alertError(err);
      }
    })();
    return () => { current = false; controller.abort(); };
  }, [retry]);

  async function loadResource(path: string) {
    if (resourceRequests.current.has(path)) return;
    resourceRequests.current.add(path);
    try {
      switch (path) {
        case '/templates': setTemplates(await api<TemplateMap>(path)); break;
        case '/catalog/blocks': setRegistry(await api<BlockSpec[]>(path)); break;
        case '/datasets': await refreshDatasets(); break;
        case '/curriculum': setCurriculum(await api<Curriculum>(path)); break;
        case '/learning': setProgress(await api<LearningProgressMap>(path)); break;
        case '/project-trash': setTrashed(await api<TrashedProjectItem[]>(path)); break;
        case '/system/hardware': setHardware(await api<HardwareInfo>(path)); break;
      }
      setResourceErrors(previous => previous.filter(item => item !== path));
    } catch (err) {
      if (asErrorLike(err).name !== 'AbortError') setResourceErrors(previous => [...new Set([...previous, path])]);
    } finally { resourceRequests.current.delete(path); }
  }
  useEffect(() => {
    for (const path of ['/templates', '/catalog/blocks', '/datasets', '/curriculum', '/learning', '/project-trash', '/system/hardware']) void loadResource(path);
  }, []);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [page, lab]);

  useEffect(() => {
    retryView.current++;
  }, [page, lab]);

  useEffect(() => {
    if (!ready || !record?.id) return;
    projectLabsRef.current[record.id] = lab;
    writeStepStore('neurostudio-last-view:' + workspaceScope, { projectId: record.id, lab });
    writeStepStore('neurostudio-project-step:' + workspaceScope + ':' + record.id, { lab });
    if (user) return;
    if (syncedLocalRef.current.projectId === record.id && syncedLocalRef.current.labs[record.id] === lab) return;
    const pid = record.id;
    const timer = window.setTimeout(() => {
      syncedLocalRef.current = { projectId: pid, labs: { ...syncedLocalRef.current.labs, [pid]: lab } };
      api('/local/state', { last_project_id: pid, project_labs: { [pid]: lab } }, 'PUT').catch(() => {});
    }, 150);
    const clear = () => window.clearTimeout(timer);
    window.addEventListener('beforeunload', clear);
    window.addEventListener('pagehide', clear);
    return () => {
      window.removeEventListener('beforeunload', clear);
      window.removeEventListener('pagehide', clear);
      clear();
    };
  }, [ready, record?.id, lab, workspaceScope, user]);

  const updateLessonPath = useCallback(
    (next: string) => {
      setLessonPath(next);
      writeStepStore('neurostudio-lesson:' + workspaceScope, { id: next });
      if (!user) api('/local/state', { last_lesson_id: next }, 'PUT').catch(() => {});
    },
    [api, user, workspaceScope],
  );

  const validationKey = JSON.stringify(
    draft && {
      ...draft,
      graphs: draft.graphs.map((g) => ({
        ...g,
        nodes: g.nodes.map(({ position: _position, ...n }) => n),
      })),
    },
  );

  useEffect(() => {
    if (!draft) return;
    if (splitInvalid) {
      setValidation({
        ok: false,
        errors: [
          {
            code: 'SPLIT_SUM',
            graph: 'data',
            message: langTxt(
              `Tổng tỷ lệ chia tập đang là ${splitSum}%, cần bằng 100%.`,
              `Split percentages sum to ${splitSum}%, must equal 100%.`,
            ),
          },
        ],
      });
      return;
    }
    let generation = 0;
    let settled = false;
    let timer: number | undefined;
    const cancel = () => {
      generation++;
      window.clearTimeout(timer);
    };
    const schedule = () => {
      if (settled) return;
      cancel();
      const request = generation;
      timer = window.setTimeout(async () => {
        try {
          const result = await api<ValidationResult>('/graphs/validate', draft);
          if (request !== generation) return;
          settled = true;
          setValidation(result);
        } catch (err) {
          if (request !== generation || asErrorLike(err).name === 'AbortError') return;
          settled = true;
          setValidation({ ok: false, errors: [{ code: 'VALIDATION_ERROR', message: formatWorkspaceError(err) }] });
          alertError(err);
        }
      }, 350);
    };
    schedule();
    // SessionGate aborts background requests on beforeunload. If the user stays,
    // this retry survives. A real pagehide or a newer draft cancels it.
    window.addEventListener('beforeunload', schedule);
    window.addEventListener('pagehide', cancel);
    return () => {
      window.removeEventListener('beforeunload', schedule);
      window.removeEventListener('pagehide', cancel);
      cancel();
    };
  }, [validationKey, validationGeneration, splitInvalid, splitSum]);

  useEffect(() => {
    if (!ready) return;
    let polling = false;
    let unloading = false;
    let resumeTimer: number | undefined;
    const pauseForUnload = () => {
      unloading = true;
      window.clearTimeout(resumeTimer);
      resumeTimer = window.setTimeout(() => {
        unloading = false;
      }, 3000);
    };
    const scheduler = pollScheduler(async () => {
      if (polling || unloading) return;
      polling = true;
      try {
        const [j, s] = await Promise.all([api<RunSummary[]>('/runs'), api<SystemStatus>('/system/status')]);
        if (unloading) return;
        activeJobs.current = j.some(job => !terminal.includes(job.state));
        setJobs(j);
        setBackupJobs(j.filter((x) => x.kind === 'backup'));
        setSystem(s);
        let selectedChanged = false;
        for (const job of j) {
          if (job.kind === 'inference' || job.kind === 'task_predict') continue; // The requesting panel owns prediction feedback.
          if ((job.state === 'FAILED' || job.state === 'CANCELLED' || job.state === 'INTERRUPTED') && !seen.current.has(job.id)) {
            seen.current.add(job.id);
            if (!handleImportFailure(job) && job.state === 'FAILED') {
              // Exploration Studio already shows the error alongside its recovery actions.
              if (job.kind === 'exploration' && pageRef.current === 'exploration') continue;
              if (job.kind === 'import' || job.kind === 'download' || job.kind === 'clean') setNotice('');
              setError(
                job.error?.startsWith('WORKER_UNAVAILABLE')
                  ? langTxt(
                      'Tác vụ bị gián đoạn. Hãy kiểm tra trạng thái dịch vụ CPU trước khi chạy lại.',
                      'Job interrupted. Check the CPU service before retrying.',
                    )
                  : job.error?.startsWith('STORAGE_LIMIT')
                    ? storageErrorMessage()
                    : job.error || t('Tác vụ thất bại. Xem Máy & cài đặt.'),
              );
            }
            continue;
          }
          if (job.state !== 'COMPLETED' || seen.current.has(job.id)) continue;
          const importingData = ['import', 'download', 'clean'].includes(job.kind);
          let detail: RunDetail;
          try {
            detail = await api<RunDetail>('/runs/' + job.id);
            if (importingData) await refreshDatasets();
          } catch (err) {
            if (!handleImportReadError(job.id)) throw err;
            continue;
          }
          clearImportRead(job.id);
          seen.current.add(job.id);
          if (job.parent_id === selectedRun.current) selectedChanged = true;
          if (job.kind === 'doctor') setDoctor(detail.result as DoctorResult);
          if (job.kind === 'preview') setTransformPreview(detail.result as TransformPreview);
          if (job.kind === 'explain') setExplanation(detail.result as ExplanationResult);
          if (job.kind === 'feature_maps') setFeatureMaps(detail.result as FeatureMapsResult);
          if (job.kind === 'restore') {
            const res = detail.result as { directory: string; message: string };
            setNotice(res.directory + ' · ' + res.message);
          }
          if (
            job.kind === 'profile' &&
            !detail.spec.library &&
            detail.spec.dataset?.id === draftRef.current?.data.dataset_id &&
            detail.spec.target === draftRef.current?.data.target
          ) {
            const prof = detail.result as DatasetProfile;
            setProfile(prof);
            if (
              draftRef.current &&
              draftRef.current.task !== 'regression' &&
              prof.classes &&
              prof.classes > 1 &&
              draftRef.current.classes !== prof.classes
            ) {
              edit((p) => {
                p.classes = prof.classes!;
              });
            }
          }
          if (importingData) {
            await handleImportCompleted(job, detail);
          }
        }
        const viewed = latestRun.current;
        const summary = j.find(job => job.id === selectedRun.current);
        if (selectedRun.current && (selectedChanged || !viewed || !terminal.includes(viewed.state) || (summary && (summary.updated !== viewed.updated || summary.state !== viewed.state)))) {
          const request = runRequest.current;
          try {
            const detail = await api<RunDetail>('/runs/' + selectedRun.current);
            if (request === runRequest.current && detail.id === selectedRun.current) setRun(detail);
          } catch (err) {
            if (request === runRequest.current) alertError(err);
          }
        }
      } catch (err) {
        if (!unloading) alertError(err);
        throw err;
      } finally {
        polling = false;
      }
    }, () => document.visibilityState === 'hidden' ? 30000 : activeJobs.current ? 1500 : 10000, {
      set: (callback, ms) => window.setTimeout(callback, ms),
      clear: timer => window.clearTimeout(timer as number | undefined),
    });
    const refresh = () => { if (document.visibilityState !== 'hidden') scheduler.refresh(); };
    pollRefresh.current = refresh;
    document.addEventListener('visibilitychange', refresh);
    window.addEventListener('online', refresh);
    window.addEventListener('neurostudio-job-submitted', refresh);
    const wake = () => { unloading = false; scheduler.resume(); refresh(); };
    const hide = () => { unloading = true; scheduler.stop(); };
    window.addEventListener('pageshow', wake);
    const stop = () => {
      unloading = true;
      window.clearTimeout(resumeTimer);
      scheduler.stop();
      document.removeEventListener('visibilitychange', refresh);
      window.removeEventListener('online', refresh);
      window.removeEventListener('neurostudio-job-submitted', refresh);
      window.removeEventListener('pageshow', wake);
      pollRefresh.current = () => {};
    };
    window.addEventListener('beforeunload', pauseForUnload);
    window.addEventListener('pagehide', hide);
    return () => {
      window.removeEventListener('beforeunload', pauseForUnload);
      window.removeEventListener('pagehide', hide);
      stop();
    };
  }, [ready]);

  useEffect(() => { if (activeJobs.current) pollRefresh.current(); }, [jobs.some(job => !terminal.includes(job.state))]);

  // Polling tracks the selected run across labs. Only TrainLab reads the log.
  // Re-entering it reloads the full history before opening a live stream.
  useRunEvents({
    api,
    run: page === 'studio' && lab === 2 ? run : null,
    selectedRunRef: selectedRun,
    setEvents,
    setRun,
    onError: alertError,
  });

  function confirmDelete(project: SavedProjectRecord) {
    setError('');
    setDeleteTarget(project);
  }

  function duplicate(entry: SavedProjectRecord) {
    return act(async () => {
      const saved = await saveBeforeOpening();
      const leaving = draftRef.current;
      const source = saved?.id === entry.id ? saved : entry;
      const copy = await api<SavedProjectRecord>('/projects/' + source.id + '/clone', { name: copyName(source.project.name) });
      finishCopy(copy, draftRef.current === leaving);
    });
  }

  function showHistory(entry: SavedProjectRecord) {
    return act(async () => {
      const current = await saveBeforeOpening();
      setHistorySource(current?.id === entry.id ? current : entry);
    });
  }

  async function create(name: string) {
    await act(async () => {
      if (record) await save();
      const base = templates[name];
      const r = await api<SavedProjectRecord>('/projects', { ...base, name: t(base.name) });
      setProjects((p) => [r, ...p]);
      open(r);
    });
  }

  async function select(id: string, targetLab?: number, targetRunId?: string) {
    if (busy) return;
    // Opening another record clears the tab's recovery slot. Resolve unsaved edits first.
    if (conflict || (dirty && splitInvalid)) {
      navigate('studio');
      if (splitInvalid) {
        setLab(0);
        setError(
          langTxt(
            'Chưa đổi dự án. Chỉnh tổng tỷ lệ chia tập về 100% rồi thử lại.',
            'Project unchanged. Set the split total to 100% and try again.',
          ),
        );
      }
      return;
    }
    return act(async () => {
      const leaving = draftRef.current;
      if (record) await save();
      const loaded = await api<SavedProjectRecord>('/projects/' + id);
      // Inputs can still change while the save or fetch is in flight.
      if (draftRef.current !== leaving) {
        throw Error(langTxt('Bản nháp vừa thay đổi. Hãy thử mở dự án lại.', 'Draft changed. Try opening the project again.'));
      }
      const activeTrain = jobs.find((j) => j.kind === 'train' && j.project_id === id && !terminal.includes(j.state));
      const stored = readStepStore<{ lab?: number }>('neurostudio-project-step:' + workspaceScope + ':' + id);
      const remembered = projectLabsRef.current[id] ?? (typeof stored?.lab === 'number' ? stored.lab : 0);
      const nextLab = targetLab !== undefined ? targetLab : activeTrain ? 2 : remembered;
      open(loaded, nextLab);
      let recentId = targetRunId || activeTrain?.id || jobs.find((j) => j.kind === 'train' && j.project_id === id)?.id;
      if (!recentId) {
        const fallback = await api<RunHistoryPage>(
          `/runs/history?kind=train&project_id=${encodeURIComponent(id)}&limit=1`,
        ).catch(() => null);
        recentId = fallback?.items?.[0]?.id;
      }
      if (recentId) await selectExperiment(recentId);
      return loaded;
    });
  }

  function validTrainInputs(): boolean {
    const invalid = document.querySelector<HTMLInputElement>('main input:invalid,[aria-invalid="true"]');
    if (invalid) {
      if ('reportValidity' in invalid) invalid.reportValidity();
      setError(t('Kiểm tra giá trị tham số đang nhập trước khi chạy.'));
      return false;
    }
    return true;
  }

  async function train(resume?: string) {
    if (trainSubmitting.current || !validTrainInputs()) return;
    const submission = Symbol('train');
    trainSubmission.current = submission;
    trainSubmitting.current = true;
    try {
      const project = draftRef.current;
      const desc = datasets.find(item => item.id === project?.data.dataset_id);
      const checkKey = project && desc && record ? csvCheckKey(project, desc, workspaceScope, record.id) : '';
      if (!user && !resume && desc?.kind === 'csv' && project && csvAccepted.current !== checkKey) {
        const request = ++csvRequest.current;
        const controller = new AbortController();
        csvController.current = controller;
        setCsvCheck({key:checkKey});
        try {
          let check = await api<{id:string;state:string;result?:CsvPreflight;error?:string}>('/local/csv-preflight', project, 'POST', controller.signal);
          while (!terminal.includes(check.state)) {
            await new Promise(resolve => window.setTimeout(resolve, 500));
            if (request !== csvRequest.current) return;
            check = await api<typeof check>('/runs/' + check.id, undefined, 'GET', controller.signal);
          }
          if (request !== csvRequest.current) return;
          if (check.state !== 'COMPLETED' || !check.result || check.result.schema_version !== 1) throw Error(check.error || 'PREFLIGHT_FAILED');
          setCsvCheck({key:checkKey, report:check.result});
        } catch (err) {
          if (request === csvRequest.current) setCsvCheck({key:checkKey, error:formatWorkspaceError(err)});
        } finally {
          if (csvController.current === controller) csvController.current = null;
        }
        return;
      }
      await act(async () => {
        const saved = await save();
        if (!saved) return;
        if (!user && !resume && desc?.kind === 'csv' && csvCheckKey(saved.project, desc, workspaceScope, saved.id) !== csvAccepted.current) {
          throw Error(langTxt('Dữ liệu vừa đổi. Hãy kiểm tra lại trước khi huấn luyện.', 'Data settings changed. Check again before training.'));
        }
        const sig = `${saved.id}:${saved.revision}:${resume || ''}`;
        const key = pendingTrainKey.current?.sig === sig ? pendingTrainKey.current.key : crypto.randomUUID();
        pendingTrainKey.current = { sig, key };
        const job = await api<RunDetail>('/runs', {
          project_id: saved.id,
          revision: saved.revision,
          idempotency_key: key,
          ...(resume ? { resume_from: resume } : {}),
        });
        pendingTrainKey.current = null;
        changeRun(job);
        setJobs((prev) => [job, ...prev.filter((x) => x.id !== job.id)]);
        setLab(2);
      });
    } finally {
      if (trainSubmission.current === submission) trainSubmitting.current = false;
    }
  }

  async function retryRunJob(job: RunSummary) {
    if (!job?.project_id || busy || trainSubmitting.current) return;
    const fromStudio = pageRef.current === 'studio';
    if (fromStudio && (lab !== 2 || selectedRun.current !== job.id || recordRef.current?.id !== job.project_id || !validTrainInputs())) {
      return;
    }
    if (conflict || splitInvalid || dirty || saving) {
      navigate('studio');
      setError(langTxt('Hãy lưu hoặc xử lý bản nháp trước khi chạy lại.', 'Save or resolve the open draft before retrying.'));
      return;
    }
    trainSubmitting.current = true;
    try {
      await act(async () => {
        const leaving = draftRef.current;
        const visit = retryView.current;
        const selection = runRequest.current;
        const current = () =>
          visit === retryView.current &&
          draftRef.current === leaving &&
          (fromStudio
            ? pageRef.current === 'studio' && runRequest.current === selection && selectedRun.current === job.id
            : pageRef.current === 'monitor');
        let target: SavedProjectRecord;
        try {
          target = await api<SavedProjectRecord>('/projects/' + job.project_id);
        } catch (err) {
          if (!current()) return;
          if (err instanceof WorkspaceError && err.status === 404) {
            throw Error(
              langTxt(
                'Không tìm thấy dự án gốc. Khôi phục từ Thùng rác ở Dự án của tôi rồi thử lại.',
                'Original project missing. Restore it from Trash in My projects and retry.',
              ),
            );
          }
          throw Error(
            langTxt(
              'Chưa đọc được dự án gốc. Kiểm tra kết nối rồi thử lại.',
              'Could not load the original project. Check your connection and retry.',
            ),
          );
        }
        if (target.id !== job.project_id || !current()) return;
        const { id, revision, project } = target;
        // Studio has the full run snapshot. Task manager supplies a summary.
        const previousRevision = job.spec?.project_revision ?? job.project_revision;
        if (revision !== previousRevision) {
          const modelName = (p?: Project) =>
            p?.backend === 'torch' ? 'PyTorch' : p?.graphs?.find((g) => g.kind === 'model')?.nodes[0]?.type;
          const previous =
            'v' +
            (previousRevision ?? '?') +
            ' · ' +
            (job.spec?.dataset?.id ?? job.dataset_id ?? '?') +
            ' · ' +
            (modelName(job.spec?.project) ?? job.model_type ?? '?');
          const latest = 'v' + revision + ' · ' + project.data.dataset_id + ' · ' + modelName(project);
          const message = langTxt(
            'Phiên bản đã thay đổi. Chạy bản hiện tại? Hủy để xem lại.',
            'Revision changed. Run the current revision? Cancel to review.',
          );
          if (!window.confirm(project.name + '\n' + previous + ' → ' + latest + '\n' + message)) return;
        }
        // A lost response can be retried even after visiting a different project.
        const signature = job.id + ':' + id + ':' + revision;
        const key = retryKeys.current.get(signature) ?? crypto.randomUUID();
        retryKeys.current.set(signature, key);
        const submitted = await api<RunDetail>('/runs', { project_id: id, revision, idempotency_key: key });
        retryKeys.current.delete(signature);
        setJobs((prev) => [submitted, ...prev.filter((x) => x.id !== submitted.id)]);
        if (current()) {
          open(target, 2);
          changeRun(submitted);
        }
      });
    } finally {
      trainSubmitting.current = false;
    }
  }

  function copyExperiment(source: RunDetail) {
    return act(async () => {
      const leaving = draftRef.current;
      const version = await api<{ project: Project }>('/projects/' + source.project_id + '/versions/' + source.spec.project_revision);
      const checked = await api<{ hash: string }>('/datasets/' + version.project.data.dataset_id + '/verify');
      if (checked.hash !== source.manifest?.dataset_hash) {
        throw Error(langTxt('Dữ liệu đã thay đổi hoặc chưa xác minh được.', 'Dataset changed or could not be verified.'));
      }
      if (leaving !== draftRef.current || source.id !== selectedRun.current) return;
      const created = await api<SavedProjectRecord>('/projects', { ...version.project, name: copyName(version.project.name) });
      if (leaving === draftRef.current && source.id === selectedRun.current) addAndOpen(created);
      else setProjects((prev) => [created, ...prev]);
    });
  }

  async function inspectDataset() {
    if (!draft) return;
    await act(async () => {
      setProfile(null);
      await api('/datasets/' + draft.data.dataset_id + '/profile', { target: draft.data.target });
    });
  }

  function chooseDataset(id: string) {
    if (record && tabularProject && !selectedDataset) {
      onReconnectCandidate(record.id, id);
      return;
    }
    edit((p) => {
      p.data.dataset_id = id;
      p.data.features = [];
    });
    setProfile(null);
    setError('');
  }

  async function deleteProject() {
    if (!deleteTarget) return;
    await act(async () => {
      const id = deleteTarget.id;
      let current: SavedProjectRecord = deleteTarget;
      if (recordRef.current?.id === id) {
        const saved = await save();
        if (saved) current = saved;
      }
      await api('/projects/' + id, { revision: current.revision }, 'DELETE');
      setProjects((prev) => prev.filter((p) => p.id !== id));
      if (recordRef.current?.id === id) {
        clearOpenProject();
        changeRun(null);
        setPage('home');
      }
      setDeleteTarget(null);
      setTrashed(await api<TrashedProjectItem[]>('/project-trash'));
      setNotice(t('Đã chuyển dự án vào thùng rác. Có thể khôi phục ở trang Dự án.'));
    });
  }

  async function restoreProject(id: string) {
    await act(async () => {
      const restored = await api<SavedProjectRecord>('/project-trash/' + id + '/restore', {});
      setProjects((p) => [restored, ...p]);
      setTrashed(await api<TrashedProjectItem[]>('/project-trash'));
      setNotice(t('Đã khôi phục dự án.'));
    });
  }

  const trainHistory = useRunHistory({
    api: studioApi,
    kinds: ['train'],
    projectId: record?.id,
    limit: 50,
    enabled: ready && !!record?.id,
    liveJobs: jobs,
  });
  trainHistoryRefreshRef.current = trainHistory.refresh;
  const trainJobs = trainHistory.items;
  const metrics = events.filter((e) => e.type === 'metric').map((e) => e.data as unknown as MetricPoint);
  const active = !!(run && !terminal.includes(run.state));
  const evaluating = jobs.some((j) => j.kind === 'evaluate' && j.parent_id === run?.id && !terminal.includes(j.state));
  const selectedDataset = datasets.find((d) => d.id === draft?.data.dataset_id);
  const csvKey = draft && record && selectedDataset ? csvCheckKey(draft, selectedDataset, workspaceScope, record.id) : '';
  function cancelCsvCheck() {
    csvRequest.current++;
    if (csvController.current) {
      csvController.current.abort();
      csvController.current = null;
      trainSubmission.current = null;
      trainSubmitting.current = false;
    }
    setCsvCheck(null);
  }
  useEffect(() => {
    csvAccepted.current = '';
    cancelCsvCheck();
  }, [csvKey]);
  useEffect(() => () => csvController.current?.abort(), []);

  const inputMode = draft ? effectiveInputMode(draft) : 'tabular';
  const tabularProject = !draft ? true : draft.backend === 'sklearn' || inputMode !== 'image';
  const compatibleDataset = (d: DatasetDescriptor) =>
    !tabularProject
      ? ['images', 'cifar10'].includes(d.kind)
      : ['iris', 'csv', 'diabetes'].includes(d.kind) && (!d.task || d.task === draft?.task);

  const visibleSplit: Record<'train' | 'validation' | 'test', number> = (() => {
    if (selectedDataset?.split_counts) {
      const counts = selectedDataset.split_counts;
      const total = Object.values(counts).reduce((a, b) => a + b, 0) || 1;
      return {
        train: Number(counts.train || 0) / total,
        validation: Number(counts.validation || 0) / total,
        test: Number(counts.test || 0) / total,
      };
    }
    return {
      train: draft?.data.train ?? 0.7,
      validation: draft?.data.validation ?? 0.15,
      test: draft?.data.test ?? 0.15,
    };
  })();

  const suggestedDataset = !tabularProject ? 'cifar10' : draft?.task === 'regression' ? 'diabetes' : 'iris';
  const runTask = run?.spec?.project?.task || draft?.task || 'classification';
  const runBackend = run?.spec?.project?.backend || draft?.backend || 'sklearn';
  const modalityMismatch = !!draft && !!selectedDataset && !compatibleDataset(selectedDataset);
  const gpuOptions =
    doctor?.engine_python === system?.engine_python && doctor?.cuda_available
      ? Array.from({ length: doctor.cuda_device_count || 0 }, (_, i) => i)
      : [];
  const txt = (vi: string, en: string) => (language === 'vi' ? vi : en);
  const storageWarning =
    draftScopeKey && draftUnavailable
      ? txt(
          'Trình duyệt không giữ được bản nháp. Lưu hoặc tải JSON trước khi rời trang.',
          'Draft storage unavailable. Save or download JSON before leaving.',
        )
      : null;
  const downloadDraft = draftScopeKey && dirty && (
    <button className="text-btn" onClick={() => downloadJson('LAILA-draft.json', draft)}>
      <Download size={16} />
      {txt('Tải JSON', 'Download JSON')}
    </button>
  );

  const nav = { user, labs, page, lab, navigate, setLab, count: projects.length, disabled: !draft || busy };
  const tabularOnly = system?.worker_mode === 'docker-cpu' || system?.worker_mode === 'docker-gpu';
  const workerOffline = tabularOnly && !system?.engine_ready;
  const device = workerOffline
    ? txt('Worker tạm dừng', 'Worker offline')
    : tabularOnly
      ? 'Docker · '+acceleratorLabel(system?.accelerator_backend)
      : doctor && doctor.engine_python === system?.engine_python && doctor.device
        ? doctor.device
        : system?.engine_ready
          ? 'CPU · ML'
          : txt('Môi trường', 'Environment');

  const helpFeatures = profile?.columns?.filter(column => column.name !== draft?.data.target && (!draft?.data.features.length || draft.data.features.includes(column.name)));
  const helpFacts: HelpFacts = {
    screen: page === 'setup' ? 'setup' : page === 'studio' ? lab === 0 ? 'data' : lab === 2 ? 'training' : lab === 3 ? 'evaluation' : 'other' : 'other',
    task: draft?.task, loading: !profile,
    targetExists: profile?.columns ? profile.columns.some(column => column.name === draft?.data.target) : undefined,
    targetMissing: profile?.target_missing,
    featureCount: helpFeatures?.length,
    missingInputs: helpFeatures?.reduce((total,column) => total + column.missing, 0),
    duplicates: !draft?.data.features.length ? profile?.feature_duplicates : undefined,
    minorityRatio: classMinorityRatio(draft?.task, profile?.class_counts),
    active, hasMetric: metrics.length > 0,
    comparisonReason: compare && run && (compare.manifest?.split_hash !== run.manifest?.split_hash || !compare.manifest?.split_hash || compare.manifest?.dataset_hash !== run.manifest?.dataset_hash || !compare.manifest?.dataset_hash || compare.spec.project?.task !== run.spec.project?.task || compare.spec.project?.data.target !== run.spec.project?.data.target) ? 'SOURCE_MISMATCH' : undefined,
  };
  const helpKey = [workspaceScope, record?.id, draft?.data.dataset_id, draft?.data.target, draft?.task, run?.id].join('|');
  function focusHelp(field: string) {
    const current = recordRef.current?.id;
    const target = draftRef.current?.data.target;
    const dataset = draftRef.current?.data.dataset_id;
    if (field === 'backup-help') navigate('setup');
    else { navigate('studio'); setLab(field === 'training-log' ? 2 : field === 'comparison-help' ? 3 : 0); }
    window.setTimeout(() => {
      if (current !== recordRef.current?.id || target !== draftRef.current?.data.target || dataset !== draftRef.current?.data.dataset_id) return;
      (document.getElementById(field) || document.getElementById('main-content'))?.focus();
    }, 0);
  }

  if (!ready) {
    return (
      <div className="loading">
        <Leaf size={42} />
        <h2>Neuro Studio</h2>
        <p>{error || t('Đang mở không gian làm việc…')}</p>
        {error && (
          <button className="primary" onClick={() => setRetry((value) => value + 1)}>
            {txt('Thử lại', 'Try again')}
          </button>
        )}
      </div>
    );
  }

  return (
    <AccountMode.Provider value={!!user}>
      <div className={'app ' + (advanced ? 'advanced-mode' : 'guided-mode')}>
        <a className="skip-link" href="#main-content">
          {txt('Chuyển đến nội dung chính', 'Skip to main content')}
        </a>
        <WorkspaceNav {...nav} />
        {csvCheck && <CsvPreflightDialog report={csvCheck.report} error={csvCheck.error}
          close={cancelCsvCheck}
          confirm={() => {
            if (csvCheck.key !== csvKey || csvCheck.report?.errors.length) return;
            csvAccepted.current = csvKey; setCsvCheck(null); void train();
          }}
          repair={field => {
            cancelCsvCheck(); navigate('studio'); setLab(0);
            window.setTimeout(() => document.getElementById(field === 'target' ? 'csv-target' : field === 'features' ? 'csv-features' : 'csv-split')?.focus(), 0);
          }} />}

        {draftScopeKey && (
          <LocalDraftRecovery
            key={draftScopeKey}
            storageKey={draftScopeKey}
            projects={projects}
            api={studioApi}
            open={(entry) => addAndOpen(entry as SavedProjectRecord)}
            copyName={copyName}
            download={downloadJson}
          />
        )}
        {historySource && (
          <VersionHistory
            source={historySource}
            api={studioApi}
            datasets={datasets}
            close={() => setHistorySource(null)}
            download={downloadJson}
            restored={(entry) => {
              const savedEntry = entry as SavedProjectRecord;
              setHistorySource(null);
              addAndOpen(savedEntry);
              const recent = jobs.find((j) => j.kind === 'train' && j.project_id === savedEntry.id);
              if (recent) void selectExperiment(recent.id);
              else {
                api<RunHistoryPage>(
                  `/runs/history?kind=train&project_id=${encodeURIComponent(savedEntry.id)}&limit=1`,
                )
                  .then((hist) => {
                    if (hist.items[0]) void selectExperiment(hist.items[0].id);
                  })
                  .catch(() => {});
              }
              setNotice(txt('Đã khôi phục thành phiên bản mới', 'Restored as a new version') + ' · v' + savedEntry.revision);
            }}
          />
        )}
        {deleteTarget && (
          <TrashProject
            name={deleteTarget.project.name}
            busy={busy}
            error={error}
            remove={deleteProject}
            close={() => {
              setDeleteTarget(null);
              setError('');
            }}
          />
        )}
        {renaming && draft && (
          <RenameProject
            initialName={draft.name}
            close={() => setRenaming(false)}
            apply={(name) => {
              edit((project) => {
                project.name = name;
              });
              setRenaming(false);
            }}
          />
        )}
        <main id="main-content" tabIndex={-1}>
          <WorkspaceHeader prefs={props} nav={nav} name={draft?.name} device={device} />
          {['studio','setup'].includes(page) && <ContextHelp key={helpKey} facts={helpFacts} scope={workspaceScope} follow={focusHelp} lesson={id => {
            helpReturn.current = {page,lab}; setLessonPath(id); navigate('learn');
          }} />}
          {page === 'learn' && helpReturn.current && <button className="secondary" onClick={() => {
            const previous = helpReturn.current; helpReturn.current = null;
            if (previous) { navigate(previous.page); setLab(previous.lab); window.setTimeout(()=>document.getElementById('main-content')?.focus(),0); }
          }}>{txt('Quay lại công việc', 'Return to your work')}</button>}

        {resourceErrors.map(path => <div className="banner warning" key={path} role="status" data-resource={path}>
          {txt('Chưa tải được tài nguyên phụ', 'Supporting resource unavailable')} {({
            '/templates': txt('Mẫu dự án', 'Project templates'),
            '/catalog/blocks': txt('Khối mô hình', 'Model blocks'),
            '/datasets': txt('Tập dữ liệu', 'Datasets'),
            '/curriculum': txt('Bài học', 'Lessons'),
            '/learning': txt('Tiến độ học', 'Learning progress'),
            '/project-trash': txt('Thùng rác', 'Trash'),
            '/system/hardware': txt('Thông tin máy', 'Hardware information'),
          } as Record<string, string>)[path]}
          <button className="secondary" onClick={() => void loadResource(path)}>{txt('Thử lại', 'Try again')}</button>
        </div>)}

          {draftScopeKey && dirty && !conflict && (saveFailed || draftUnavailable) && (
            <div className="banner warning save-conflict local-draft" role="alert">
              <span>
                {error && saveFailed && <>{error} </>}
                {storageWarning ??
                  txt(
                    'Bản nháp chỉ còn trong tab này. Thử lưu lại hoặc tải JSON trước khi đóng tab.',
                    'This draft is only in this tab. Retry saving or download JSON before closing.',
                  )}
              </span>
              <button className="secondary" disabled={busy || saving} onClick={() => act(save)}>
                {txt('Thử lưu lại', 'Retry save')}
              </button>
              {downloadDraft}
            </div>
          )}
          {conflict && (
            <div className="banner warning save-conflict" role="alert">
              <span>
                {txt(
                  'Chưa thể lưu bản nháp. Dự án gốc đã thay đổi hoặc đã được chuyển vào thùng rác. Lưu bản sao hoặc tải lại bản mới trước khi đổi dự án.',
                  'Draft not saved. The original project changed or was moved to trash. Save a copy or reload the latest version before switching projects.',
                )}
                {storageWarning && (
                  <>
                    <br />
                    {storageWarning}
                  </>
                )}
              </span>
              <button className="secondary" disabled={busy} onClick={() => recoverDraft(true)}>
                {txt('Lưu thành bản sao', 'Save as a copy')}
              </button>
              {downloadDraft}
              <button
                className="text-btn"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(txt('Bỏ bản nháp và mở bản mới nhất?', 'Discard draft and open the latest version?'))) {
                    recoverDraft(false);
                  }
                }}
              >
                {txt('Tải lại bản mới', 'Reload latest')}
              </button>
            </div>
          )}
          {user && page === 'account' && (
            <AccountSettings
              {...props}
              user={user}
              save={async () => {
                await save();
              }}
              reload={refreshLibrary}
              onOpenPrivacy={() => navigate('privacy')}
            />
          )}
          {user && page === 'setup' && system && (
            <Environment system={{ ...system, torch_version: system.torch_version ?? undefined }} />
          )}
          {error && !deleteTarget && !conflict && !(draftScopeKey && dirty && saveFailed) && (
            <div ref={errorBanner} className="banner error" role="alert" tabIndex={-1}>
              <AlertCircle size={18} />
              <span>{error}</span>
              <button
                onClick={() => {
                  setError('');
                  importTrigger.current?.focus();
                  importTrigger.current = null;
                }}
                aria-label={t('Đóng lỗi')}
              >
                <X size={16} />
              </button>
            </div>
          )}
          {pausedImports.map((id) => (
            <div key={id} role="alert" className="banner warning">
              <span>
                {txt(
                  'Đã nhập nhưng chưa đọc được kết quả. Không cần gửi lại tệp.',
                  'Import complete but the result is unavailable. No need to upload again.',
                )}{' '}
                {id.slice(0, 8)}
              </span>
              <button className="secondary" onClick={() => { retryPausedImport(id); pollRefresh.current(); }}>
                {txt('Lấy lại kết quả', 'Retrieve result')}
              </button>
            </div>
          ))}
          {notice && (
            <div className="banner notice" role="status">
              <Check size={17} />
              <span>{notice}</span>
              <button onClick={() => setNotice('')} aria-label={t('Đóng thông báo')}>
                <X size={16} />
              </button>
            </div>
          )}
          {!user && system && (!system.engine_ready || (draft?.backend === 'torch' && !system.engine_torch)) && (
            <div className="banner warning">
              <Cpu size={18} />
              <span>{t('Một bước trước khi bắt đầu: chuẩn bị môi trường Python để train model. API và giao diện đã sẵn sàng.')}</span>
              <button
                className="primary"
                disabled={system.setup?.state === 'RUNNING'}
                onClick={() => {
                  setPage('setup');
                  act(() => api('/system/setup', { profile: draft?.backend === 'torch' ? 'auto' : 'tabular' }));
                }}
              >
                {draft?.backend === 'torch' ? t('Cài PyTorch tự động') : t('Cài ML nhẹ · Iris / CSV')}
              </button>
            </div>
          )}
          {!user && page === 'studio' && draft?.backend === 'torch' && (hardware?.gpus?.length ?? 0) > 0 && system?.torch_version?.includes('+cpu') && (
            <div className="banner warning">
              <Cpu size={18} />
              <span>
                {t('Máy có')} {hardware!.gpus.length} {t('GPU NVIDIA, nhưng engine đang dùng PyTorch CPU.')}
              </span>
              <button className="secondary" onClick={() => setPage('setup')}>
                {t('Thiết lập GPU')}
              </button>
            </div>
          )}
          {workerOffline && ['home', 'studio', 'monitor', 'setup'].includes(page) && (
            <div className="banner warning worker-offline" role="status">
              <Cpu size={18} aria-hidden="true" />
              <span>
                {txt(
                  'Dịch vụ CPU tạm dừng. Bạn vẫn có thể xem và lưu dự án. Các nút chạy sẽ tự bật lại khi kết nối được khôi phục.',
                  'CPU service offline. You can still view and save projects. Run controls will return when the connection is restored.',
                )}
              </span>
            </div>
          )}
          {user && !workerOffline && page === 'studio' && draft && system && (!system.engine_ready || (draft.backend === 'torch' && !system.engine_torch)) && (
            <div className="banner warning">
              <Cpu size={18} />
              <span>{txt('Máy chủ chưa có công cụ cần thiết cho dự án này.', 'This project needs an engine that is not installed.')}</span>
              <button className="secondary" onClick={() => setPage('setup')}>
                {txt('Xem môi trường', 'View environment')}
              </button>
            </div>
          )}
          {(page === 'home' || (!draft && page === 'studio')) && (
            <HomeWorkspace
              user={user}
              api={api}
              studioApi={studioApi}
              act={act}
              txt={txt}
              projects={projects}
              trashed={trashed}
              datasets={datasets}
              jobs={jobs}
              system={system}
              page={page}
              busy={busy}
              dirty={dirty}
              saving={saving}
              conflict={conflict}
              importing={importing}
              tabularOnly={tabularOnly}
              torchEnabled={!!system?.engine_torch}
              workerOffline={workerOffline}
              templatesReady={Object.keys(templates).length > 0}
              draftRef={draftRef}
              pageRef={pageRef}
              importRef={importRef}
              folderRef={folderRef}
              projectImportRef={projectImport}
              navigate={navigate}
              setExplorationStart={setExplorationStart}
              buildImportedProject={buildImportedProject}
              addAndOpen={addAndOpen}
              setProjects={setProjects}
              setProfile={setProfile}
              select={select}
              confirmDelete={confirmDelete}
              restoreProject={restoreProject}
              duplicate={duplicate}
              showHistory={showHistory}
              create={create}
              uploadSplits={uploadSplits}
            />
          )}
          {page === 'about' && <AboutUs build={system?.build} />}
          {page === 'privacy' && <PrivacyPage onNavigate={navigate} isAccount={!!user} />}
          {page === 'guide' && <UserGuide onNavigate={navigate} api={studioApi} />}
          {page === 'monitor' && (
            <TaskManager
              queue={system?.queue}
              queuePosition={system?.queue_position}
              compute={system?.compute}
              gpuCompute={system?.worker_mode==='docker-gpu'||(system?.gpu_compute?.used_seconds??0)>0?system?.gpu_compute:null}
              api={studioApi}
              jobs={jobs}
              onError={alertError}
              onOpenRun={(job) => job.project_id && select(job.project_id, 2, job.id)}
              onRetryRun={(job) => retryRunJob(job as RunSummary)}
            />
          )}
          {tabularOnly && page === 'tasks' && (
            <section className="content">
              <h1>{txt('Máy chủ chỉ hỗ trợ dữ liệu bảng', 'This server runs tabular projects only')}</h1>
              <p className="subtitle">
                {txt('Chọn mẫu Iris, Diabetes hoặc nhập CSV để huấn luyện với worker đã cấu hình.', 'Choose Iris, Diabetes or CSV to train with the configured worker.')}
              </p>
              <button className="primary" onClick={() => navigate('home')}>
                {txt('Về dự án của tôi', 'My projects')}
              </button>
            </section>
          )}
          {page === 'exploration' && (
            <ExplorationStudio
              tabularOnly={tabularOnly}
              offline={workerOffline}
              initial={explorationStart}
              api={studioApi}
              datasets={datasets}
              jobs={jobs}
              onError={alertError}
              onSetup={user ? undefined : () => setPage('setup')}
            />
          )}
          {!tabularOnly && page === 'tasks' && (
            <TaskStudio
              key={taskPreset}
              initialTask={taskPreset}
              api={studioApi}
              jobs={jobs}
              onError={alertError}
              onSetup={() => setPage('setup')}
            />
          )}
          {page === 'studio' && draft && record && (
            <>
              <div className="project-bar">
                <ProjectSwitcher projects={projects} value={record.id} onChange={select} disabled={busy || saving} />
                <button className="icon-btn" aria-label={t('Đổi tên dự án')} disabled={busy} onClick={() => setRenaming(true)}>
                  <Settings2 size={14} />
                </button>
                <button
                  className="icon-btn"
                  aria-label={txt('Lịch sử phiên bản', 'Version history')}
                  title={txt('Lịch sử phiên bản', 'Version history')}
                  disabled={busy}
                  onClick={() => showHistory(record)}
                >
                  <History size={17} />
                </button>
                <button className="icon-btn danger" aria-label={t('Xóa dự án hiện tại')} disabled={busy} onClick={() => confirmDelete(record)}>
                  <Trash2 size={15} />
                </button>
                <span className="saved" role="status">
                  {conflict ? (
                    <>
                      <AlertCircle size={13} />
                      {txt('Xung đột', 'Conflict')}
                    </>
                  ) : saveFailed ? (
                    <>
                      <AlertCircle size={13} />
                      {txt('Lỗi lưu', 'Save error')}
                    </>
                  ) : saving ? (
                    <>
                      <LoaderCircle size={13} className="spin" />
                      {t('Đang lưu')}
                    </>
                  ) : dirty ? (
                    <>
                      <Save size={13} />
                      {t('Chưa lưu')}
                    </>
                  ) : (
                    <>
                      <Check size={13} />
                      {t('Đã lưu')}
                    </>
                  )}
                </span>
                <div className="grow" />
                <button className={'mode ' + (!advanced ? 'active' : '')} onClick={() => setAdvanced(false)}>
                  {txt('Cơ bản', 'Guided')}
                </button>
                <button className={'mode ' + (advanced ? 'active' : '')} onClick={() => setAdvanced(true)}>
                  {txt('Nâng cao', 'Advanced')}
                </button>
                <button
                  className={'learning-toggle ' + (learning ? 'on' : '')}
                  aria-label={txt('Gợi ý học tập', 'Learning hints')}
                  title={txt('Gợi ý học tập', 'Learning hints')}
                  onClick={() => setLearning(!learning)}
                >
                  <BookOpen size={15} />
                  {txt('Gợi ý', 'Hints')}
                </button>
              </div>
              <div className="content studio">
                <div className="page-heading">
                  <div>
                    <div className="eyebrow">
                      {txt('BƯỚC', 'STEP')} 0{lab + 1} / 05 · {labs[lab].en.toUpperCase()}
                    </div>
                    <h1>
                      {txt(
                        [t('Dữ liệu'), t('Kiến trúc mô hình'), t('Huấn luyện mô hình'), t('Đánh giá kết quả'), t('Xuất mô hình & mã nguồn')][lab],
                        ['Understand your data', 'Shape your architecture', 'Let your model learn', 'Understand your results', 'Take your model further'][lab],
                      )}
                    </h1>
                    <p className="subtitle">
                      {[
                        t('Mọi mô hình tốt đều bắt đầu từ việc hiểu dữ liệu.'),
                        t('Kết nối các khối. Quan sát shape. Xây dựng từng lớp một.'),
                        t('Theo dõi quá trình học bằng những con số và biểu đồ thực tế.'),
                        t('Khám phá kết quả, các nhầm lẫn và điều cần cải thiện.'),
                        t('Code Python độc lập, đầy đủ preprocessing và model của bạn.'),
                      ][lab]}
                    </p>
                  </div>
                  {lab === 2 ? (
                    <button
                      className="primary"
                      disabled={
                        busy ||
                        !system?.engine_ready ||
                        modalityMismatch ||
                        !selectedDataset ||
                        !validation?.ok ||
                        active ||
                        (draft.backend === 'torch' && !system?.engine_torch)
                      }
                      onClick={() => train()}
                    >
                      <Play size={15} />
                      {txt('Bắt đầu huấn luyện', 'Start training')}
                    </button>
                  ) : lab === 4 ? (
                    <button className="secondary" onClick={() => navigate('home')}>
                      <FolderOpen size={16} />
                      {txt('Về dự án', 'Back to projects')}
                    </button>
                  ) : (
                    <button className="secondary" onClick={() => setLab(lab + 1)}>
                      {t('Bước tiếp theo')} <ArrowRight size={16} />
                    </button>
                  )}
                </div>
                {!selectedDataset && !modalityMismatch && (
                  <div className="banner warning">
                    <Database size={18} />
                    <span>{t('Dataset chưa sẵn sàng. Tải dữ liệu mẫu hoặc nhập dữ liệu của bạn trước khi huấn luyện.')}</span>
                    <button className="secondary" onClick={() => setLab(0)}>
                      {t('Mở Dữ liệu')}
                    </button>
                  </div>
                )}
                {modalityMismatch && selectedDataset && (
                  <div className="banner warning" role="alert">
                    <AlertCircle size={18} />
                    <span>
                      {t('Dự án')} {!tabularProject ? t('ảnh PyTorch') : t('dữ liệu bảng')} {t('đang chọn dataset')}{' '}
                      {selectedDataset.name} {t('không tương thích. Chọn lại dữ liệu; kiến trúc được giữ nguyên.')}
                    </span>
                    <button
                      className="secondary"
                      onClick={() => {
                        chooseDataset(suggestedDataset);
                        setLab(0);
                      }}
                    >
                      {t('Chọn')} {suggestedDataset === 'cifar10' ? 'CIFAR-10' : suggestedDataset === 'diabetes' ? 'Diabetes' : 'Iris'}
                    </button>
                  </div>
                )}
                {learning && (
                  <div className="learn-strip">
                    <BookOpen size={21} />
                    <div>
                      <strong>
                        {t('Góc học tập ·')} {labs[lab].en}
                      </strong>
                      <p>
                        {[
                          t('Train là để học, validation để chọn cấu hình, test chỉ để đánh giá cuối cùng. Không fit scaler trên toàn bộ dữ liệu.'),
                          t('B là số mẫu trong một batch. Conv2D dùng [B,C,H,W]; Linear biến đổi chiều cuối. Shape được kiểm tra bằng Python trước khi chạy.'),
                          t('Loss đo sai lệch; optimizer cập nhật trọng số. Nếu train tốt dần nhưng validation xấu đi, có thể model đang overfit.'),
                          t('Accuracy là tỷ lệ đúng; macro-F1 đánh giá đều các lớp, hữu ích khi lớp mất cân bằng. Confidence chưa chắc là xác suất đã hiệu chỉnh.'),
                          t('Export giữ preprocessing đã fit và label map. Chỉ weights là chưa đủ để tái tạo một dự đoán.'),
                        ][lab]}
                      </p>
                    </div>
                    <button className="icon-btn" onClick={() => setLearning(false)} aria-label={t('Đóng giải thích')}>
                      <X size={16} />
                    </button>
                  </div>
                )}
                {lab === 0 && (
                  <DataLab
                    api={api}
                    studioApi={studioApi}
                    act={act}
                    txt={txt}
                    draft={draft}
                    datasets={datasets}
                    selectedDataset={selectedDataset}
                    tabularProject={tabularProject}
                    inputMode={inputMode}
                    modalityMismatch={modalityMismatch}
                    compatibleDataset={compatibleDataset}
                    chooseDataset={chooseDataset}
                    inspectDataset={inspectDataset}
                    visibleSplit={visibleSplit}
                    splitInvalid={splitInvalid}
                    splitSum={splitSum}
                    profile={profile}
                    setProfile={setProfile}
                    transformPreview={transformPreview}
                    validation={validation}
                    system={system}
                    busy={busy}
                    importing={importing}
                    workerOffline={workerOffline}
                    importRef={importRef}
                    folderRef={folderRef}
                    uploadForReconnect={uploadForReconnect}
                    reconnectCandidateId={reconnectCandidate?.projectId === record.id ? reconnectCandidate.datasetId : null}
                    onReconnectCandidateConsumed={clearReconnectCandidate}
                    edit={edit}
                    setError={setError}
                    setNotice={setNotice}
                    alertError={alertError}
                  />
                )}
                {lab === 1 && (
                  <ModelLab
                    api={api}
                    act={act}
                    txt={txt}
                    record={record}
                    draft={draft}
                    registry={registry}
                    validation={validation}
                    advanced={advanced}
                    inputMode={inputMode}
                    canUndo={undo.current.length > 0}
                    canRedo={redo.current.length > 0}
                    onHistory={history}
                    edit={edit}
                    run={run}
                    featureMaps={featureMaps}
                    explanation={explanation}
                  />
                )}
                {validation && !validation.ok && (
                  <div className="diagnostics" role="alert">
                    <strong>
                      <AlertCircle size={17} />
                      {t('Cần sửa trước khi huấn luyện')}
                    </strong>
                    {validation.errors.map((e, i) => {
                      const nodeObj = e.node_id
                        ? draft.graphs.find((g) => g.kind === e.graph)?.nodes.find((n) => n.id === e.node_id)
                        : null;
                      return (
                        <p key={i}>
                          {e.node_id ? (
                            <button
                              className="text-btn"
                              onClick={() => {
                                setLab(1);
                                setTimeout(
                                  () => window.dispatchEvent(new CustomEvent('neuro-focus-node', { detail: { kind: e.graph, id: e.node_id } })),
                                  100,
                                );
                              }}
                            >
                              <code>{nodeObj ? `${nodeObj.type} (${e.node_id})` : e.node_id}</code>
                            </button>
                          ) : (
                            <code>{e.graph || e.code}</code>
                          )}{' '}
                          {e.message}
                        </p>
                      );
                    })}
                  </div>
                )}
                {lab === 2 && (
                  <TrainLab
                    api={api}
                    act={act}
                    txt={txt}
                    draft={draft}
                    registry={registry}
                    gpuOptions={gpuOptions}
                    run={run}
                    runBackend={runBackend}
                    runTask={runTask}
                    active={active}
                    metrics={metrics}
                    events={events}
                    trainJobs={trainJobs}
                    trainHistory={trainHistory}
                    busy={busy}
                    dirty={dirty}
                    saving={saving}
                    conflict={conflict}
                    workerOffline={workerOffline}
                    modalityMismatch={modalityMismatch}
                    selectedDataset={selectedDataset}
                    system={system}
                    validation={validation}
                    edit={edit}
                    train={train}
                    retryRunJob={retryRunJob}
                    selectExperiment={selectExperiment}
                  />
                )}
                {lab === 2 && !user && run?.state === 'COMPLETED' && run.spec.project?.backend === 'sklearn' && (
                  <AutomlPanel key={run.id} api={api} source={run}
                    created={entry => setProjects(previous => [entry, ...previous.filter(item => item.id !== entry.id)])}
                    openProject={id => { void select(id); }} />
                )}
                {lab === 3 && (
                  <EvalLab
                    api={api}
                    studioApi={studioApi}
                    act={act}
                    txt={txt}
                    user={user}
                    record={record}
                    experimentDrafts={experimentDrafts}
                    run={run}
                    compare={compare}
                    trainJobs={trainJobs}
                    trainHistory={trainHistory}
                    loadingRun={loadingRun}
                    loadingComparison={loadingComparison}
                    evaluating={evaluating}
                    busy={busy}
                    saving={saving}
                    dirty={dirty}
                    conflict={conflict}
                    workerOffline={workerOffline}
                    cell={cell}
                    setCell={setCell}
                    filter={filter}
                    setFilter={setFilter}
                    setJobs={setJobs}
                    selectExperiment={selectExperiment}
                    selectComparison={selectComparison}
                    copyExperiment={copyExperiment}
                  />
                )}
                {lab === 4 && (
                  <ExportLab
                    api={api}
                    act={act}
                    txt={txt}
                    record={record}
                    draft={draft}
                    run={run}
                    trainJobs={trainJobs}
                    trainHistory={trainHistory}
                    loadingRun={loadingRun}
                    busy={busy}
                    saving={saving}
                    conflict={conflict}
                    workerOffline={workerOffline}
                    setNotice={setNotice}
                    selectExperiment={selectExperiment}
                    duplicate={duplicate}
                  />
                )}
                <div className="bottom-nav">
                  <button className="text-btn" disabled={lab === 0} onClick={() => setLab(lab - 1)}>
                    <ArrowLeft size={15} />
                    {t('Quay lại')}
                  </button>
                  <span>Neuro Studio · LAILA</span>
                  <button className="text-btn" disabled={lab === 4} onClick={() => setLab(lab + 1)}>
                    {t('Tiếp theo')}
                    <ArrowRight size={15} />
                  </button>
                </div>
              </div>
            </>
          )}
          {!user && page === 'setup' && system && (
            <SystemSetupPage
              api={api}
              studioApi={studioApi}
              act={act}
              theme={theme}
              setTheme={setTheme}
              offlineLesson={offlineLesson}
              navigate={navigate}
              system={system}
              datasets={datasets}
              hardware={hardware}
              doctor={doctor}
              setDoctor={setDoctor}
              environments={environments}
              setEnvironments={setEnvironments}
              jobs={jobs}
              backupJobs={backupJobs}
              busy={busy}
              setProfile={setProfile}
              setError={setError}
              setNotice={setNotice}
              alertError={alertError}
            />
          )}
          {page === 'learn' && (
            <LearningStudio
              onCheck={
                user
                  ? undefined
                  : (action) => {
                      setOfflineLesson(action);
                      navigate('setup');
                    }
              }
              curriculum={curriculum}
              progress={progress}
              path={lessonPath}
              setPath={updateLessonPath}
              onProgress={(id, value) =>
                act(async () => {
                  const previous = progress[id];
                  setProgress((p) => ({ ...p, [id]: value }));
                  try {
                    await api('/learning/' + id, value, 'PUT');
                  } catch (err) {
                    setProgress((p) => ({ ...p, [id]: previous }));
                    throw err;
                  }
                })
              }
              onOpen={(action) => {
                if (action.startsWith('task:')) {
                  setTaskPreset(action.slice(5));
                  setPage('tasks');
                } else if (action.startsWith('workflow:')) {
                  setTaskPreset(action === 'workflow:autoencoder' ? 'image_reconstruction' : 'text_generation');
                  setPage('tasks');
                } else if (action === 'exploration') setPage('exploration');
                else create(action);
              }}
            />
          )}
          <input
            ref={folderRef}
            type="file"
            multiple
            {...({ webkitdirectory: '', directory: '' } as Record<string, string>)}
            hidden
            onChange={(e) => {
              const files = Array.from(e.target.files || []);
              uploadFolder(files);
              e.target.value = '';
            }}
          />
          <input
            ref={importRef}
            type="file"
            accept=".csv,.zip"
            hidden
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = '';
              importTrigger.current = file && document.activeElement instanceof HTMLButtonElement
                ? document.activeElement
                : null;
              // Importing into a project with a missing CSV must not replace its target silently.
              if (page === 'studio' && tabularProject && !selectedDataset) uploadForReconnect(file);
              else upload(file);
            }}
          />
          <input
            ref={projectImport}
            type="file"
            accept=".json"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) {
                act(async () => {
                  await save();
                  const p = JSON.parse(await f.text()) as Project;
                  const unavailable =
                    p?.data?.dataset_id &&
                    !datasets.some((d) => d.id === p.data.dataset_id) &&
                    p.data.dataset_id !== 'cifar10';
                  if (unavailable) p.data.dataset_id = 'unavailable';
                  addAndOpen(await api<SavedProjectRecord>('/projects', p));
                  if (unavailable) {
                    setNotice(txt('Chọn lại bộ dữ liệu của dự án vừa nhập.', 'Reconnect the dataset for the imported project.'));
                  }
                });
              }
              e.target.value = '';
            }}
          />
        </main>
        {page !== 'monitor' && jobs.some((j) => !terminal.includes(j.state)) && (
          <div className="job-toast">
            <LoaderCircle className="spin" size={17} />
            <span>
              {system?.progress
                ? `${t('Đang tải CIFAR-10')} - ${system.progress.percent}%`
                : t(`${jobs.filter((j) => !terminal.includes(j.state)).length} tác vụ đang chờ / chạy`)}
            </span>
            <button className="text-btn" onClick={() => setPage('monitor')}>
              {t('Xem')}
            </button>
          </div>
        )}
      </div>
    </AccountMode.Provider>
  );
}
