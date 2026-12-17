import React from 'react';
import type { Dispatch, SetStateAction } from 'react';
import { t } from '../i18n';
import { terminal } from '../jobLabels';
import { Copy, Download, FileCode2 } from 'lucide-react';
import { downloadJson, langTxt } from './components';
import type { Project, RunDetail, RunSummary, SavedProjectRecord } from '../types';
import type { RunHistoryState } from '../useRunHistory';
import type { Act, Api } from './contracts';

export interface ExportLabProps {
  api: Api;
  act: Act;
  txt: (vi: string, en: string) => string;
  record: SavedProjectRecord;
  draft: Project;
  run: RunDetail | null;
  trainJobs: RunSummary[];
  trainHistory: Pick<RunHistoryState, 'hasMore' | 'loadingMore' | 'loadMore'>;
  loadingRun: string;
  busy: boolean;
  saving: boolean;
  conflict: boolean;
  workerOffline: boolean;
  setNotice: Dispatch<SetStateAction<string>>;
  selectExperiment: (id: string) => Promise<void>;
  duplicate: (entry: SavedProjectRecord) => Promise<unknown>;
}

export function ExportLab({
  api,
  act,
  txt,
  record,
  draft,
  run,
  trainJobs,
  trainHistory,
  loadingRun,
  busy,
  saving,
  conflict,
  workerOffline,
  setNotice,
  selectExperiment,
  duplicate,
}: ExportLabProps) {
  const pickerJobs =
    run && !trainJobs.some((j) => j.id === run.id) ? [run, ...trainJobs] : trainJobs;
  return (
    <>
      <section className="export-hero card">
        <span className="export-icon">
          <FileCode2 size={40} strokeWidth={1.2} />
        </span>
        <div>
          <span className="eyebrow">YOUR MODEL. YOUR CODE.</span>
          <h2>{t('Tiếp tục khám phá bằng Python')}</h2>
          <p>{t('Model, training, evaluation, inference và preprocessing đã fit - trong một dự án độc lập.')}</p>
          <div className="row">
            <select
              aria-label={t('Run để xuất')}
              value={loadingRun || run?.id || ''}
              aria-busy={!!loadingRun}
              onChange={(e) => selectExperiment(e.target.value)}
            >
              <option value="">{t('Chọn run hoàn tất')}</option>
              {pickerJobs
                .filter((j) => j.state === 'COMPLETED')
                .map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.id.slice(0, 8)}
                    {j.project_revision ? ` · v${j.project_revision}` : ''}
                    {j.model_type ? ` · ${j.model_type}` : ''}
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
            <button
              className="primary"
              disabled={busy || workerOffline || run?.state !== 'COMPLETED'}
              onClick={() =>
                act(async () => {
                  if (!run) return;
                  setNotice(t('Đang đóng gói Python project…'));
                  try {
                    const job = await api<RunSummary>('/runs/' + run.id + '/export', {});
                    let detail: RunDetail | undefined;
                    for (let i = 0; i < 600; i++) {
                      detail = await api<RunDetail>('/runs/' + job.id);
                      if (terminal.includes(detail.state)) break;
                      await new Promise((r) => setTimeout(r, 500));
                    }
                    const exportResult = detail?.result as { url?: string } | null | undefined;
                    if (detail?.state !== 'COMPLETED' || !exportResult?.url) {
                      throw new Error(detail?.error || t('Export chưa hoàn tất; xem lịch sử tác vụ.'));
                    }
                    const resp = await fetch(exportResult.url, { credentials: 'same-origin' });
                    if (!resp.ok) {
                      throw new Error(
                        langTxt(
                          `Không tải được gói xuất (HTTP ${resp.status}). Hãy thử xuất lại.`,
                          `Failed to download export archive (HTTP ${resp.status}). Please try again.`,
                        ),
                      );
                    }
                    const blob = await resp.blob();
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `NeuroStudio-${run.id.slice(0, 8)}.zip`;
                    a.click();
                    URL.revokeObjectURL(url);
                    setNotice(t('Bộ export đã sẵn sàng và đang tải xuống.'));
                  } catch (err) {
                    setNotice('');
                    throw err;
                  }
                })
              }
            >
              <Download size={16} />
              {t('Tải Python project')}
            </button>
            {run?.state === 'COMPLETED' && (
              <a className="secondary" href={'/api/v1/runs/' + run.id + '/metrics.csv'}>
                <Download size={14} />
                Metrics CSV
              </a>
            )}
          </div>
        </div>
      </section>
      <div className="grid-two">
        <section className="card">
          <h3>{t('Trong bộ export có gì?')}</h3>
          {[
            t('model.py · kiến trúc model'),
            t('dataset.py · chuẩn bị dữ liệu'),
            t('train.py · huấn luyện độc lập'),
            t('evaluate.py · đánh giá holdout'),
            t('inference.py · dự đoán'),
            'artifacts/ · weights, fitted state, labels',
            t('manifest.json · phiên bản và checksums'),
            'tests/test_inference.py · sample smoke test',
          ].map((x) => (
            <div className="export-file" key={x}>
              <FileCode2 size={15} />
              {x}
            </div>
          ))}
        </section>
        <section className="card">
          <h3>{t('Chạy bên ngoài Neuro Studio')}</h3>
          <pre>
            python -m pip install -r requirements.txt{'\n'}python inference.py{'\n'}python inference.py --input sample.json
          </pre>
          <p className="fine">
            {t('Inference dùng sample đi kèm. Dataset gốc không được đính kèm; retrain cần nguồn dữ liệu. Chỉ mở pipeline.joblib do bạn tạo hoặc tin cậy.')}
          </p>
          <button className="secondary" onClick={() => downloadJson('NeuroStudio-project.json', draft)}>
            <Download size={15} />
            {t('Sao lưu project JSON')}
          </button>
          <button className="secondary spaced" disabled={busy || saving || conflict} onClick={() => duplicate(record)}>
            <Copy size={15} />
            {t('Nhân bản dự án')}
          </button>
        </section>
      </div>
      <section className="card artifact-guide">
        <h3>{txt('Phân biệt 4 loại tệp của LAILA', 'Understanding the 4 LAILA file types')}</h3>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{txt('Loại tệp', 'Artifact')}</th>
                <th>{txt('Chứa gì', 'Contains')}</th>
                <th>{txt('Dùng khi nào', 'When to use')}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  <strong>Project JSON</strong>
                </td>
                <td>
                  {txt(
                    'Cấu hình đồ thị, tham số, tỷ lệ chia (không kèm CSV hay trọng số).',
                    'Graph config, parameters, split ratios (excludes raw CSV and weights).',
                  )}
                </td>
                <td>
                  {txt(
                    'Chia sẻ hoặc lưu nháp cấu hình; nhập lại ở trang Dự án.',
                    'Share or keep a draft config; re-import on My projects.',
                  )}
                </td>
              </tr>
              <tr>
                <td>
                  <strong>{txt('Gói Python mô hình (ZIP)', 'Python model export (ZIP)')}</strong>
                </td>
                <td>
                  {txt(
                    'Mã nguồn, pipeline/trọng số đã học, manifest và mẫu thử (không kèm CSV gốc).',
                    'Code, fitted pipeline/weights, manifest and tiny sample (no raw CSV).',
                  )}
                </td>
                <td>
                  {txt(
                    'Chạy dự đoán, huấn luyện lại hoặc kiểm tra độc lập bằng Python ngoài ứng dụng.',
                    'Run standalone inference, evaluation or retraining outside LAILA.',
                  )}
                </td>
              </tr>
              <tr>
                <td>
                  <strong>{txt('ZIP bộ cài offline', 'Offline installer ZIP')}</strong>
                </td>
                <td>
                  {txt(
                    'Python, ứng dụng và thư viện đã khóa theo hệ điều hành (không kèm dự án cá nhân).',
                    'Bundled Python, app and locked wheels per OS (no personal projects).',
                  )}
                </td>
                <td>
                  {txt(
                    'Cài LAILA sang máy không có mạng cùng hệ điều hành (tạo ở Máy & cài đặt).',
                    'Install LAILA on an air-gapped machine of the same OS (System & setup).',
                  )}
                </td>
              </tr>
              <tr>
                <td>
                  <strong>{txt('Bản sao lưu toàn kho (ZIP)', 'Workspace backup (ZIP)')}</strong>
                </td>
                <td>
                  {txt(
                    'Toàn bộ studio.db, datasets, runs, trọng số và tiến độ học có SHA-256.',
                    'Full studio.db, datasets, runs, weights and learning progress with SHA-256.',
                  )}
                </td>
                <td>
                  {txt(
                    'Sao lưu trước khi nâng cấp, chuyển máy hoặc khôi phục sang thư mục mới.',
                    'Back up before upgrades, migrate machines or restore into a new folder.',
                  )}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      {run?.manifest && (
        <section className="card">
          <div className="section-head">
            <h3>Run manifest</h3>
            <button className="secondary" onClick={() => downloadJson('run-manifest.json', run.manifest)}>
              <Download size={14} />
              JSON
            </button>
          </div>
          <pre>{JSON.stringify(run.manifest, null, 2)}</pre>
        </section>
      )}
    </>
  );
}
