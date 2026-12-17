import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, FlaskConical, LoaderCircle, Play } from 'lucide-react';
import type { StudioApi } from './auth/bootstrap/session';
import { getLanguage } from './i18n';
import { terminal } from './jobLabels';
import { booleanFeature } from './predictionValues';

type Any = any;

export function TabularPredict({
  api,
  run,
  offline = false,
}: {
  api: StudioApi;
  run: Any;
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
  const [result, setResult] = useState<Any>(null);

  useEffect(() => {
    mounted.current = true;
    const initial: Record<string, string> = {};
    const sample = Object.fromEntries(features.map(col => [
      col, dtypes[col] === 'boolean' ? false : dtypes[col] === 'categorical' ? '' : 0,
    ]));
    for (const col of features) initial[col] = String(sample[col]);
    setValues(initial);
    setRawJson(JSON.stringify([sample], null, 2));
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
    if (busy || offline) return;
    setError('');
    setResult(null);
    let payload: Any;
    if (mode === 'json') {
      try {
        payload = JSON.parse(rawJson);
        const rows = Array.isArray(payload) ? payload : [payload];
        if (!rows.length) {
          setError(en ? 'Enter at least one sample.' : 'Cần ít nhất một mẫu.');
          return;
        }
        for (const [index, row] of rows.entries()) {
          const prefix = (en ? 'Sample #' : 'Mẫu #') + (index + 1) + ': ';
          if (!row || typeof row !== 'object' || Array.isArray(row)) {
            setError(prefix + (en ? 'Expected a JSON object.' : 'Cần một đối tượng JSON.'));
            return;
          }
          for (const col of features) {
            if (!Object.prototype.hasOwnProperty.call(row, col)) {
              setError(prefix + (en ? 'Missing column ' : 'Thiếu cột ') + col);
              return;
            }
            const value = row[col];
            if (dtypes[col] === 'boolean') {
              const parsed = booleanFeature(value);
              if (parsed === undefined) {
                setError(prefix + col + (en ? ' requires true or false.' : ' cần true hoặc false.'));
                return;
              }
              row[col] = parsed;
              continue;
            }
            if (value !== null && (typeof value === 'object' ||
                (dtypes[col] === 'numeric' && (typeof value === 'boolean' || !Number.isFinite(Number(value)))))) {
              setError(prefix + (en ? 'Invalid value in ' : 'Giá trị không hợp lệ ở cột ') + col);
              return;
            }
          }
        }
      } catch {
        setError(
          en
            ? 'Invalid JSON. Enter a JSON object or array of records matching all feature columns and try again.'
            : 'JSON không hợp lệ. Hãy nhập một đối tượng hoặc mảng JSON chứa đủ cột đặc trưng rồi thử lại.',
        );
        return;
      }
    } else {
      const row: Record<string, Any> = {};
      for (const col of features) {
        const raw = (values[col] ?? '').trim();
        if (!raw) {
          setError(
            en
              ? `Column "${col}" is empty. Fill in a value for "${col}" and try again.`
              : `Cột "${col}" đang trống. Hãy nhập giá trị cho "${col}" rồi thử lại.`,
          );
          return;
        }
        if (dtypes[col] === 'boolean') {
          row[col] = booleanFeature(raw);
          if (row[col] === undefined) {
            setError(col + (en ? ' requires true or false.' : ' cần true hoặc false.'));
            return;
          }
        } else if (dtypes[col] === 'numeric') {
          const parsed = Number(raw);
          if (!Number.isFinite(parsed)) {
            setError(
              en
                ? `Column "${col}" requires a finite number (received "${raw}"). Fix "${col}" and try again.`
                : `Cột "${col}" cần một số hữu hạn (nhận "${raw}"). Hãy sửa trường "${col}" rồi thử lại.`,
            );
            return;
          }
          row[col] = parsed;
        } else {
          row[col] = raw;
        }
      }
      payload = [row];
    }

    setBusy(true);
    try {
      const job = await api(`/runs/${run.id}/inference`, { sample: payload });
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
          current = await api(`/runs/${job.id}`);
          pause = Math.min(2000, pause + 250);
        } catch (readError: Any) {
          if (!mounted.current) return;
          if (readError?.status >= 400 && readError.status < 500) throw readError;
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
      setResult(current.result);
    } catch (err: Any) {
      if (!mounted.current) return;
      setError(err?.message || String(err));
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
          {result.map((item: Any, index: number) => <div key={index} className="prediction-row">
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
