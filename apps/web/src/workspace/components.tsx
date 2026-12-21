import React, { useState } from 'react';
import type { ReactElement, ReactNode } from 'react';
import { t, getLanguage } from '../i18n';
import { classScores } from '../classScores';
import { RegressionEvaluation } from '../RegressionEvaluation';
import { statusNames, taskNames } from '../jobLabels';
import { computeQuotaMessage } from '../computeFormat';
import { LineChart, Line, CartesianGrid, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import { ArrowRight, FileCode2, FlaskConical } from 'lucide-react';
import type { ClassificationCurve, ClassificationPrediction, EvaluationResult, InputMode, Project, RunSummary } from '../types';
import type { Act, Api } from './contracts';

export const clone = <T,>(value: T): T => structuredClone(value);

export const effectiveInputMode = (p: Pick<Project, 'backend' | 'data'> | null | undefined): InputMode => {
  if (!p) return 'tabular';
  if (p.backend === 'sklearn') return 'tabular';
  const mode = p.data.input_mode;
  return mode === 'tabular' || mode === 'sequence_cl' || mode === 'sequence_lf' || mode === 'image' ? mode : 'image';
};

export function downloadJson(name: string, value: unknown): void {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export function readStepStore<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export function writeStepStore(key: string, value: unknown): void {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota or privacy-mode failures.
  }
}

export const langTxt = (vi: string, en: string): string => (getLanguage() === 'en' ? en : vi);

export const storageErrorMessage = (): string =>
  langTxt(
    'Đã hết dung lượng hoặc số tệp cho phép. Mở Tài khoản để dọn dữ liệu.',
    'Storage limit reached. Open My account to free up space.',
  );

export const workerErrorMessage = (): string =>
  langTxt(
    'Dịch vụ CPU đang tạm dừng. Hãy thử lại khi kết nối được khôi phục.',
    'The CPU service is offline. Try again when the connection returns.',
  );

export interface ErrorLike {
  code?: string;
  name?: string;
  message?: string;
  status?: number;
  payload?: { reset_at?: number | null };
}

export function asErrorLike(error: unknown): ErrorLike {
  return typeof error === 'object' && error !== null ? (error as ErrorLike) : {};
}

export function formatWorkspaceError(error: unknown): string {
  if (typeof error === 'string') return t(error);
  const e = asErrorLike(error);
  if (e.code === 'WORKER_UNAVAILABLE') return workerErrorMessage();
  if (e.code === 'STORAGE_LIMIT') return storageErrorMessage();
  if (e.code === 'CPU_QUOTA_EXCEEDED'||e.code==='GPU_QUOTA_EXCEEDED') return computeQuotaMessage(getLanguage() === 'en', e.payload?.reset_at,e.code.startsWith('GPU')?'GPU':'CPU');
  if (e.code === 'JOB_LIMIT_REACHED') {
    return langTxt(
      e.message || '',
      'Your queue is full. Wait for a job to finish or cancel one in Task Manager, then try again.',
    );
  }
  if (/Failed to fetch|NetworkError|Load failed/.test(e.message || '')) {
    return t('Mất kết nối với ứng dụng. Kiểm tra launcher còn chạy rồi tải lại trang.');
  }
  return e.message || String(error);
}

export function Stat({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="stat">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

export function Chart({ children, tall = false }: { children: ReactElement; tall?: boolean }) {
  return (
    <div className={'chart ' + (tall ? 'tall' : '')}>
      <ResponsiveContainer width="100%" height="100%">
        {children}
      </ResponsiveContainer>
    </div>
  );
}

export function NumberField({
  label,
  value,
  onChange,
  min,
  step = 1,
  max,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  min?: number;
  max?: number;
  step?: number;
}) {
  return (
    <label>
      {label}
      <input
        type="number"
        value={value}
        min={min}
        max={max}
        step={step}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </label>
  );
}

export function Empty({ title, text }: { title: string; text: string }) {
  return (
    <div className="empty card">
      <div className="empty-symbol">
        <FlaskConical size={30} />
      </div>
      <h2>{title}</h2>
      <p>{text}</p>
    </div>
  );
}

export function RunList({
  jobs,
  select,
  total,
  hasMore = false,
  loading = false,
  loadingMore = false,
  error = '',
  onLoadMore,
  onRetry,
}: {
  jobs: RunSummary[];
  select: (id: string) => void;
  total?: number;
  hasMore?: boolean;
  loading?: boolean;
  loadingMore?: boolean;
  error?: string;
  onLoadMore?: () => void;
  onRetry?: () => void;
}) {
  return (
    <section className="card">
      <div className="section-head">
        <h3>
          {t('Lịch sử lần chạy')}
          {typeof total === 'number' && total > 0 ? (
            <small className="muted">
              {' '}
              ({jobs.length}/{total})
            </small>
          ) : null}
        </h3>
      </div>
      {error && (
        <div className="banner error" role="alert">
          <span>{error}</span>
          {onRetry && (
            <button className="secondary" onClick={onRetry}>
              {langTxt('Thử lại', 'Retry')}
            </button>
          )}
        </div>
      )}
      {loading && !jobs.length ? (
        <p className="fine">{langTxt('Đang tải lịch sử lần chạy…', 'Loading run history…')}</p>
      ) : jobs.length ? (
        <>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Run</th>
                  <th>{t('Loại')}</th>
                  <th>{t('Trạng thái')}</th>
                  <th>{t('Thời gian')}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => (
                  <tr key={j.id}>
                    <td>
                      <code>{j.id.slice(0, 8)}</code>
                      {j.project_revision ? <small className="muted"> v{j.project_revision}</small> : null}
                    </td>
                    <td>
                      {t(taskNames[j.kind] || j.kind)}
                      {j.model_type || j.dataset_name ? (
                        <div className="fine">
                          {[j.model_type, j.dataset_name, j.split_summary].filter(Boolean).join(' · ')}
                        </div>
                      ) : null}
                    </td>
                    <td>
                      <span className={'pill ' + (j.state === 'COMPLETED' ? 'mint' : j.state === 'FAILED' ? 'amber' : '')}>
                        {t(statusNames[j.state])}
                      </span>
                      {j.error && <p className="error-text">{t(j.error)}</p>}
                    </td>
                    <td>{new Date(j.created * 1000).toLocaleString(document.documentElement.lang === 'vi' ? 'vi-VN' : 'en-US')}</td>
                    <td>
                      <button className="text-btn" onClick={() => select(j.id)}>
                        {t('Mở')}
                        <ArrowRight size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {hasMore && onLoadMore && (
            <div className="row spaced">
              <button className="secondary" disabled={loadingMore} onClick={onLoadMore}>
                {loadingMore ? langTxt('Đang tải thêm…', 'Loading more…') : langTxt('Tải thêm lịch sử', 'Load more history')}
              </button>
            </div>
          )}
        </>
      ) : (
        <p className="fine">{t('Chưa có lần chạy nào.')}</p>
      )}
    </section>
  );
}

export function Evaluation({
  result,
  cell,
  setCell,
  filter,
  setFilter,
}: {
  result: EvaluationResult;
  cell: [number, number] | null;
  setCell: (cell: [number, number] | null) => void;
  filter: string;
  setFilter: (filter: string) => void;
}) {
  if (result.task === 'regression') return <RegressionEvaluation result={result} />;
  const scores = classScores(result);
  const preds = (result.predictions as ClassificationPrediction[]).filter(
    (p: ClassificationPrediction) =>
      (filter !== 'wrong' || !p.correct) &&
      (!cell || (p.actual === result.labels[cell[0]] && p.predicted === result.labels[cell[1]])),
  );
  const max = Math.max(...result.confusion_matrix.flat(), 1);
  return (
    <>
      <div className="stats three">
        <Stat label={result.split.toUpperCase() + ' ACCURACY'} value={(result.accuracy * 100).toFixed(2) + '%'} />
        <Stat label="MACRO-F1" value={result.macro_f1.toFixed(4)} />
        <Stat label={t('SỐ MẪU ĐÁNH GIÁ')} value={result.predictions.length} />
      </div>
      <div className="grid-two">
        <section className="card">
          <div className="section-head">
            <h3>Confusion matrix</h3>
            <button className="text-btn" onClick={() => setCell(null)}>
              {t('Bỏ lọc')}
            </button>
          </div>
          <p className="fine">{t('Hàng = nhãn thật · Cột = dự đoán. Nhấn ô để xem mẫu.')}</p>
          <div className="table-scroll">
            <table className="matrix">
              <thead>
                <tr>
                  <th>{t('Thật ↓ / Dự đoán →')}</th>
                  {result.labels.map((l) => (
                    <th key={l}>{l}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {result.confusion_matrix.map((row, i) => (
                  <tr key={i}>
                    <th>{result.labels[i]}</th>
                    {row.map((n, j) => (
                      <td key={j}>
                        <button
                          style={{
                            background: `rgba(var(--heatmap-rgb),${0.05 + (0.85 * n) / max})`,
                            color: n / max > 0.5 ? 'white' : 'var(--text)',
                          }}
                          onClick={() => setCell([i, j])}
                        >
                          {n}
                        </button>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section className="card">
          <h3>Per-class report</h3>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Class</th>
                  <th>Precision</th>
                  <th>Recall</th>
                  <th>F1</th>
                </tr>
              </thead>
              <tbody>
                {result.labels.map((l, i) => (
                  <tr key={l}>
                    <td>{l}</td>
                    <td>{scores[i].precision.toFixed(3)}</td>
                    <td>{scores[i].recall.toFixed(3)}</td>
                    <td>{scores[i]['f1-score'].toFixed(3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="fine">{t('Zero division = 0. Macro-F1 lấy trung bình đều mỗi lớp.')}</p>
        </section>
      </div>
      {result.curves && result.curves.length > 0 && (
        <div className="grid-two">
          <section className="card">
            <h3>ROC · one-vs-rest</h3>
            <Chart>
              <LineChart>
                <CartesianGrid stroke="#e8ede3" />
                <XAxis dataKey="fpr" type="number" domain={[0, 1]} fontSize={10} />
                <YAxis domain={[0, 1]} fontSize={10} />
                <Tooltip />
                {result.curves.map((c: ClassificationCurve, i: number) => (
                  <Line
                    key={c.label}
                    data={c.fpr.map((fpr, j) => ({ fpr, tpr: c.tpr[j] }))}
                    dataKey="tpr"
                    name={c.label + ' · AUC ' + c.auc.toFixed(3)}
                    stroke={['var(--accent)', 'var(--accent-secondary)', 'var(--success)'][i % 3]}
                    dot={false}
                  />
                ))}
              </LineChart>
            </Chart>
            <p className="fine">{t('Trục x: false positive rate · y: true positive rate. Chỉ hiện khi có scores và cả hai nhãn nhị phân.')}</p>
          </section>
          <section className="card">
            <h3>Precision-Recall · one-vs-rest</h3>
            <Chart>
              <LineChart>
                <CartesianGrid stroke="#e8ede3" />
                <XAxis dataKey="recall" type="number" domain={[0, 1]} fontSize={10} />
                <YAxis domain={[0, 1]} fontSize={10} />
                <Tooltip />
                {result.curves.map((c: ClassificationCurve, i: number) => (
                  <Line
                    key={c.label}
                    data={c.recall.map((recall, j) => ({ recall, precision: c.precision[j] }))}
                    dataKey="precision"
                    name={c.label}
                    stroke={['var(--accent)', 'var(--accent-secondary)', 'var(--success)'][i % 3]}
                    dot={false}
                  />
                ))}
              </LineChart>
            </Chart>
            <p className="fine">{t('Mỗi lớp được so với các lớp còn lại. Không suy ROC từ hard labels.')}</p>
          </section>
        </div>
      )}
      <section className="card">
        <div className="section-head">
          <h3>Prediction explorer</h3>
          <select aria-label={t('Lọc dự đoán')} value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">{t('Tất cả dự đoán')}</option>
            <option value="wrong">{t('Chỉ dự đoán sai')}</option>
          </select>
        </div>
        <p className="fine">{t('Hiển thị tối đa 100 kết quả phù hợp. Confidence chưa được calibration.')}</p>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Sample ID</th>
                <th>{t('Nhãn thật')}</th>
                <th>{t('Dự đoán')}</th>
                <th>Confidence</th>
                <th>{t('Kết quả')}</th>
              </tr>
            </thead>
            <tbody>
              {preds.slice(0, 100).map((p) => (
                <tr key={p.index}>
                  <td>{p.index}</td>
                  <td>{p.actual}</td>
                  <td>{p.predicted}</td>
                  <td>{(p.confidence * 100).toFixed(1)}%</td>
                  <td>{p.correct ? <span className="success-text">{t('Đúng')}</span> : <span className="error-text">{t('Nhầm')}</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

export function CodeView({ draft, act, api }: { draft: Project; act: Act; api: Api }) {
  const [code, setCode] = useState('');
  return (
    <section className="card">
      <div className="section-head">
        <h3>
          <FileCode2 size={16} />
          {t('Python · cấu hình đã phân giải')}
        </h3>
        <button
          className="secondary"
          onClick={() => act(async () => setCode((await api<{ code: string }>('/graphs/code', draft)).code))}
        >
          {t('Xem code')}
        </button>
      </div>
      {code ? (
        <pre>{code}</pre>
      ) : (
        <p className="fine">{t('Xem cấu hình ánh xạ sang Python; code thực thi đầy đủ nằm trong bộ export sau training.')}</p>
      )}
    </section>
  );
}
