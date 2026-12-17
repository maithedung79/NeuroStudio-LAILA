import React, { useRef } from 'react';
import { getLanguage, t } from '../i18n';
import type { AdvancedTaskId, TaskPredictionResult, TaskRunDetail } from '../types';
import {
  AUDIO_EXTENSIONS,
  IMAGE_EXTENSIONS,
  formatValidationMessage,
  validatePredictFile,
} from './validation';

export interface TaskPredictPanelProps {
  run: TaskRunDetail;
  busy: boolean;
  childBusy: boolean;
  sample: string;
  setSample: (value: string) => void;
  prediction: TaskPredictionResult | null;
  clearPrediction: () => void;
  predictPreviewUrl: string | null;
  setPredictPreviewUrl: (url: string | null) => void;
  onSubmitPredict: (action: 'predict' | 'predict-file', body: unknown) => Promise<void>;
  onError: (error: unknown) => void;
}

function TextPredictSection({
  task,
  busy,
  childBusy,
  sample,
  setSample,
  clearPrediction,
  onSubmit,
}: {
  task: 'text_classification' | 'text_generation';
  busy: boolean;
  childBusy: boolean;
  sample: string;
  setSample: (value: string) => void;
  clearPrediction: () => void;
  onSubmit: (text: string) => void;
}) {
  const label = task === 'text_generation' ? t('Văn bản đầu vào') : t('Văn bản cần phân loại');
  return (
    <>
      <label>
        {label}
        <textarea
          aria-label={label}
          maxLength={100000}
          disabled={childBusy}
          value={sample}
          onChange={(e) => {
            setSample(e.target.value);
            clearPrediction();
          }}
        />
      </label>
      <button
        className="primary"
        disabled={busy || childBusy || !sample.trim()}
        onClick={() => onSubmit(sample)}
      >
        {task === 'text_generation' ? t('Sinh văn bản') : t('Dự đoán văn bản')}
      </button>
    </>
  );
}

function TimeSeriesPredictSection({
  en,
  busy,
  childBusy,
  series,
  sample,
  setSample,
  clearPrediction,
  onSubmit,
}: {
  en: boolean;
  busy: boolean;
  childBusy: boolean;
  series?: { window?: number; horizon?: number } | null;
  sample: string;
  setSample: (value: string) => void;
  clearPrediction: () => void;
  onSubmit: (text: string) => void;
}) {
  const label = series?.window
    ? en
      ? `Input window (JSON array of ${series.window} numbers)`
      : `Cửa sổ đầu vào (mảng JSON gồm ${series.window} số)`
    : en ? 'Input window (JSON array)' : 'Cửa sổ đầu vào (mảng JSON)';
  const horizon = series?.horizon ?? 1;
  const forecast = horizon > 1
    ? en ? `Forecast value ${horizon} steps ahead` : `Dự báo giá trị sau ${horizon} bước`
    : en ? 'Forecast next value' : 'Dự báo giá trị tiếp theo';
  return (
    <>
      <label>
        {label}
        <textarea
          aria-label={label}
          maxLength={100000}
          disabled={childBusy}
          value={sample}
          onChange={(e) => {
            setSample(e.target.value);
            clearPrediction();
          }}
        />
      </label>
      <button
        className="primary"
        disabled={busy || childBusy || !sample.trim()}
        onClick={() => onSubmit(sample)}
      >
        {forecast}
      </button>
    </>
  );
}

function AudioPredictSection({
  en,
  busy,
  childBusy,
  onSelectFile,
  onError,
}: {
  en: boolean;
  busy: boolean;
  childBusy: boolean;
  onSelectFile: (file: File) => void;
  onError: (error: unknown) => void;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        type="file"
        hidden
        ref={fileInput}
        accept={AUDIO_EXTENSIONS.join(',')}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = '';
          if (!file) return;
          const check = validatePredictFile('audio_classification', file.name);
          if (!check.ok) {
            onError(new Error(`${check.code}: ${formatValidationMessage(check, en)}`));
            return;
          }
          onSelectFile(file);
        }}
      />
      <button
        className="primary"
        disabled={busy || childBusy}
        onClick={() => fileInput.current?.click()}
      >
        {t('Chọn mẫu')} WAV {t('để dự đoán')}
      </button>
    </>
  );
}

function ImagePredictSection({
  task,
  en,
  busy,
  childBusy,
  onSelectFile,
  onError,
}: {
  task: Extract<
    AdvancedTaskId,
    'image_classification' | 'segmentation' | 'detection' | 'image_reconstruction'
  >;
  en: boolean;
  busy: boolean;
  childBusy: boolean;
  onSelectFile: (file: File) => void;
  onError: (error: unknown) => void;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        type="file"
        hidden
        ref={fileInput}
        accept={IMAGE_EXTENSIONS.join(',')}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = '';
          if (!file) return;
          const check = validatePredictFile(task, file.name);
          if (!check.ok) {
            onError(new Error(`${check.code}: ${formatValidationMessage(check, en)}`));
            return;
          }
          onSelectFile(file);
        }}
      />
      <button
        className="primary"
        disabled={busy || childBusy}
        onClick={() => fileInput.current?.click()}
      >
        {t('Chọn mẫu')} {t('ảnh')} {t('để dự đoán')}
      </button>
    </>
  );
}

function PredictionOutputView({
  prediction,
  predictPreviewUrl,
  en,
}: {
  prediction: TaskPredictionResult;
  predictPreviewUrl: string | null;
  en: boolean;
}) {
  const txt = (vi: string, english: string) => (en ? english : vi);
  return (
    <>
      {prediction.forecast && (
        <p className="prediction-result">{prediction.forecast.join(', ')}</p>
      )}
      {prediction.prediction !== undefined && (
        <p className="prediction-result">
          <strong>
            {Array.isArray(prediction.prediction)
              ? prediction.prediction.join(', ')
              : prediction.prediction}
          </strong>
          {prediction.window
            ? ` · window=${prediction.window}, horizon=${prediction.horizon ?? 1}`
            : ''}
        </p>
      )}
      {prediction.text !== undefined && (
        <div className="spaced">
          {prediction.prompt !== undefined && (
            <p className="fine">
              <strong>{txt('Đầu vào', 'Prompt')}:</strong> {prediction.prompt}
            </p>
          )}
          <p className="prediction-result">
            <strong>{txt('Văn bản sinh ra', 'Generated')}:</strong> {prediction.text || '∅'}
          </p>
        </div>
      )}
      {prediction.reconstruction && (
        <div className="spaced">
          <div className="preview-images">
            {predictPreviewUrl && (
              <figure>
                <img src={predictPreviewUrl} alt={txt('Ảnh gốc', 'Original')} />
                <figcaption>{txt('Ảnh gốc', 'Original')}</figcaption>
              </figure>
            )}
            <figure>
              <img src={prediction.reconstruction} alt={txt('Ảnh tái tạo', 'Reconstruction')} />
              <figcaption>{txt('Ảnh tái tạo', 'Reconstruction')}</figcaption>
            </figure>
          </div>
          <p className="fine">
            MSE={prediction.mse?.toFixed(4)}
            {prediction.mae !== undefined ? ` · MAE=${prediction.mae.toFixed(4)}` : ''}
            {prediction.psnr !== undefined ? ` · PSNR=${prediction.psnr.toFixed(2)} dB` : ''}
            {prediction.output_shape ? ` · shape=${JSON.stringify(prediction.output_shape)}` : ''}
          </p>
        </div>
      )}
      {prediction.label && prediction.scores && prediction.scores.length > 0 && (
        <p className="prediction-result">
          <strong>{prediction.label}</strong> ·{' '}
          {(Math.max(...prediction.scores) * 100).toFixed(1)}%
        </p>
      )}
      {prediction.audio && (
        <p className="fine">
          WAV {prediction.audio.sample_rate_hz} Hz · {prediction.audio.channels} ch ·{' '}
          {txt('dùng', 'used')} {prediction.audio.used_seconds}s @ {prediction.audio.resampled_hz}{' '}
          Hz
        </p>
      )}
      <details>
        <summary>{t('Kết quả chi tiết')}</summary>
        <pre>{JSON.stringify(prediction, null, 2)}</pre>
      </details>
    </>
  );
}

export function TaskPredictPanel({
  run,
  busy,
  childBusy,
  sample,
  setSample,
  prediction,
  clearPrediction,
  predictPreviewUrl,
  setPredictPreviewUrl,
  onSubmitPredict,
  onError,
}: TaskPredictPanelProps) {
  const en = getLanguage() === 'en';
  const task = run.spec?.config?.task;
  if (!task || run.state !== 'COMPLETED') return null;

  const submitFile = (file: File) => {
    if (task === 'image_reconstruction') {
      setPredictPreviewUrl(URL.createObjectURL(file));
    } else {
      setPredictPreviewUrl(null);
    }
    const data = new FormData();
    data.append('file', file);
    void onSubmitPredict('predict-file', data);
  };

  return (
    <section className="card">
      <h2>{t('Thử dữ liệu mới')}</h2>
      {task === 'time_series' ? (
        <TimeSeriesPredictSection
          en={en}
          busy={busy}
          childBusy={childBusy}
          series={run.manifest?.series_input ?? run.spec?.config?.series_scaler ?? run.spec?.dataset?.source}
          sample={sample}
          setSample={setSample}
          clearPrediction={clearPrediction}
          onSubmit={(text) => void onSubmitPredict('predict', { text })}
        />
      ) : task === 'text_classification' || task === 'text_generation' ? (
        <TextPredictSection
          task={task}
          busy={busy}
          childBusy={childBusy}
          sample={sample}
          setSample={setSample}
          clearPrediction={clearPrediction}
          onSubmit={(text) => void onSubmitPredict('predict', { text })}
        />
      ) : task === 'audio_classification' ? (
        <AudioPredictSection
          en={en}
          busy={busy}
          childBusy={childBusy}
          onSelectFile={submitFile}
          onError={onError}
        />
      ) : (
        <ImagePredictSection
          task={task}
          en={en}
          busy={busy}
          childBusy={childBusy}
          onSelectFile={submitFile}
          onError={onError}
        />
      )}

      {prediction && (
        <PredictionOutputView
          prediction={prediction}
          predictPreviewUrl={predictPreviewUrl}
          en={en}
        />
      )}
    </section>
  );
}
