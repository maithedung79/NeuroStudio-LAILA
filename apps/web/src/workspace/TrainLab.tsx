import React from 'react';
import { StudyPanel } from '../StudyPanel';
import { TrainingSettings } from '../TrainingSettings';
import { t } from '../i18n';
import { statusNames } from '../jobLabels';
import { LineChart, Line, CartesianGrid, XAxis, YAxis, Tooltip } from 'recharts';
import { Activity, Download, Play, RotateCcw, Square, X } from 'lucide-react';
import { Stat, Chart, RunList } from './components';
import type {
  BlockSpec,
  DatasetDescriptor,
  MetricPoint,
  Project,
  RunDetail,
  RunEvent,
  RunSummary,
  SystemStatus,
  ValidationResult,
} from '../types';
import type { RunHistoryState } from '../useRunHistory';
import type { Act, Api } from './contracts';

export interface TrainLabProps {
  api: Api;
  act: Act;
  txt: (vi: string, en: string) => string;
  draft: Project;
  registry: BlockSpec[];
  gpuOptions: number[];
  run: RunDetail | null;
  runBackend: string;
  runTask: string;
  active: boolean;
  metrics: MetricPoint[];
  events: RunEvent[];
  trainJobs: RunSummary[];
  trainHistory: Pick<RunHistoryState, 'total' | 'hasMore' | 'loading' | 'loadingMore' | 'error' | 'loadMore' | 'refresh'>;
  busy: boolean;
  dirty: boolean;
  saving: boolean;
  conflict: boolean;
  workerOffline: boolean;
  modalityMismatch: boolean;
  selectedDataset: DatasetDescriptor | undefined;
  system: SystemStatus | null;
  validation: ValidationResult | null;
  edit: (fn: (project: Project) => void) => void;
  train: (resume?: string) => Promise<void>;
  retryRunJob: (job: RunSummary) => Promise<void>;
  selectExperiment: (id: string) => Promise<void>;
}

export function TrainLab({
  api,
  act,
  txt,
  draft,
  registry,
  gpuOptions,
  run,
  runBackend,
  runTask,
  active,
  metrics,
  events,
  trainJobs,
  trainHistory,
  busy,
  dirty,
  saving,
  conflict,
  workerOffline,
  modalityMismatch,
  selectedDataset,
  system,
  validation,
  edit,
  train,
  retryRunJob,
  selectExperiment,
}: TrainLabProps) {
  const lastMetric = metrics.at(-1);
  const runSummaryDetails = run?.spec
    ? [
        run.spec.project_revision ? `v${run.spec.project_revision}` : null,
        run.spec.project?.backend === 'torch'
          ? 'PyTorch'
          : run.spec.project?.graphs?.find((g) => g.kind === 'model')?.nodes?.[0]?.type,
        run.spec.dataset?.name || run.spec.dataset?.id,
        run.spec.dataset?.split_counts
          ? `${run.spec.dataset.split_counts.train}/${run.spec.dataset.split_counts.validation}/${run.spec.dataset.split_counts.test}`
          : run.spec.project?.data
            ? `${Math.round(run.spec.project.data.train * 100)}/${Math.round(run.spec.project.data.validation * 100)}/${Math.round(run.spec.project.data.test * 100)}%`
            : null,
      ]
        .filter(Boolean)
        .join(' · ')
    : null;

  return (
    <>
      <div className={'training-layout' + (run ? ' has-run' : '')}>
        <TrainingSettings draft={draft} edit={edit} registry={registry} gpus={gpuOptions} workerProfile={system?.engine_profile} acceleratorBackend={system?.accelerator_backend} />
        <div id="training-log" tabIndex={-1} className="training-main">
          <section className="run-status card" role="status">
            <div>
              <span className={'pill ' + (run?.state === 'COMPLETED' ? 'mint' : '')}>
                {run ? t(statusNames[run.state]) : t('SẴN SÀNG HUẤN LUYỆN')}
              </span>
              <h2>{run ? 'Run ' + run.id.slice(0, 8) : t('Chưa có lần huấn luyện')}</h2>
              <p>
                {run?.manifest
                  ? `${run.manifest.effective_device} · ${run.manifest.precision} · seed ${run.manifest.seed}`
                  : t('Chọn cấu hình và nhấn Bắt đầu huấn luyện.')}
              </p>
              {runSummaryDetails && <p className="fine">{runSummaryDetails}</p>}
              {run?.manifest?.fallback_reason && <small>{run.manifest.fallback_reason}</small>}
            </div>
            <span className="run-illustration">
              <Activity size={55} strokeWidth={1} />
            </span>
          </section>
          <div className="stats three">
            <Stat label={runBackend === 'torch' ? 'EPOCH' : t('LẦN FIT')} value={lastMetric?.epoch || '-'} />
            <Stat
              label={runTask === 'regression' ? 'VAL RMSE' : 'VAL ACCURACY'}
              value={
                runTask === 'regression'
                  ? lastMetric?.val_rmse?.toFixed(3) || '-'
                  : lastMetric?.val_accuracy !== undefined
                    ? (lastMetric.val_accuracy * 100).toFixed(1) + '%'
                    : '-'
              }
            />
            <Stat label="SAMPLES / SEC" value={lastMetric?.samples_per_second?.toFixed(0) || '-'} />
            <Stat
              label={t('THỜI GIAN')}
              value={lastMetric?.elapsed !== undefined ? lastMetric.elapsed.toFixed(1) + ' s' : '-'}
            />
            <Stat
              label={t('ETA · ƯỚC TÍNH')}
              value={
                active && lastMetric?.epoch_seconds
                  ? (Math.max(0, (run?.spec.project?.training.epochs ?? lastMetric.epoch) - lastMetric.epoch) * lastMetric.epoch_seconds).toFixed(0) + ' s'
                  : '-'
              }
            />
            <Stat
              label="RAM / VRAM (MB)"
              value={lastMetric?.ram_mb ? lastMetric.ram_mb.toFixed(0) + ' / ' + (lastMetric.vram_mb?.toFixed(0) || 'CPU') : '-'}
            />
          </div>
          {runBackend === 'torch' &&
            (run?.spec?.project?.training?.metrics || draft.training.metrics || [])
              .filter((m) => m !== 'accuracy')
              .map((m) => (
                <section className="card" key={m}>
                  <h3>{m}</h3>
                  <Chart>
                    <LineChart data={metrics.map((e) => ({ ...e, value: e.validation?.[m] }))}>
                      <XAxis dataKey="epoch" />
                      <YAxis domain={['auto', 'auto']} />
                      <Tooltip />
                      <Line dataKey="value" stroke="var(--accent-secondary)" />
                    </LineChart>
                  </Chart>
                </section>
              ))}
          {runBackend === 'torch' && (
            <section className="card">
              <div className="section-head">
                <h3>Learning curves</h3>
                <div className="legend">
                  <span className="green" />
                  Train <span className="orange" />
                  Validation
                </div>
              </div>
              <Chart tall>
                <LineChart data={metrics}>
                  <CartesianGrid strokeDasharray="3 5" vertical={false} stroke="#e6e9e4" />
                  <XAxis dataKey="epoch" fontSize={11} />
                  <YAxis fontSize={11} />
                  <Tooltip />
                  <Line type="monotone" dataKey="train_loss" stroke="var(--accent)" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="val_loss" stroke="var(--accent-secondary)" strokeWidth={2} dot={false} />
                </LineChart>
              </Chart>
              {!metrics.length && (
                <p className="chart-caption">{t('Biểu đồ hiển thị khi có epoch hoàn tất. Không có dữ liệu mô phỏng.')}</p>
              )}
            </section>
          )}
          <section className="card">
            <h3>{runTask === 'regression' ? 'R²' : 'Accuracy'}</h3>
            <Chart>
              <LineChart data={metrics}>
                <CartesianGrid vertical={false} stroke="#e6e9e4" />
                <XAxis dataKey="epoch" fontSize={11} />
                <YAxis domain={runTask === 'regression' ? ['auto', 'auto'] : [0, 1]} fontSize={11} />
                <Tooltip />
                <Line dataKey={runTask === 'regression' ? 'train_r2' : 'train_accuracy'} stroke="var(--accent)" strokeWidth={2} />
                <Line
                  dataKey={runTask === 'regression' ? 'val_r2' : 'val_accuracy'}
                  stroke="var(--accent-secondary)"
                  strokeWidth={2}
                />
              </LineChart>
            </Chart>
          </section>
          {run && (
            <section className="card">
              <div className="row">
                <button className="secondary" disabled={!active} onClick={() => act(() => api('/runs/' + run.id + '/cancel', {}))}>
                  <X size={15} />
                  {t('Hủy')}
                </button>
                {runBackend === 'torch' && (
                  <button className="secondary" disabled={!active} onClick={() => act(() => api('/runs/' + run.id + '/stop', {}))}>
                    <Square size={14} />
                    {t('Dừng sau epoch')}
                  </button>
                )}
                {!active && ['FAILED', 'CANCELLED', 'INTERRUPTED'].includes(run.state) && (
                  <button
                    className="secondary"
                    disabled={
                      busy ||
                      dirty ||
                      saving ||
                      conflict ||
                      !system?.engine_ready ||
                      !validation?.ok ||
                      modalityMismatch ||
                      !selectedDataset
                    }
                    onClick={() => retryRunJob(run)}
                  >
                    <RotateCcw size={15} />
                    {txt('Chạy lại', 'Retry run')}
                  </button>
                )}
                {!active && runBackend === 'torch' && run.state !== 'COMPLETED' && (
                  <button className="secondary" onClick={() => train(run.id)}>
                    <Play size={15} />
                    {t('Tiếp tục checkpoint')}
                  </button>
                )}
                <a className="secondary" href={'/api/v1/runs/' + run.id + '/metrics.csv'}>
                  <Download size={14} />
                  Metrics CSV
                </a>
              </div>
              {!active && runBackend === 'sklearn' && (
                <p className="fine">
                  {txt(
                    'Mô hình scikit-learn huấn luyện trong một bước nên không hỗ trợ dừng/tiếp tục giữa epoch.',
                    'scikit-learn models fit in one pass and do not support mid-epoch checkpoint resume.',
                  )}
                </p>
              )}
              {run.error && (
                <p className="error-text" role="alert">
                  {t(run.error)}
                </p>
              )}
              <details>
                <summary>{t('Nhật ký & cấu hình thực tế')}</summary>
                <pre>{events.map((e) => JSON.stringify(e)).join('\n')}</pre>
                <pre>{JSON.stringify(run.spec, null, 2)}</pre>
              </details>
            </section>
          )}
        </div>
      </div>
      <StudyPanel offline={workerOffline} key={run?.id || 'none'} run={run} draft={draft} act={act} edit={edit} api={api} />
      <RunList
        jobs={trainJobs}
        select={selectExperiment}
        total={trainHistory.total}
        hasMore={trainHistory.hasMore}
        loading={trainHistory.loading}
        loadingMore={trainHistory.loadingMore}
        error={trainHistory.error}
        onLoadMore={() => void trainHistory.loadMore()}
        onRetry={() => void trainHistory.refresh()}
      />
    </>
  );
}
