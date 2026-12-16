import React, { useEffect, useState } from 'react';
import { AccountMode } from './auth/AccountMode';
import type { StudioApi } from './auth/bootstrap/session';
import { getLanguage, t } from './i18n';
import { terminal } from './jobLabels';
import { useRunHistory } from './useRunHistory';
import { useStudioRun } from './useStudioRun';
import type {
  AdvancedTaskId,
  RunSummary,
  TaskCatalog,
  TaskChildRunDetail,
  TaskEvaluationMetrics,
  TaskPredictionResult,
  TaskRunDetail,
  TaskStudyRunDetail,
  TaskTrainingDraft,
} from './types';
import { typedApi } from './workspace/contracts';
import { TaskConfigForm } from './tasks/TaskConfigForm';
import { TaskResultsPanel } from './tasks/TaskResultsPanel';
import {
  INITIAL_TASK_CONFIG,
  checkModelAvailability,
  isAdvancedTaskId,
} from './tasks/validation';

export interface TaskStudioProps {
  initialTask?: string;
  api: StudioApi;
  jobs: RunSummary[];
  onError: (error: unknown) => void;
  onSetup: () => void;
}

export function TaskStudio({
  api: studioApi,
  jobs,
  onError,
  onSetup,
  initialTask = 'segmentation',
}: TaskStudioProps) {
  const api = typedApi(studioApi);
  const account = React.useContext(AccountMode);
  const en = getLanguage() === 'en';
  const txt = (vi: string, english: string) => (en ? english : vi);

  const resolvedInitialTask: AdvancedTaskId = isAdvancedTaskId(initialTask)
    ? initialTask
    : 'segmentation';

  const [loaded, setLoaded] = useState(false);
  const [catalog, setCatalog] = useState<TaskCatalog>({ models: {}, datasets: [] });
  const [config, setConfig] = useState<TaskTrainingDraft>({
    ...INITIAL_TASK_CONFIG,
    name: t(INITIAL_TASK_CONFIG.name),
  });
  const { run, select, current } = useStudioRun<TaskRunDetail>(studioApi, onError);
  const {
    run: study,
    select: selectStudy,
    current: currentStudy,
  } = useStudioRun<TaskStudyRunDetail>(studioApi, onError);
  const { run: child, select: selectChild } = useStudioRun<TaskChildRunDetail>(studioApi, onError);
  const taskHistory = useRunHistory({
    api: studioApi,
    kinds: ['task_train', 'task_study'],
    liveJobs: jobs,
  });
  const [busy, setBusy] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const childBusy = submitting || !!(child && !terminal.includes(child.state));
  const [message, setMessage] = useState('');
  const [textColumn, setTextColumn] = useState('text');
  const [targetColumn, setTargetColumn] = useState('label');
  const [sample, setSample] = useState('');
  const [prediction, setPrediction] = useState<TaskPredictionResult | null>(null);
  const [predictPreviewUrl, setPredictPreviewUrl] = useState<string | null>(null);
  const [rates, setRates] = useState('0.001, 0.0003');
  const [seriesValue, setSeriesValue] = useState('value');
  const [seriesTime, setSeriesTime] = useState('');
  const [seriesWindow, setSeriesWindow] = useState(16);
  const [seriesHorizon, setSeriesHorizon] = useState(1);

  function selectTraining(id: string, initial: TaskRunDetail | null = null) {
    select(id, initial);
    selectChild('');
    setSubmitting(false);
    setMessage('');
    setPrediction(null);
    setPredictPreviewUrl(null);
    setSample('');
  }

  async function submitChild(
    action: 'predict' | 'predict-file' | 'evaluate' | 'export',
    body: unknown = {},
  ) {
    if (childBusy || !run || !current()) return;
    setSubmitting(true);
    setMessage('');
    if (action.startsWith('predict')) setPrediction(null);
    try {
      const job = await api<TaskChildRunDetail>('/tasks/' + run.id + '/' + action, body);
      if (!current()) return;
      if (job.parent_id !== run.id) throw Error('RUN_ID_MISMATCH');
      selectChild(job.id, job);
    } catch (error) {
      if (current()) onError(error);
    } finally {
      if (current()) setSubmitting(false);
    }
  }

  useEffect(() => {
    return () => {
      if (predictPreviewUrl) URL.revokeObjectURL(predictPreviewUrl);
    };
  }, [predictPreviewUrl]);

  const act = async (fn: () => Promise<void>, relevant = () => true) => {
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      if (relevant()) onError(e);
    } finally {
      setBusy(false);
    }
  };

  const completedImportCount = jobs.filter(
    (j) =>
      (j.kind === 'task_import' || j.kind === 'benchmark_download') && j.state === 'COMPLETED',
  ).length;

  useEffect(() => {
    api<TaskCatalog>('/tasks/catalog')
      .then((c) => {
        setCatalog(c);
        setConfig((prev) =>
          !loaded
            ? {
                ...prev,
                task: resolvedInitialTask,
                model: c.models[resolvedInitialTask]?.[0] || prev.model,
                dataset_id: c.datasets.find((d) => d.task === resolvedInitialTask)?.id || '',
              }
            : {
                ...prev,
                dataset_id:
                  prev.dataset_id || c.datasets.find((d) => d.task === prev.task)?.id || '',
              },
        );
        setLoaded(true);
      })
      .catch(onError);
  }, [completedImportCount]);

  useEffect(() => {
    if (!child || !run || child.parent_id !== run.id || !terminal.includes(child.state)) return;
    if (child.state !== 'COMPLETED') {
      setMessage(t('Tác vụ chưa hoàn tất: ') + (child.error || child.state));
      return;
    }
    if (child.kind === 'task_predict') {
      setPrediction((child.result as TaskPredictionResult | null) ?? null);
    }
    if (child.kind === 'task_export') setMessage(t('Bộ Python độc lập đã sẵn sàng.'));
    if (child.kind === 'task_evaluate') {
      setMessage(t('Đã đánh giá trên tập test riêng.'));
      select(run.id, {
        ...run,
        test_evaluation: (child.result as TaskEvaluationMetrics | null) ?? null,
      });
    }
  }, [child]);

  const availability = checkModelAvailability(config.model, catalog.capabilities);
  const missingEngine = !availability.available;
  const datasets = catalog.datasets.filter((d) => d.task === config.task);
  const dataset = datasets.find((d) => d.id === config.dataset_id);
  const active = !!(run && !terminal.includes(run.state));

  const completedExport =
    !!run?.export_ready ||
    (child?.kind === 'task_export' && child.parent_id === run?.id && child.state === 'COMPLETED') ||
    jobs.some(
      (j) => j.kind === 'task_export' && j.parent_id === run?.id && j.state === 'COMPLETED',
    );

  function chooseTask(task: AdvancedTaskId) {
    selectTraining('');
    selectStudy('');
    setConfig((prev) => ({
      ...prev,
      task,
      metrics: [],
      primary_metric: null,
      loss: 'auto',
      loss_code: '',
      pretrained: false,
      freeze_backbone: false,
      pretrained_path: '',
      hf_model: '',
      hf_revision: 'main',
      metric_formulas: {},
      metric_code: '',
      model: catalog.models[task]?.[0] || '',
      dataset_id: catalog.datasets.find((d) => d.task === task)?.id || '',
      batch_size: task === 'detection' ? 1 : 4,
    }));
  }

  const expectedWindow =
    run?.spec?.config?.series_scaler?.window ?? run?.spec?.dataset?.source?.window ?? seriesWindow;

  if (!loaded) {
    return (
      <div className="content">
        <h1>{t('Huấn luyện theo bài toán')}</h1>
        <section className="card" role="status">
          {t('Đang đọc danh sách mô hình và dataset…')}
        </section>
      </div>
    );
  }

  return (
    <div className="content task-studio">
      <div className="page-heading">
        <div>
          <div className="eyebrow">PYTORCH</div>
          <h1>{t('Huấn luyện theo bài toán')}</h1>
          <p className="subtitle">
            {t('Chọn dữ liệu, cấu hình mô hình và theo dõi kết quả trên máy của bạn.')}
          </p>
        </div>
        <button className="secondary" onClick={onSetup}>
          {t('Môi trường & GPU')}
        </button>
      </div>

      {missingEngine && (
        <div className="banner warning">
          <span>
            {availability.needsNlp || availability.needsPeft
              ? txt(
                  'Mô hình BERT/GPT/LoRA cần môi trường NLP với Transformers/PEFT. Các mô hình BiGRU, Transformer Encoder, Causal GRU và Seq2seq GRU vẫn chạy offline với PyTorch CPU.',
                  'BERT/GPT/LoRA models require the NLP environment (Transformers/PEFT). BiGRU, Transformer Encoder, Causal GRU and Seq2seq GRU work offline on PyTorch CPU.',
                )
              : t('Chuẩn bị môi trường PyTorch trước khi train.')}
          </span>
          <button className="secondary" onClick={onSetup}>
            {t('Mở cài đặt môi trường')}
          </button>
        </div>
      )}

      <div className="task-layout">
        <TaskConfigForm
          api={api}
          account={account}
          busy={busy}
          active={active}
          missingEngine={missingEngine}
          needsNlp={availability.needsNlp}
          catalog={catalog}
          config={config}
          setConfig={setConfig}
          datasets={datasets}
          dataset={dataset}
          jobs={jobs}
          study={study}
          selectStudy={selectStudy}
          currentStudy={currentStudy}
          rates={rates}
          setRates={setRates}
          textColumn={textColumn}
          setTextColumn={setTextColumn}
          targetColumn={targetColumn}
          setTargetColumn={setTargetColumn}
          seriesValue={seriesValue}
          setSeriesValue={setSeriesValue}
          seriesTime={seriesTime}
          setSeriesTime={setSeriesTime}
          seriesWindow={seriesWindow}
          setSeriesWindow={setSeriesWindow}
          seriesHorizon={seriesHorizon}
          setSeriesHorizon={setSeriesHorizon}
          chooseTask={chooseTask}
          onTrainSubmit={() =>
            void act(async () => {
              const job = await api<TaskRunDetail>('/tasks/train', config);
              if (current()) selectTraining(job.id, job);
            }, current)
          }
          onMessage={setMessage}
          onError={onError}
          act={act}
        />

        <TaskResultsPanel
          api={api}
          run={run}
          fallbackName={config.name}
          active={active}
          busy={busy}
          childBusy={childBusy}
          completedExport={completedExport}
          message={message}
          expectedWindow={expectedWindow}
          sample={sample}
          setSample={setSample}
          prediction={prediction}
          clearPrediction={() => setPrediction(null)}
          predictPreviewUrl={predictPreviewUrl}
          setPredictPreviewUrl={setPredictPreviewUrl}
          savedJobs={taskHistory.items}
          historyTotal={taskHistory.total}
          historyHasMore={taskHistory.hasMore}
          historyLoading={taskHistory.loading}
          historyLoadingMore={taskHistory.loadingMore}
          historyError={taskHistory.error}
          onLoadMoreHistory={() => void taskHistory.loadMore()}
          onRetryHistory={() => void taskHistory.refresh()}
          onSubmitChild={submitChild}
          onSelectTraining={(id) => selectTraining(id)}
          onSelectStudy={(id) => selectStudy(id)}
          onError={onError}
          act={act}
        />
      </div>
    </div>
  );
}
