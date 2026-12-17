import React, { useRef } from 'react';
import { Upload } from 'lucide-react';
import { getLanguage, t } from '../i18n';
import { terminal } from '../jobLabels';
import type {
  AdvancedTaskId,
  RunSummary,
  TaskCatalog,
  TaskDatasetEntry,
  TaskTrainingDraft,
} from '../types';
import type { Api } from '../workspace/contracts';
import {
  DEMO_SUPPORTED_TASKS,
  formatValidationMessage,
  validateDatasetUpload,
  validateSeriesImport,
} from './validation';

export interface TaskDatasetImportProps {
  api: Api;
  account: boolean;
  busy: boolean;
  catalog: TaskCatalog;
  config: TaskTrainingDraft;
  datasets: TaskDatasetEntry[];
  dataset: TaskDatasetEntry | undefined;
  jobs: RunSummary[];
  textColumn: string;
  setTextColumn: (value: string) => void;
  targetColumn: string;
  setTargetColumn: (value: string) => void;
  seriesValue: string;
  setSeriesValue: (value: string) => void;
  seriesTime: string;
  setSeriesTime: (value: string) => void;
  seriesWindow: number;
  setSeriesWindow: (value: number) => void;
  seriesHorizon: number;
  setSeriesHorizon: (value: number) => void;
  onSelectDataset: (datasetId: string) => void;
  onMessage: (message: string) => void;
  onError: (error: unknown) => void;
  act: (fn: () => Promise<void>, relevant?: () => boolean) => Promise<void>;
}

function buildManifestExample(task: AdvancedTaskId) {
  const sampleRow =
    task === 'time_series'
      ? { values: [1.0, 2.0, 3.0, 4.0], target: 5.0, label: 0 }
      : task.startsWith('text_')
        ? {
            ...(task === 'text_generation' ? { target_text: 'Target output for seq2seq' } : {}),
            text: t('Nội dung văn bản'),
            label: 0,
          }
        : task === 'audio_classification'
          ? { audio: 'audio/sample.wav', label: 0 }
          : task === 'segmentation'
            ? { image: 'images/sample.png', mask: 'masks/sample.png', label: 1 }
            : task === 'detection'
              ? { image: 'images/sample.png', boxes: [[10, 20, 80, 100]], label: 1 }
              : { image: 'images/sample.png', label: 0 };

  return {
    format: 'neurostudio.task-dataset.v1',
    name: t('Dữ liệu của tôi'),
    task,
    labels:
      task === 'time_series'
        ? ['forecast']
        : task === 'detection' || task === 'segmentation'
          ? ['background', 'object']
          : ['A', 'B'],
    splits: {
      train: [sampleRow],
      validation: [],
      test: [],
    },
  };
}

export function TaskDatasetImport({
  api,
  account,
  busy,
  catalog,
  config,
  datasets,
  dataset,
  jobs,
  textColumn,
  setTextColumn,
  targetColumn,
  setTargetColumn,
  seriesValue,
  setSeriesValue,
  seriesTime,
  setSeriesTime,
  seriesWindow,
  setSeriesWindow,
  seriesHorizon,
  setSeriesHorizon,
  onSelectDataset,
  onMessage,
  onError,
  act,
}: TaskDatasetImportProps) {
  const en = getLanguage() === 'en';
  const txt = (vi: string, english: string) => (en ? english : vi);
  const upload = useRef<HTMLInputElement>(null);

  const importRunning = jobs.some((j) => j.kind === 'task_import' && !terminal.includes(j.state));
  const benchmarkRunning = jobs.some(
    (j) => j.kind === 'benchmark_download' && !terminal.includes(j.state),
  );

  return (
    <>
      <label>
        Dataset
        <select
          aria-label="Dataset"
          value={config.dataset_id}
          onChange={(e) => onSelectDataset(e.target.value)}
          required
        >
          <option value="">{t('Chọn dữ liệu…')}</option>
          {datasets.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </label>

      {dataset?.source && (
        <details>
          <summary>{t('Nguồn dữ liệu')}</summary>
          <pre>{JSON.stringify(dataset.source, null, 2)}</pre>
        </details>
      )}
      {dataset && (
        <p className="fine">
          Train {dataset.counts?.train?.toLocaleString()} · Validation{' '}
          {dataset.counts?.validation?.toLocaleString()} · Test{' '}
          {dataset.counts?.test?.toLocaleString()} ·{' '}
          {config.task === 'time_series'
            ? txt(
                `cửa sổ dự báo (window ${dataset.source?.window ?? '?'}, horizon ${dataset.source?.horizon ?? 1})`,
                `forecast windows (window ${dataset.source?.window ?? '?'}, horizon ${dataset.source?.horizon ?? 1})`,
              )
            : `${dataset.labels.length} ${t('lớp')} (${dataset.labels.slice(0, 8).join(', ')}${dataset.labels.length > 8 ? '…' : ''})`}
        </p>
      )}

      {DEMO_SUPPORTED_TASKS.has(config.task) && (
        <button
          type="button"
          className="secondary"
          disabled={busy || importRunning}
          onClick={() =>
            void act(async () => {
              await api('/tasks/demo/' + config.task, {});
              onMessage(t('Đang chuẩn bị demo. Dataset sẽ xuất hiện sau khi kiểm tra.'));
            })
          }
        >
          {t('Tạo dữ liệu demo offline')}
        </button>
      )}

      {config.task === 'time_series' && (
        <details open>
          <summary>{txt('Nhập CSV chuỗi thời gian', 'Import chronological CSV')}</summary>
          <label>
            {txt('Cột giá trị', 'Value column')}
            <input value={seriesValue} onChange={(e) => setSeriesValue(e.target.value)} />
          </label>
          <label>
            {txt('Cột thời gian (tùy chọn)', 'Time column (optional)')}
            <input value={seriesTime} onChange={(e) => setSeriesTime(e.target.value)} />
          </label>
          <label>
            {txt('Độ dài cửa sổ (window)', 'Input window')}
            <input
              type="number"
              min={2}
              max={256}
              value={seriesWindow}
              onChange={(e) => setSeriesWindow(Number(e.target.value))}
            />
          </label>
          <label>
            {txt('Bước dự báo (horizon)', 'Forecast horizon')}
            <input
              type="number"
              min={1}
              max={256}
              value={seriesHorizon}
              onChange={(e) => setSeriesHorizon(Number(e.target.value))}
            />
          </label>
          <input
            aria-label="Time-series CSV"
            type="file"
            accept=".csv"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = '';
              if (!file) return;
              const check = validateSeriesImport(file.name, seriesValue, seriesWindow, seriesHorizon);
              if (!check.ok) {
                onError(new Error(`${check.code}: ${formatValidationMessage(check, en)}`));
                return;
              }
              const data = new FormData();
              data.set('file', file);
              data.set('value_column', seriesValue);
              data.set('time_column', seriesTime);
              data.set('window', String(seriesWindow));
              data.set('horizon', String(seriesHorizon));
              void act(async () => {
                await api('/tasks/series/import', data);
                onMessage(
                  txt(
                    'Đang tạo tập train/validation/test theo thời gian (70/15/15).',
                    'Preparing chronological train/validation/test splits.',
                  ),
                );
              });
            }}
          />
          <p className="fine">
            {txt(
              'Chia theo thứ tự thời gian 70/15/15. Các cửa sổ không vượt ranh giới tập. Scaler chỉ fit trên train.',
              'Chronological 70/15/15 split. Windows do not overlap split boundaries. Scaler fits training windows only.',
            )}
          </p>
        </details>
      )}

      <input
        ref={upload}
        type="file"
        accept={config.task === 'text_classification' ? '.zip,.csv' : '.zip'}
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = '';
          if (!file) return;
          const check = validateDatasetUpload(config.task, file.name, textColumn, targetColumn);
          if (!check.ok) {
            onError(new Error(`${check.code}: ${formatValidationMessage(check, en)}`));
            return;
          }
          const data = new FormData();
          data.append('file', file);
          data.append('text_column', textColumn);
          data.append('target_column', targetColumn);
          void act(async () => {
            await api('/tasks/datasets/import', data);
            onMessage(
              t('Đang kiểm tra và nhập dataset. Dữ liệu hợp lệ sẽ xuất hiện trong danh sách.'),
            );
          });
        }}
      />
      {config.task !== 'time_series' && (
        <button
          type="button"
          className="secondary spaced"
          disabled={busy}
          onClick={() => upload.current?.click()}
        >
          <Upload size={15} />
          {config.task === 'text_classification' ? t('Nhập CSV hoặc ZIP') : t('Nhập dataset ZIP')}
        </button>
      )}

      {config.task === 'text_classification' && (
        <details className="spaced">
          <summary>{t('Nhập CSV văn bản')}</summary>
          <p className="fine">
            {t(
              'Chọn CSV có header. Mỗi dòng chứa văn bản và nhãn; cần ít nhất 4 văn bản khác nhau cho mỗi lớp. Ứng dụng tạo ba tập riêng và bỏ dòng trùng.',
            )}
          </p>
          <label>
            {t('Cột văn bản')}
            <input
              aria-label={t('Cột văn bản')}
              value={textColumn}
              onChange={(e) => setTextColumn(e.target.value)}
            />
          </label>
          <label>
            {t('Cột nhãn')}
            <input
              aria-label={t('Cột nhãn')}
              value={targetColumn}
              onChange={(e) => setTargetColumn(e.target.value)}
            />
          </label>
        </details>
      )}

      {config.task === 'image_classification' && (catalog.images?.length ?? 0) > 0 && (
        <details className="spaced">
          <summary>{t('Dùng bộ ảnh đã nhập')}</summary>
          {(catalog.images || []).map((d) => (
            <button
              key={d.id}
              type="button"
              className="task-run"
              disabled={busy}
              onClick={() =>
                void act(async () => {
                  await api('/tasks/datasets/from-images/' + d.id, {});
                  onMessage(
                    t('Đang tạo ba tập từ bộ ảnh. Dataset sẽ xuất hiện sau khi kiểm tra.'),
                  );
                })
              }
            >
              {d.name}
            </button>
          ))}
        </details>
      )}

      {(config.task === 'image_reconstruction' || config.task === 'text_generation') && (
        <details className="spaced" open>
          <summary>{t('Dùng dữ liệu hiện có')}</summary>
          <p>{t('Giữ nguyên ba tập dữ liệu; tạo bản riêng cho bài toán mới.')}</p>
          {catalog.datasets
            .filter(
              (d) =>
                d.task ===
                (config.task === 'image_reconstruction'
                  ? 'image_classification'
                  : 'text_classification'),
            )
            .map((d) => (
              <button
                type="button"
                className="task-run"
                key={d.id}
                disabled={busy}
                onClick={() =>
                  void act(async () => {
                    await api('/tasks/datasets/adapt/' + d.id, { task: config.task });
                    onMessage(t('Đang chuẩn bị dữ liệu.'));
                  })
                }
              >
                {d.name}
              </button>
            ))}
        </details>
      )}

      {!account && (
        <details className="spaced">
          <summary>{t('Tải dataset mẫu')}</summary>
          <p className="fine">
            {t('Lưu trên máy này:')} {catalog.benchmark_directory}
          </p>
          {(catalog.benchmarks || [])
            .filter((b) => b.tasks.includes(config.task))
            .map((b) => (
              <div key={b.id} className="setup-choice">
                <strong>{b.name}</strong>
                <p className="fine">
                  {t('Khoảng')} {b.size_mb} MB · {b.terms}
                </p>
                <button
                  type="button"
                  className="secondary"
                  disabled={busy || benchmarkRunning}
                  onClick={() =>
                    void act(async () => {
                      await api('/tasks/benchmarks/' + b.id + '/download', {});
                      onMessage(t('Đang tải dataset. Chọn dữ liệu sau khi tác vụ hoàn tất.'));
                    })
                  }
                >
                  {t('Tải dataset')}
                </button>
              </div>
            ))}
        </details>
      )}

      <details className="spaced">
        <summary>{t('Định dạng dữ liệu của bạn')}</summary>
        <p className="fine">
          {config.task === 'time_series'
            ? txt(
                'Chuỗi thời gian dùng CSV gồm cột giá trị số (và cột thời gian tùy chọn). Phần bên dưới là cấu trúc JSON nội bộ được tạo sau khi nhập CSV.',
                'Time-series forecasting imports a numeric CSV directly. Below is the internal JSON structure generated from your CSV.',
              )
            : t(
                'ZIP tối đa 100 MB, chứa manifest.json ở gốc và các file ảnh/WAV bên trong. Manifest khai báo nhãn và ba tập riêng. Đường dẫn tính từ manifest; không trỏ ra ngoài dataset.',
              )}
        </p>
        <pre>{JSON.stringify(buildManifestExample(config.task), null, 2)}</pre>
        <p className="fine">
          {t(
            'Điền validation và test bằng các mẫu riêng. Mask: 0 là nền, giá trị khác 0 là đối tượng. Bbox: [x1,y1,x2,y2] trên ảnh gốc. Audio: PCM WAV 16-bit, lấy giây đầu và resample 8 kHz. Văn bản: vocabulary chỉ fit trên train.',
          )}
        </p>
      </details>
    </>
  );
}
