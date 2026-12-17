import React, {useState} from 'react';
import type {StudioApi} from './auth/bootstrap/session';
import {getLanguage, t} from './i18n';
import {statusNames, terminal} from './jobLabels';

const profiles: Record<string, string> = {
  tabular: 'ML - CSV / Iris',
  analysis: 'ML + UMAP',
  cpu: 'ML + PyTorch CPU',
};

type Props = {
  api: StudioApi;
  jobs: {id: string; kind: string; state: string; profile?: string; error?: string | null; sha256?: string; bytes?: number; platform?: string; architecture?: string}[];
  onError: (error: unknown) => void;
};

export function MaintenancePanel({api, jobs, onError}: Props) {
  const en = getLanguage() === 'en';
  const [profile, setProfile] = useState('tabular');
  const [busy, setBusy] = useState(false);
  const bundles = jobs.filter(job => job.kind === 'offline_bundle');

  async function build() {
    setBusy(true);
    try {
      await api('/system/offline-bundle', {profile});
    } catch (error) {
      onError(error);
    } finally {
      setBusy(false);
    }
  }

  return <section id="backup-help" tabIndex={-1} className="card">
    <h2>{t('Cài đặt offline và cập nhật')}</h2>
    <p>{t('Tạo bộ cài offline cho hệ điều hành hiện tại, gồm Python, ứng dụng và dependencies đã chọn. Không kèm dataset hay pretrained weights. Cần mạng khi tạo gói; gói hoàn chỉnh chạy không cần mạng.')}</p>
    <label>
      {t('Profile offline')}
      <select value={profile} onChange={e => setProfile(e.target.value)}>
        {Object.entries(profiles).map(([key, name]) =>
          <option key={key} value={key}>
            {name}{key === 'cpu' && (en ? ' - larger download' : ' - dung lượng lớn')}
          </option>
        )}
      </select>
    </label>
    <button className="secondary" disabled={busy || bundles.some(job => !terminal.includes(job.state))} onClick={build}>
      {t('Tạo bộ cài offline')}
    </button>
    {bundles.map(job => {
      const label = (job.profile && profiles[job.profile]) || (en ? 'Offline bundle' : 'Bộ cài offline');
      const mb = typeof job.bytes === 'number' ? ` · ${(job.bytes / (1024 * 1024)).toFixed(1)} MB` : '';
      const target = [job.platform, job.architecture].filter(Boolean).join(' ');
      return <div className="column-stat" key={job.id}>
        <div>
          <span>{label} · {t(statusNames[job.state] || job.state)}{mb}{target ? ` · ${target}` : ''}</span>
          {job.sha256 && <div className="fine">SHA-256: <code>{job.sha256}</code></div>}
          {job.error && <p className="error-text" role="alert">{job.error}</p>}
        </div>
        {job.state === 'COMPLETED' &&
          <a className="secondary" href={'/api/v1/runs/' + job.id + '/download'}
             aria-label={t('Tải ZIP') + ' ' + label}>{t('Tải ZIP')}</a>}
      </div>;
    })}
    <details>
      <summary>{t('Cập nhật source ứng dụng')}</summary>
      <ol>
        <li>{t('Tạo backup workspace bằng mục bên dưới.')}</li>
        <li>{t('Dừng launcher sau khi các job hoàn tất.')}</li>
        <li>{t('Giải nén source mới vào thư mục riêng, giữ source cũ để rollback.')}</li>
        <li>{t('Chạy launcher mới với cùng --data-dir. Khi cần rollback, dừng bản mới rồi chạy source cũ. Nếu schema không tương thích, restore backup sang workspace mới.')}</li>
      </ol>
    </details>
  </section>;
}
