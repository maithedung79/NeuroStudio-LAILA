import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, FlaskConical, LoaderCircle, Play } from 'lucide-react';
import type { StudioApi } from './auth/bootstrap/session';
import { getLanguage } from './i18n';
import { terminal } from './jobLabels';
import {
  buildFormSamplePayload,
  buildInitialSampleValues,
  readErrorMessage,
  readErrorStatus,
  validateJsonSampleInput,
} from './tabularPredictHelpers';
import type { RunDetail, TabularInferenceItem } from './types';

export function TabularPredict({
  api,
  run,
  offline = false,
}: {
  api: StudioApi;
  run: RunDetail | null;
  offline?: boolean;
}) {
  const en = getLanguage() === 'en';
  const manifest = run?.manifest;
  const features: string[] = manifest?.features || [];
  const dtypes: Record<string, string> = manifest?.feature_dtypes || {};
  const labels: string[] = manifest?.labels || [];
  const isRegression = (run?.evaluation?.task || manifest?.task) === 'regression';
  const [mode, setMode] = useState<'form' | 'json'>('form');
  const [values, setValues] = useState<Record<string, string>>({});
  const [rawJson, setRawJson] = useState('');
  const mounted = useRef(false);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<TabularInferenceItem[] | null>(null);

  useEffect(() => {
    mounted.current = true;
    const initial = buildInitialSampleValues(features, dtypes);
    setValues(initial.values);
    setRawJson(initial.rawJson);
    setError('');
    setResult(null);
    return () => { mounted.current = false; };
  }, [run?.id]);

  const supportsRowPrediction = manifest?.backend === 'sklearn' || (manifest?.input_mode && manifest.input_mode !== 'image');
  if (!run || run.state !== 'COMPLETED' || !supportsRowPrediction || !features.length) {
    return null;
  }

  async function predict(e: React.FormEvent) {
    e.preventDefault();
    if (!run || busy || offline) return;
    setError('');
    setResult(null);
    const checked =
      mode === 'json'
        ? validateJsonSampleInput(rawJson, features, dtypes, en)
        : buildFormSamplePayload(values, features, dtypes, en);
    if (!checked.ok) {
      setError(checked.error);
      return;
    }

    setBusy(true);
    try {
      const job = await api<RunDetail>(`/runs/${run.id}/inference`, { sample: checked.payload });
      let current = job;
      let pause = 250;
      while (!terminal.includes(current.state)) {
        if (!mounted.current) return;
        setStatus(current.state === 'QUEUED'
          ? (en ? 'Queued' : 'Đang chờ trong hàng đợi')
          : (en ? 'Predicting…' : 'Đang dự đoán…'));
        await new Promise(resolve => setTimeout(resolve, pause));
        if (!mounted.current) return;
        try {
          current = await api<RunDetail>(`/runs/${job.id}`);
          pause = Math.min(2000, pause + 250);
        } catch (readError: unknown) {
          if (!mounted.current) return;
          const statusCode = readErrorStatus(readError);
          if (statusCode !== undefined && statusCode >= 400 && statusCode < 500) throw readError;
          setStatus(en ? 'Reconnecting to the existing job…' : 'Đang kết nối lại với tác vụ đã gửi…');
          await new Promise(resolve => setTimeout(resolve, 2000));
        }
      }
      if (!mounted.current) return;
      if (current.id !== job.id || current.parent_id !== run.id) {
        throw new Error(en ? 'Prediction run mismatch.' : 'Dự đoán không thuộc lượt đang xem.');
      }
      if (current.state !== 'COMPLETED') {
        throw new Error(
          current.error ||
            (en ? 'Prediction failed. Check the sample fields and try again.' : 'Dự đoán thất bại. Kiểm tra lại dữ liệu mẫu và thử lại.'),
        );
      }
      setResult(Array.isArray(current.result) ? (current.result as TabularInferenceItem[]) : null);
    } catch (err: unknown) {
      if (!mounted.current) return;
      setError(readErrorMessage(err));
    } finally {
      if (mounted.current) {
        setBusy(false);
        setStatus('');
      }
    }
  }

  return (
    <section className="card tabular-predict" data-run={run.id}>
      <div className="section-head">
        <h3>
          <FlaskConical size={16} /> {en ? 'Predict a new sample' : 'Dự đoán mẫu mới'}
        </h3>
        <div className="row">
          <button
            type="button"
            className={mode === 'form' ? 'secondary' : 'text-btn'}
            disabled={busy}
            aria-pressed={mode === 'form'}
            onClick={() => {
              setResult(null);
              setMode('form');
              setError('');
            }}
          >
            {en ? 'Fields' : 'Ô nhập'}
          </button>
          <button
            type="button"
            className={mode === 'json' ? 'secondary' : 'text-btn'}
            disabled={busy}
            aria-pressed={mode === 'json'}
            onClick={() => {
              setResult(null);
              setMode('json');
              setError('');
            }}
          >
            JSON
          </button>
        </div>
      </div>
      <p className="fine">
        {en
          ? 'Uses the exact fitted preprocessing pipeline and model from this run.'
          : 'Sử dụng đúng bộ tiền xử lý và mô hình đã khớp của lần chạy này.'}
      </p>
      <form onSubmit={predict} noValidate>
        {mode === 'form' ? (
          <div className="form-grid">
            {features.map((col) => (
              <label key={col}>
                <span>
                  {col}{' '}
                  <small className="muted">
                    ({dtypes[col] === 'boolean' ? 'true / false' : dtypes[col] === 'categorical' ? (en ? 'text' : 'chữ') : en ? 'number' : 'số'})
                  </small>
                </span>
                <input
                  aria-label={col}
                  disabled={busy}
                  name={col}
                  type="text"
                  inputMode={dtypes[col] === 'numeric' ? 'decimal' : 'text'}
                  value={values[col] ?? ''}
                  onChange={(e) => setValues((prev) => ({ ...prev, [col]: e.target.value }))}
                />
              </label>
            ))}
          </div>
        ) : (
          <label>
            {en ? 'Sample JSON (object or array)' : 'Mẫu JSON (đối tượng hoặc mảng)'}
            <textarea
              aria-label={en ? 'Sample JSON' : 'Mẫu JSON'}
              disabled={busy}
              rows={5}
              value={rawJson}
              onChange={(e) => setRawJson(e.target.value)}
            />
          </label>
        )}
        <div className="row spaced">
          <button className="primary" type="submit" disabled={busy || offline}>
            {busy ? <LoaderCircle size={15} className="spin" /> : <Play size={15} />}
            {en ? 'Run prediction' : 'Dự đoán mẫu'}
          </button>
        </div>
      </form>
      {busy && <p role="status">{status}</p>}
      {error && (
        <div className="banner error spaced" role="alert">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}
      {Array.isArray(result) && result.length > 0 && (
        <div className="prediction-output spaced" role="status">
          {result.map((item: TabularInferenceItem, index: number) => <div key={index} className="prediction-row">
          <strong>{en ? 'Sample' : 'Mẫu'} #{index + 1}</strong>
          {isRegression ? (
            <p>
              <strong>{en ? 'Predicted value:' : 'Giá trị dự đoán:'}</strong>{' '}
              <code className="predicted-value">{Number(item.value).toFixed(6)}</code>
            </p>
          ) : (
            <>
              <p>
                <strong>{en ? 'Predicted label:' : 'Nhãn dự đoán:'}</strong>{' '}
                <code className="predicted-label">{item.label}</code>
              </p>
              {Array.isArray(item.scores) && (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>{en ? 'Class' : 'Lớp'}</th>
                        <th>{en ? 'Probability' : 'Xác suất'}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {item.scores.map((score: number, idx: number) => (
                        <tr key={idx}>
                          <td>{labels[idx] ?? String(idx)}</td>
                          <td>{score.toFixed(6)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
          </div>)}
        </div>
      )}
    </section>
  );
}
