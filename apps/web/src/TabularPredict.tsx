import React, { useEffect, useState } from 'react';
import { AlertCircle, FlaskConical, LoaderCircle, Play } from 'lucide-react';
import type { StudioApi } from './auth/bootstrap/session';
import { getLanguage } from './i18n';
import { terminal } from './jobLabels';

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
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<Any>(null);

  useEffect(() => {
    const initial: Record<string, string> = {};
    for (const col of features) initial[col] = dtypes[col] === 'categorical' ? '' : '0';
    setValues(initial);
    setRawJson(
      JSON.stringify(
        [Object.fromEntries(features.map((col) => [col, dtypes[col] === 'categorical' ? '' : 0]))],
        null,
        2,
      ),
    );
    setError('');
    setResult(null);
  }, [run?.id]);

  if (!run || run.state !== 'COMPLETED' || manifest?.backend !== 'sklearn' || !features.length) {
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
        if (dtypes[col] === 'numeric') {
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
      for (let i = 0; i < 120; i++) {
        current = await api(`/runs/${job.id}`);
        if (terminal.includes(current.state)) break;
        await new Promise((resolve) => setTimeout(resolve, 250));
      }
      if (current.state !== 'COMPLETED') {
        throw new Error(
          current.error ||
            (en ? 'Prediction failed. Check the sample fields and try again.' : 'Dự đoán thất bại. Kiểm tra lại dữ liệu mẫu và thử lại.'),
        );
      }
      setResult(current.result);
    } catch (err: Any) {
      setError(err?.message || String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card tabular-predict">
      <div className="section-head">
        <h3>
          <FlaskConical size={16} /> {en ? 'Predict a new sample' : 'Dự đoán mẫu mới'}
        </h3>
        <div className="row">
          <button
            type="button"
            className={mode === 'form' ? 'secondary' : 'text-btn'}
            aria-pressed={mode === 'form'}
            onClick={() => {
              setMode('form');
              setError('');
            }}
          >
            {en ? 'Fields' : 'Ô nhập'}
          </button>
          <button
            type="button"
            className={mode === 'json' ? 'secondary' : 'text-btn'}
            aria-pressed={mode === 'json'}
            onClick={() => {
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
                    ({dtypes[col] === 'categorical' ? (en ? 'text' : 'chữ') : en ? 'number' : 'số'})
                  </small>
                </span>
                <input
                  aria-label={col}
                  name={col}
                  type="text"
                  inputMode={dtypes[col] === 'categorical' ? 'text' : 'decimal'}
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
      {error && (
        <div className="banner error spaced" role="alert">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}
      {Array.isArray(result) && result.length > 0 && (
        <div className="prediction-output spaced" role="status">
          {isRegression ? (
            <p>
              <strong>{en ? 'Predicted value:' : 'Giá trị dự đoán:'}</strong>{' '}
              <code className="predicted-value">{Number(result[0].value).toFixed(6)}</code>
            </p>
          ) : (
            <>
              <p>
                <strong>{en ? 'Predicted label:' : 'Nhãn dự đoán:'}</strong>{' '}
                <code className="predicted-label">{result[0].label}</code>
              </p>
              {Array.isArray(result[0].scores) && (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>{en ? 'Class' : 'Lớp'}</th>
                        <th>{en ? 'Probability' : 'Xác suất'}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result[0].scores.map((score: number, idx: number) => (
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
        </div>
      )}
    </section>
  );
}
