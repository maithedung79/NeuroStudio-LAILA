import React from 'react';
import type { Dispatch, SetStateAction } from 'react';
import { t } from '../i18n';
import { statusNames, taskNames, terminal } from '../jobLabels';
import type { StudioApi } from '../auth/bootstrap/session';
import { MaintenancePanel } from '../MaintenancePanel';
import { UpgradeGuide } from '../UpgradeGuide';
import { RestoreFile } from '../RestoreFile';
import { OfflineReadiness } from '../OfflineReadiness';
import { HardwarePanel } from '../HardwarePanel';
import { Check, Download } from 'lucide-react';
import { RunList, downloadJson, langTxt } from './components';
import { useRunHistory } from '../useRunHistory';
import type {
  DatasetDescriptor,
  DatasetProfile,
  DoctorResult,
  EnvironmentHistory,
  HardwareInfo,
  RunDetail,
  RunSummary,
  SystemStatus,
} from '../types';
import type { Act, Api } from './contracts';

const SETUP_STATE_LABELS: Record<string, string> = {
  RUNNING: 'Đang cài đặt…',
  COMPLETED: 'Cài đặt hoàn tất',
  FAILED: 'Cài đặt chưa thành công',
};

export interface SystemSetupPageProps {
  api: Api;
  studioApi: StudioApi;
  act: Act;
  theme: string;
  setTheme: (theme: string) => void;
  offlineLesson: string;
  navigate: (next: string) => void;
  system: SystemStatus;
  datasets: DatasetDescriptor[];
  hardware: HardwareInfo | null;
  doctor: DoctorResult | null;
  setDoctor: Dispatch<SetStateAction<DoctorResult | null>>;
  environments: EnvironmentHistory | null;
  setEnvironments: Dispatch<SetStateAction<EnvironmentHistory | null>>;
  jobs: RunSummary[];
  backupJobs: RunSummary[];
  busy: boolean;
  setProfile: Dispatch<SetStateAction<DatasetProfile | null>>;
  setError: Dispatch<SetStateAction<string>>;
  setNotice: Dispatch<SetStateAction<string>>;
  alertError: (error: unknown) => void;
}

export function SystemSetupPage({
  api,
  studioApi,
  act,
  theme,
  setTheme,
  offlineLesson,
  navigate,
  system,
  datasets,
  hardware,
  doctor,
  setDoctor,
  environments,
  setEnvironments,
  jobs,
  backupJobs,
  busy,
  setProfile,
  setError,
  setNotice,
  alertError,
}: SystemSetupPageProps) {
  const backupHistory = useRunHistory({
    api: studioApi,
    kinds: ['backup'],
    limit: 50,
    enabled: true,
    liveJobs: backupJobs,
  });
  const allBackups = backupHistory.items;
  return (
    <div className="content">
      <div className="eyebrow">{t('TÙY CHỈNH ỨNG DỤNG')}</div>
      <h1>{t('Cài đặt')}</h1>
      <p className="subtitle">{t('Kiểm tra khả năng thực tế và chuẩn bị môi trường Python riêng cho training.')}</p>
      <section className="card appearance">
        <h3>{t('Giao diện')}</h3>
        <p>{t('Áp dụng cho bảng điều khiển, biểu đồ và canvas. Lựa chọn được ghi nhớ trên trình duyệt này.')}</p>
        <div className="theme-options" role="group" aria-label={t('Chế độ giao diện')}>
          {[
            ['light', t('Sáng')],
            ['dark', t('Tối')],
            ['contrast', t('Tương phản cao')],
          ].map(([value, label]) => (
            <button
              key={value}
              className={'theme-option ' + value + (theme === value ? ' selected' : '')}
              aria-pressed={theme === value}
              onClick={() => setTheme(value)}
            >
              <span className="theme-preview" />
              <strong>{label}</strong>
              {theme === value && <Check size={16} />}
            </button>
          ))}
        </div>
      </section>
      <OfflineReadiness
        api={studioApi}
        lesson={offlineLesson}
        home={() => navigate('home')}
        key={[system.engine_python, system.data_directory, system.setup?.state, datasets.map((d) => d.id).join(',')].join('|')}
      />
      <div className="grid-two">
        <HardwarePanel
          hardware={hardware}
          system={system}
          doctor={doctor}
          check={() => act(() => api('/system/doctor', {}))}
          install={(profile: string) => act(() => api('/system/setup', { profile }))}
        />
        <section className="card">
          <h3>{t('Môi trường huấn luyện')}</h3>
          <div className="row">
            <button
              className="secondary"
              disabled={system.setup?.state === 'RUNNING'}
              onClick={() => act(() => api('/system/setup', { profile: 'analysis' }))}
            >
              {t('Cài công cụ khám phá · UMAP')}
            </button>
            <button
              className="secondary"
              disabled={system.setup?.state === 'RUNNING'}
              onClick={() => act(() => api('/system/setup', { profile: 'full-auto' }))}
            >
              {t('Cài đầy đủ · ML, PyTorch, NLP, UMAP')}
            </button>
          </div>
          <p>{t('Chọn cách bạn muốn bắt đầu. Ứng dụng tạo môi trường riêng và giữ lại môi trường trước để có thể quay lại.')}</p>
          <div className="setup-choice">
            <h3>{t('PyTorch cho mô hình ảnh')}</h3>
            <p>{t('Tự chọn CUDA tương thích nếu có GPU NVIDIA, hoặc CPU khi không có GPU.')}</p>
            <button
              className="primary"
              disabled={system.setup?.state === 'RUNNING'}
              onClick={() => act(() => api('/system/setup', { profile: 'auto' }))}
            >
              {t('Cài PyTorch tự động')}
            </button>
          </div>
          <div className="setup-choice">
            <h3>{t('Văn bản · BERT & LoRA')}</h3>
            <p>{t('Cài PyTorch phù hợp cùng Transformers và PEFT trong môi trường riêng. Model pretrained chỉ tải khi bạn bắt đầu train.')}</p>
            <button
              className="secondary"
              disabled={system.setup?.state === 'RUNNING'}
              onClick={() => act(() => api('/system/setup', { profile: 'nlp-auto' }))}
            >
              {t('Cài môi trường NLP + GPU / CPU')}
            </button>
          </div>
          <div className="setup-choice">
            <h3>{t('ML nhẹ cho CSV & Iris')}</h3>
            <p>{t('Cài scikit-learn, không tải PyTorch. Phù hợp để bắt đầu với dữ liệu bảng.')}</p>
            <button
              className="secondary"
              disabled={system.setup?.state === 'RUNNING'}
              onClick={() => act(() => api('/system/setup', { profile: 'tabular' }))}
            >
              {t('Cài ML nhẹ')}
            </button>
          </div>
          <p className="fine">{t('Lần đầu cần internet và dung lượng trống. Ứng dụng không tự thay driver NVIDIA.')}</p>
          <details>
            <summary>{t('Cài đặt nâng cao & môi trường trước')}</summary>
            <div className="row">
              <button
                className="secondary"
                disabled={system.setup?.state === 'RUNNING'}
                onClick={() => act(() => api('/system/setup', { profile: 'cpu' }))}
              >
                {t('Chỉ CPU')}
              </button>
              <button
                className="secondary"
                disabled={system.setup?.state === 'RUNNING'}
                onClick={() => act(() => api('/system/setup', { profile: 'cuda' }))}
              >
                CUDA 12.8
              </button>
              <button
                className="secondary"
                disabled={system.setup?.state === 'RUNNING'}
                onClick={() => act(() => api('/system/setup', { profile: 'cuda-legacy' }))}
              >
                {t('CUDA 11.8 · GPU cũ')}
              </button>
            </div>
            <button
              className="text-btn"
              onClick={() => act(async () => setEnvironments(await api<EnvironmentHistory>('/system/environments')))}
            >
              {t('Xem môi trường trước')}
            </button>
            {environments?.previous?.map((env, i) => (
              <div className="column-stat" key={env.python}>
                <span>
                  {env.profile}
                  <small>{env.python}</small>
                </span>
                <button
                  className="secondary"
                  onClick={() =>
                    act(async () => {
                      await api('/system/environments/activate', { index: i });
                      setDoctor(null);
                      setNotice(t('Đã chuyển môi trường. Nhấn Kiểm tra máy để xác minh lại thiết bị.'));
                      setEnvironments(await api<EnvironmentHistory>('/system/environments'));
                    })
                  }
                >
                  {t('Dùng môi trường này')}
                </button>
              </div>
            ))}
          </details>
          {system.setup?.state && system.setup.state !== 'IDLE' && (
            <div className="setup-status" role="status">
              <strong>
                {SETUP_STATE_LABELS[system.setup.state] ? t(SETUP_STATE_LABELS[system.setup.state]) : system.setup.state}
              </strong>
              <p>{t(system.setup.message || '')}</p>
              {system.setup.log && system.setup.log.length > 0 && (
                <details>
                  <summary>{t('Nhật ký cài đặt')}</summary>
                  <pre>{system.setup.log.join('\n')}</pre>
                </details>
              )}
            </div>
          )}
        </section>
      </div>
      <section className="card">
        <h3>{t('Workspace & dữ liệu')}</h3>
        <p>{system.data_directory}</p>
        <p>
          {system.disk_free_gb} {t('GB trống · Telemetry tắt · Một tác vụ nặng tại một thời điểm.')}
        </p>
        <p className="fine">{t('Chọn thư mục khác bằng launcher --data-dir. Cập nhật source không xóa dữ liệu tại đây.')}</p>
        <button
          className="secondary"
          onClick={() => act(async () => downloadJson('neurostudio-diagnostics.json', await api('/system/diagnostics')))}
        >
          <Download size={15} />
          {t('Xuất chẩn đoán (không có dataset)')}
        </button>
      </section>
      <RestoreFile api={studioApi} current={system.data_directory || ''} />
      <MaintenancePanel api={studioApi} jobs={jobs} onError={alertError} />
      <UpgradeGuide system={system} activeJobs={system.local_active_jobs ?? undefined} />
      <section className="card">
        <h3>{t('Sao lưu và khôi phục workspace')}</h3>
        <p>{t('Backup chứa dataset, model weights và metadata cá nhân; không chứa môi trường Python/cache. Khôi phục luôn tạo thư mục mới, giữ workspace hiện tại.')}</p>
        <button
          className="primary"
          disabled={busy || allBackups.some((j) => !terminal.includes(j.state))}
          onClick={() => act(() => api('/system/backup', {}))}
        >
          <Download size={15} />
          {t('Tạo bản sao lưu đầy đủ')}
        </button>
        {allBackups
          .filter((j) => j.state !== 'COMPLETED')
          .map((j) => (
            <div className="column-stat" key={j.id} role={j.state === 'FAILED' ? 'alert' : 'status'}>
              <span>
                {new Date(j.created * 1000).toLocaleString(document.documentElement.lang === 'vi' ? 'vi-VN' : 'en-US')} ·{' '}
                {t(statusNames[j.state] || j.state)}
              </span>
              {j.error && <span className="error-text">{t(j.error)}</span>}
            </div>
          ))}
        {allBackups
          .filter((j) => j.state === 'COMPLETED')
          .map((j) => (
            <div className="column-stat" key={j.id}>
              <div>
                <span>
                  {new Date(j.created * 1000).toLocaleString(document.documentElement.lang === 'vi' ? 'vi-VN' : 'en-US')}
                  {typeof j.bytes === 'number' ? ` · ${(j.bytes / (1024 * 1024)).toFixed(2)} MB` : ''}
                </span>
                {j.sha256 && (
                  <div className="fine">
                    SHA-256: <code>{j.sha256}</code>
                  </div>
                )}
              </div>
              <div className="row">
                <a className="secondary" href={'/api/v1/system/backups/' + j.id + '/download'}>
                  {t('Tải ZIP')}
                </a>
                <button
                  className="secondary"
                  disabled={busy}
                  onClick={() => act(() => api('/system/backups/' + j.id + '/restore', {}))}
                >
                  {t('Khôi phục sang thư mục mới')}
                </button>
              </div>
            </div>
          ))}
        {backupHistory.hasMore && (
          <div className="row spaced">
            <button
              className="secondary"
              disabled={backupHistory.loadingMore}
              onClick={() => void backupHistory.loadMore()}
            >
              {backupHistory.loadingMore ? langTxt('Đang tải thêm…', 'Loading more…') : langTxt('Tải thêm sao lưu cũ', 'Load older backups')}
            </button>
          </div>
        )}
      </section>
      <details>
        <summary>{t('Hoạt động gần đây')}</summary>
        <RunList
          jobs={jobs}
          select={(id) =>
            act(async () => {
              const r = await api<RunDetail>('/runs/' + id);
              if (r.kind === 'doctor') setDoctor(r.result as DoctorResult);
              if (r.kind === 'profile') setProfile(r.result as DatasetProfile);
              if (r.error) setError(r.error);
              setNotice(`${t(statusNames[r.state])} · ${t(taskNames[r.kind] || r.kind)}`);
            })
          }
        />
      </details>
    </div>
  );
}
