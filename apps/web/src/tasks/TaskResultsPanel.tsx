import React from 'react';
import { Download, Square } from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { getLanguage, t } from '../i18n';
import { statusNames } from '../jobLabels';
import { TaskPreview } from '../TaskPreview';
import type { RunSummary, TaskPredictionResult, TaskRunDetail } from '../types';
import type { Api } from '../workspace/contracts';
import { TaskPredictPanel } from './TaskPredictPanel';

export interface TaskResultsPanelProps {
  api: Api;
  run: TaskRunDetail | null;
  fallbackName: string;
  active: boolean;
  busy: boolean;
  childBusy: boolean;
  completedExport: boolean;
  message: string;
  expectedWindow: number;
  sample: string;
  setSample: (value: string) => void;
  prediction: TaskPredictionResult | null;
  clearPrediction: () => void;
  predictPreviewUrl: string | null;
  setPredictPreviewUrl: (url: string | null) => void;
  jobs: RunSummary[];
  onSubmitChild: (
    action: 'predict' | 'predict-file' | 'evaluate' | 'export',
    body?: unknown,
  ) => Promise<void>;
  onSelectTraining: (id: string) => void;
  onSelectStudy: (id: string) => void;
  onError: (error: unknown) => void;
  act: (fn: () => Promise<void>, relevant?: () => boolean) => Promise<void>;
}

export function TaskResultsPanel({
  api,
  run,
  fallbackName,
  active,
  busy,
  childBusy,
  completedExport,
  message,
  expectedWindow,
  sample,
  setSample,
  prediction,
  clearPrediction,
  predictPreviewUrl,
  setPredictPreviewUrl,
  jobs,
  onSubmitChild,
  onSelectTraining,
  onSelectStudy,
  onError,
  act,
}: TaskResultsPanelProps) {
  const en = getLanguage() === 'en';
  const txt = (vi: string, english: string) => (en ? english : vi);
  const metric = run?.test_evaluation || run?.evaluation;
  const savedTaskJobs = jobs.filter((j) => j.kind === 'task_train' || j.kind === 'task_study');
  const history = run?.history || [];
  const watchedMetrics = run?.spec?.config?.metrics || [];

  return (
    <div className="task-results">
      <section className="card">
        <h2>{t('Kết quả huấn luyện')}</h2>
        {!run ? (
          <p>{t('Chọn dataset và bắt đầu, hoặc mở một lần chạy đã lưu bên dưới.')}</p>
        ) : (
          <>
            <div className="section-head">
              <div>
                <strong>{run.spec?.config?.name || fallbackName}</strong>
                <p>
                  {t(statusNames[run.state] || run.state)} ·{' '}
                  {run.manifest?.effective_device || t('Đang kiểm tra thiết bị')}
                </p>
              </div>
              {active && (
                <button
                  type="button"
                  className="secondary"
                  onClick={() =>
                    void act(async () => {
                      await api('/runs/' + run.id + '/cancel', {});
                    })
                  }
                >
                  <Square size={14} />
                  {t('Hủy')}
                </button>
              )}
            </div>

            {run.error && (
              <div className="banner error" role="alert">
                {run.error}
              </div>
            )}
            {run.manifest?.fallback_reason && (
              <p className="fine">CPU fallback: {t(run.manifest.fallback_reason)}</p>
            )}
            {run.manifest?.subset && (
              <p className="banner warning">
                {t(
                  'Lần chạy dùng một phần dữ liệu để kiểm tra cấu hình. Kết quả này chưa đại diện cho toàn bộ dataset.',
                )}
              </p>
            )}
            {run.manifest?.audio_audit && (
              <p className="fine">
                {txt(
                  `Audio: tần số nguồn ${run.manifest.audio_audit.sample_rates_hz.join('/')} Hz (${run.manifest.audio_audit.channels.join('/')} kênh) → gộp 1 kênh, cắt/pad ${run.manifest.audio_audit.used_seconds}s đầu @ ${run.manifest.audio_audit.resampled_hz} Hz.`,
                  `Audio: source ${run.manifest.audio_audit.sample_rates_hz.join('/')} Hz (${run.manifest.audio_audit.channels.join('/')} ch) -> mono, first ${run.manifest.audio_audit.used_seconds}s @ ${run.manifest.audio_audit.resampled_hz} Hz.`,
                )}
              </p>
            )}

            {history.length > 0 && (
              <>
                <h3>{t('Loss trên train')}</h3>
                <div style={{ height: 220 }}>
                  <ResponsiveContainer>
                    <AreaChart data={history}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="epoch" />
                      <YAxis />
                      <Tooltip />
                      <Area
                        dataKey="train_loss"
                        name="Train loss"
                        stroke="var(--accent)"
                        fill="var(--accent-soft)"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
                <p className="fine">
                  {run.manifest?.trainable_parameters?.toLocaleString()}{' '}
                  {t('tham số train · Peak VRAM')} {run.manifest?.peak_vram_mb?.toFixed(1)} MB
                </p>
              </>
            )}

            {history.length > 0 &&
              watchedMetrics.map((name) => (
                <section className="card" key={name}>
                  <h3>
                    {name}
                    {name === run.spec?.config?.primary_metric ? ' - Primary' : ''}
                  </h3>
                  <div style={{ height: 180 }}>
                    <ResponsiveContainer>
                      <AreaChart
                        data={history.map((point) => ({
                          epoch: point.epoch,
                          value: point.validation?.[name],
                        }))}
                      >
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="epoch" />
                        <YAxis domain={['auto', 'auto']} />
                        <Tooltip />
                        <Area
                          dataKey="value"
                          name={name}
                          stroke="var(--accent-secondary)"
                          fill="var(--accent-soft)"
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </section>
              ))}

            {metric && (
              <>
                <h3>{run.test_evaluation ? t('Tập test độc lập') : t('Tập validation')}</h3>
                <div className="metrics-grid">
                  {Object.entries(metric)
                    .filter((entry): entry is [string, number] => typeof entry[1] === 'number')
                    .map(([key, value]) => (
                      <div className="metric" key={key}>
                        <small>{key.toUpperCase()}</small>
                        <strong>{value.toFixed(Number.isInteger(value) ? 0 : 4)}</strong>
                      </div>
                    ))}
                </div>
              </>
            )}

            {run.state === 'COMPLETED' && (
              <>
                <div className="row spaced">
                  <button
                    className="secondary"
                    disabled={busy || childBusy}
                    onClick={() => void onSubmitChild('evaluate')}
                  >
                    {t('Đánh giá trên test')}
                  </button>
                  <button
                    className="secondary"
                    disabled={busy || childBusy}
                    onClick={() => void onSubmitChild('export')}
                  >
                    <Download size={15} />
                    {t('Xuất Python độc lập')}
                  </button>
                  {completedExport && (
                    <a className="primary" href={'/api/v1/runs/' + run.id + '/download'}>
                      {t('Tải ZIP')}
                    </a>
                  )}
                </div>
                <p className="fine">
                  {txt(
                    'Các tác vụ Task Studio lưu trọng số tốt nhất khi kết thúc; hiện chưa hỗ trợ tiếp tục checkpoint giữa chừng (hỗ trợ tại ModelGraph).',
                    'Task Studio saves the best checkpoint on completion; mid-run checkpoint resume is supported in ModelGraph.',
                  )}
                </p>
              </>
            )}
          </>
        )}
        {message && <p role="status">{message}</p>}
      </section>

      <TaskPreview run={run} />

      {run && (
        <TaskPredictPanel
          run={run}
          busy={busy}
          childBusy={childBusy}
          expectedWindow={expectedWindow}
          sample={sample}
          setSample={setSample}
          prediction={prediction}
          clearPrediction={clearPrediction}
          predictPreviewUrl={predictPreviewUrl}
          setPredictPreviewUrl={setPredictPreviewUrl}
          onSubmitPredict={(action, body) => onSubmitChild(action, body)}
          onError={onError}
        />
      )}

      <section className="card">
        <h2>{t('Lần chạy đã lưu')}</h2>
        {savedTaskJobs.length === 0 ? (
          <p>{t('Chưa có lần chạy nào.')}</p>
        ) : (
          savedTaskJobs.map((j) => (
            <button
              key={j.id}
              className="task-run"
              onClick={() => {
                if (j.kind === 'task_study') {
                  onSelectStudy(j.id);
                  return;
                }
                onSelectTraining(j.id);
              }}
            >
              <span>
                {j.name || j.id.slice(0, 8)} ·{' '}
                {new Date(j.created * 1000).toLocaleString(
                  document.documentElement.lang === 'vi' ? 'vi-VN' : 'en-US',
                )}
              </span>
              <strong>{t(statusNames[j.state] || j.state)}</strong>
            </button>
          ))
        )}
      </section>
    </div>
  );
}
