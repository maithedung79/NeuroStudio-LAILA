import React from 'react';
import type { Dispatch, SetStateAction } from 'react';
import { getLanguage, t } from '../i18n';
import { statusNames } from '../jobLabels';
import type { AuthUser } from '../auth/client/types';
import type { StudioApi } from '../auth/bootstrap/session';
import { Experiments, comparable as canCompare, useExperimentDrafts } from '../Experiments';
import { BatchPredict } from '../BatchPredict';
import { TabularPredict } from '../TabularPredict';
import { Download, ShieldCheck, AlertCircle } from 'lucide-react';
import { Empty, Evaluation, downloadJson } from './components';
import type { RunDetail, RunSummary, SavedProjectRecord } from '../types';
import type { RunHistoryState } from '../useRunHistory';
import type { Act, Api } from './contracts';

export interface EvalLabProps {
  api: Api;
  studioApi: StudioApi;
  act: Act;
  txt: (vi: string, en: string) => string;
  user: AuthUser | null;
  record: SavedProjectRecord;
  experimentDrafts: ReturnType<typeof useExperimentDrafts>;
  run: RunDetail | null;
  compare: RunDetail | null;
  trainJobs: RunSummary[];
  trainHistory: Pick<RunHistoryState, 'hasMore' | 'loadingMore' | 'loadMore'>;
  loadingRun: string;
  loadingComparison: string;
  evaluating: boolean;
  busy: boolean;
  saving: boolean;
  dirty: boolean;
  conflict: boolean;
  workerOffline: boolean;
  cell: [number, number] | null;
  setCell: Dispatch<SetStateAction<[number, number] | null>>;
  filter: string;
  setFilter: Dispatch<SetStateAction<string>>;
  setJobs: Dispatch<SetStateAction<RunSummary[]>>;
  selectExperiment: (id: string) => Promise<void>;
  selectComparison: (id: string) => Promise<void>;
  copyExperiment: (source: RunDetail) => Promise<unknown>;
}

export function EvalLab({
  api,
  studioApi,
  act,
  txt,
  user,
  record,
  experimentDrafts,
  run,
  compare,
  trainJobs,
  trainHistory,
  loadingRun,
  loadingComparison,
  evaluating,
  busy,
  saving,
  dirty,
  conflict,
  workerOffline,
  cell,
  setCell,
  filter,
  setFilter,
  setJobs,
  selectExperiment,
  selectComparison,
  copyExperiment,
}: EvalLabProps) {
  const supportsBatchPredict =
    !!run?.manifest?.features?.length &&
    (run.manifest.backend === 'sklearn' || (!!run.manifest.input_mode && run.manifest.input_mode !== 'image'));
  const pickerJobs =
    run && !trainJobs.some((j) => j.id === run.id) ? [run, ...trainJobs] : trainJobs;

  return (
    <>
      <Experiments
        key={record.id}
        project={record.id}
        notes={experimentDrafts}
        run={run}
        compare={compare}
        api={studioApi}
        select={selectExperiment}
        copy={(source) => copyExperiment(source as RunDetail)}
        blocked={busy || saving || dirty || conflict}
      />
      <div className="row run-picker">
        <select
          aria-label={t('Chọn run đánh giá')}
          value={loadingRun || run?.id || ''}
          aria-busy={!!loadingRun}
          onChange={(e) => selectExperiment(e.target.value)}
        >
          <option value="">{t('Chọn lần chạy để xem kết quả')}</option>
          {pickerJobs.map((j) => (
            <option value={j.id} key={j.id}>
              {j.id.slice(0, 8)}
              {j.project_revision ? ` · v${j.project_revision}` : ''}
              {j.model_type ? ` · ${j.model_type}` : ''} · {t(statusNames[j.state])}
            </option>
          ))}
        </select>
        {trainHistory.hasMore && (
          <button
            className="secondary"
            disabled={trainHistory.loadingMore}
            onClick={() => void trainHistory.loadMore()}
          >
            {trainHistory.loadingMore ? txt('Đang tải…', 'Loading…') : txt('Tải thêm lượt cũ', 'Load older runs')}
          </button>
        )}
        {run?.state === 'COMPLETED' && (
          <button
            className="secondary"
            disabled={busy || workerOffline || evaluating}
            onClick={() =>
              act(async () => {
                const job = await api<RunSummary>('/runs/' + run.id + '/evaluate-test', {});
                setJobs((current) => [job, ...current.filter((j) => j.id !== job.id)]);
              })
            }
          >
            {evaluating ? txt('Đang đánh giá…', 'Evaluating…') : t('Đánh giá holdout test')}
          </button>
        )}
        {run?.state === 'COMPLETED' && (
          <>
            <a className="secondary" href={'/api/v1/runs/' + run.id + '/metrics.csv'}>
              <Download size={14} />
              Metrics CSV
            </a>
            {['md', 'json'].map(ext => (
              <a key={ext} className="secondary" download={`model-card.${ext}`} href={`/api/v1/runs/${run.id}/model-card.${ext}?lang=${getLanguage()}`}>
                <Download size={14} /> Model Card · {ext === 'md' ? 'Markdown' : 'JSON'}
              </a>
            ))}
            <button
              className="secondary"
              onClick={() =>
                downloadJson(`evaluation-${run.id.slice(0, 8)}.json`, {
                  validation: run.evaluation,
                  test: run.test_evaluation,
                  manifest: run.manifest,
                })
              }
            >
              <Download size={14} />
              {txt('Tải chỉ số JSON', 'Download metrics JSON')}
            </button>
          </>
        )}
      </div>
      {run?.evaluation ? (
        <>
          <div className="banner notice">
            <ShieldCheck size={17} />
            {t('Kết quả dưới đây thuộc validation. Test được đánh giá riêng, không dùng chọn cấu hình.')}
            {run.test_history && run.test_history.length > 1
              ? ` (${txt(`Holdout test đã chạy ${run.test_history.length} lần`, `Holdout test evaluated ${run.test_history.length} times`)})`
              : ''}
          </div>
          <Evaluation result={run.evaluation} cell={cell} setCell={setCell} filter={filter} setFilter={setFilter} />
          {run.test_evaluation && (
            <details className="card">
              <summary>{t('Kết quả holdout test · không dùng để tune')}</summary>
              <Evaluation result={run.test_evaluation} cell={cell} setCell={setCell} filter={filter} setFilter={setFilter} />
            </details>
          )}
          {supportsBatchPredict && (
            <BatchPredict
              key={`batch-${user?.id || 'local'}-${record.id}-${run.id}`}
              api={studioApi}
              run={run}
              offline={workerOffline}
            />
          )}
          <TabularPredict key={run.id} api={studioApi} run={run} offline={workerOffline} />
          <section className="card">
            <h3>{t('So sánh lần chạy')}</h3>
            <select
              aria-label={t('Chọn run để so sánh')}
              value={loadingComparison || compare?.id || ''}
              aria-busy={!!loadingComparison}
              onChange={(e) => selectComparison(e.target.value)}
            >
              <option value="">{t('Chọn run để so sánh')}</option>
              {trainJobs
                .filter((j) => j.state === 'COMPLETED' && j.id !== run.id)
                .map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.id.slice(0, 8)}
                    {j.project_revision ? ` · v${j.project_revision}` : ''}
                    {j.model_type ? ` · ${j.model_type}` : ''}
                    {j.dataset_name ? ` · ${j.dataset_name}` : ''}
                  </option>
                ))}
            </select>
            {compare?.evaluation &&
              (() => {
                const runEval = run.evaluation;
                const cmpEval = compare.evaluation;
                const sameTask = (cmpEval.task || 'classification') === (runEval.task || 'classification');
                const sameData = compare.manifest?.dataset_hash === run.manifest?.dataset_hash;
                const sameSplit = compare.manifest?.split_hash === run.manifest?.split_hash;
                const comparable = sameTask && canCompare(run, compare);
                const isReg = (runEval.task || 'classification') === 'regression';
                return (
                  <>
                    {comparable ? (
                      <p className="fine">
                        {t('Dataset/split trùng nhau.')} (data <code>{String(run.manifest?.dataset_hash || '').slice(0, 8)}</code> ·
                        split <code>{String(run.manifest?.split_hash || '').slice(0, 8)}</code>)
                      </p>
                    ) : (
                      <div className="banner warning spaced" role="alert">
                        <AlertCircle size={16} />
                        <span>
                          {t('Dataset/split khác nhau: không so sánh trực tiếp.')}{' '}
                          {[
                            !sameTask &&
                              txt(
                                'Khác loại bài toán (phân loại vs hồi quy).',
                                'Different task types (classification vs regression).',
                              ),
                            !sameData &&
                              txt(
                                `Khác mã băm dữ liệu (${String(run.manifest?.dataset_hash || '').slice(0, 8)} ≠ ${String(compare.manifest?.dataset_hash || '').slice(0, 8)}).`,
                                `Different dataset hashes (${String(run.manifest?.dataset_hash || '').slice(0, 8)} ≠ ${String(compare.manifest?.dataset_hash || '').slice(0, 8)}).`,
                              ),
                            !sameSplit &&
                              txt(
                                `Khác cách chia tập (${String(run.manifest?.split_hash || '').slice(0, 8)} ≠ ${String(compare.manifest?.split_hash || '').slice(0, 8)}).`,
                                `Different split hashes (${String(run.manifest?.split_hash || '').slice(0, 8)} ≠ ${String(compare.manifest?.split_hash || '').slice(0, 8)}).`,
                              ),
                          ]
                            .filter(Boolean)
                            .join(' ')}
                        </span>
                      </div>
                    )}
                    <div className="table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Run</th>
                            <th>{txt('Phiên bản & mô hình', 'Version & model')}</th>
                            <th>{isReg ? 'RMSE' : 'Accuracy / RMSE'}</th>
                            <th>{isReg ? 'MAE' : 'Macro-F1 / R²'}</th>
                            {isReg && <th>R²</th>}
                            <th>Device</th>
                          </tr>
                        </thead>
                        <tbody>
                          {[run, compare].map((r) => {
                            const rModel =
                              r.spec?.project?.backend === 'torch'
                                ? 'PyTorch'
                                : r.spec?.project?.graphs?.find((g) => g.kind === 'model')?.nodes?.[0]?.type || '-';
                            const rRev = r.manifest?.project_revision || r.spec?.project_revision;
                            const ev = r.evaluation!;
                            const primaryVal = ev.accuracy ?? ev.rmse ?? 0;
                            const secondaryVal =
                              isReg && ev.mae !== undefined ? ev.mae : (ev.macro_f1 ?? ev.r2 ?? 0);
                            return (
                              <tr key={r.id}>
                                <td>
                                  <code>{r.id.slice(0, 8)}</code>
                                </td>
                                <td>
                                  {rRev ? `v${rRev} · ` : ''}
                                  {rModel}
                                </td>
                                <td>{primaryVal.toFixed(4)}</td>
                                <td>{secondaryVal.toFixed(4)}</td>
                                {isReg && <td>{ev.r2 !== undefined ? ev.r2.toFixed(4) : '-'}</td>}
                                <td>{r.manifest?.effective_device}</td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </>
                );
              })()}
          </section>
        </>
      ) : (
        <Empty
          title={t('Kết quả bắt đầu từ một lần thử')}
          text={t('Hoàn tất training rồi chọn run để khám phá confusion matrix và các dự đoán.')}
        />
      )}
    </>
  );
}
