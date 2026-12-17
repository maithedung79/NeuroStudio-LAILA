import {useEffect, useRef, useState} from 'react';
import {AlertCircle, Check, Database, Search, Upload} from 'lucide-react';
import {getLanguage} from './i18n';
import {terminal} from './jobLabels';
import type {StudioApi} from './auth/bootstrap/session';
import type {DatasetColumnStat,DatasetDescriptor,DatasetProfile,Project,RunDetail} from './types';

export function DatasetReconnect({
  api,
  draft,
  datasets,
  disabled,
  offline,
  candidateDatasetId,
  onCandidateConsumed,
  onAttach,
  onUploadCsvFile,
}: {
  api: StudioApi;
  draft: Project;
  datasets: DatasetDescriptor[];
  disabled: boolean;
  offline: boolean;
  candidateDatasetId?: string | null;
  onCandidateConsumed?: () => void;
  onAttach: (dataset: DatasetDescriptor, profile: DatasetProfile, target: string, features: string[]) => void;
  onUploadCsvFile: (file?: File) => void;
}) {
  const t = (vi: string, en: string) => (getLanguage() === 'en' ? en : vi);
  const compatible = datasets
    .filter(d => ['csv', 'iris', 'diabetes'].includes(d.kind) && (!d.task || d.task === draft.task))
    .sort((a, b) => Number(b.kind === 'csv') - Number(a.kind === 'csv'));
  const [chosenId, setChosenId] = useState(() => compatible[0]?.id ?? '');
  const [inspectingId, setInspectingId] = useState<string | null>(null);
  const [target, setTarget] = useState<string>(draft.data.target || 'target');
  const [profile, setProfile] = useState<DatasetProfile | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const ticket = useRef(0);
  const csvInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (compatible.length && !compatible.some(d => d.id === chosenId)) {
      setChosenId(compatible[0].id);
    }
  }, [datasets, draft.task]);

  useEffect(() => {
    if (!candidateDatasetId) return;
    if (!compatible.some(d => d.id === candidateDatasetId)) return;
    const savedTarget = draft.data.target || 'target';
    setChosenId(candidateDatasetId);
    setTarget(savedTarget);
    onCandidateConsumed?.();
    void inspect(candidateDatasetId, savedTarget);
  }, [candidateDatasetId, datasets]);

  useEffect(() => {
    setTarget(draft.data.target || 'target');
    setInspectingId(null);
    setProfile(null);
    setError('');
    setLoading(false);
    ticket.current++;
  }, [draft.data.dataset_id, draft.task]);

  useEffect(() => () => { ticket.current++; }, []);

  const selectedDataset = compatible.find(d => d.id === inspectingId) || null;
  const savedFeatures: string[] = Array.isArray(draft.data.features) ? draft.data.features : [];
  const profileColumns: DatasetColumnStat[] = profile?.columns ?? [];
  const columns: string[] = profileColumns.map(c => c.name);
  const hasTarget = !!profile && columns.includes(target);
  const missingFeatures = profile
    ? savedFeatures.filter(f => !columns.includes(f) || f === target)
    : [];
  const classesCount = profile?.classes ?? 0;
  const targetValid =
    !!profile &&
    hasTarget &&
    profile.target_missing === 0 &&
    (draft.task === 'regression'
      ? !!profile.summary?.[target]
      : classesCount >= 2 && classesCount <= 1000);

  async function inspect(id: string, targetColumn: string) {
    if (!id || disabled || offline) return;
    const runTicket = ++ticket.current;
    setInspectingId(id);
    setProfile(null);
    setError('');
    setLoading(true);
    try {
      await api('/datasets/' + id + '/verify');
      if (ticket.current !== runTicket) return;
      const job = await api<{ id: string }>('/datasets/' + id + '/profile', {
        target: targetColumn || 'target',
        library: true,
      });
      while (ticket.current === runTicket) {
        const detail = await api<RunDetail>('/runs/' + job.id);
        if (ticket.current !== runTicket) return;
        if (terminal.includes(detail.state)) {
          if (detail.state !== 'COMPLETED' || !detail.result) {
            throw Error(detail.error || t('Không kiểm tra được bộ dữ liệu.', 'Could not inspect dataset.'));
          }
          setProfile(detail.result as DatasetProfile);
          return;
        }
        await new Promise(resolve => setTimeout(resolve, 450));
      }
    } catch (e: unknown) {
      if (ticket.current === runTicket) {
        const msg = e instanceof Error ? e.message : '';
        setError(msg || t('Không đọc được bộ dữ liệu. Kiểm tra tệp nguồn hoặc tải CSV mới.', 'Cannot read dataset. Check source file or upload a new CSV.'));
      }
    } finally {
      if (ticket.current === runTicket) setLoading(false);
    }
  }

  return (
    <section className="card dataset-reconnect" aria-label={t('Gắn lại tệp dữ liệu nguồn', 'Reconnect source dataset')}>
      <div className="section-head">
        <h3><Database size={17} />{t('Gắn lại tệp dữ liệu nguồn', 'Reconnect source dataset')}</h3>
        <span className="pill amber">{t('THIẾU DỮ LIỆU', 'DATA NEEDED')}</span>
      </div>
      <p>
        {t(
          'Bộ dữ liệu gốc của cấu hình này chưa có trong không gian làm việc hiện tại. Kiến trúc mô hình, cột nhãn và danh sách đặc trưng vẫn được giữ nguyên (hệ thống không tự chuyển về Iris).',
          'The source dataset referenced by this configuration is not in the current workspace. Your model graph, target and feature list are preserved (LAILA will not switch to Iris automatically).',
        )}
      </p>
      <p className="fine">
        {t('Cột nhãn đã lưu', 'Saved target')}: <code>{draft.data.target}</code> ·{' '}
        {t('Đặc trưng đã lưu', 'Saved features')}:{' '}
        {savedFeatures.length
          ? savedFeatures.map((f, i) => <span key={f}>{i > 0 ? ', ' : ''}<code>{f}</code></span>)
          : t('Tất cả cột trừ nhãn', 'All non-target columns')}
      </p>
      <div className="row spaced">
        <label style={{flex: 1, minWidth: 220}}>
          {t('Chọn bộ dữ liệu bảng có sẵn', 'Choose an existing tabular dataset')}
          <select
            aria-label={t('Chọn bộ dữ liệu để gắn lại', 'Dataset to reconnect')}
            value={chosenId}
            disabled={disabled || offline || loading || !compatible.length}
            onChange={e => {
              setChosenId(e.target.value);
              setInspectingId(null);
              setProfile(null);
              setError('');
            }}
          >
            {compatible.map(d => (
              <option key={d.id} value={d.id}>
                {d.name} ({d.kind === 'csv' ? 'CSV' : t('Mẫu', 'Example')} · {String(d.hash || '').slice(0, 8)})
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className="secondary"
          disabled={disabled || offline || loading || !chosenId}
          onClick={() => void inspect(chosenId, target)}
        >
          <Search size={15} />{t('Kiểm tra & gắn dữ liệu', 'Verify & inspect dataset')}
        </button>
        <input
          ref={csvInputRef}
          type="file"
          accept=".csv"
          hidden
          onChange={e => {
            onUploadCsvFile(e.target.files?.[0]);
            e.target.value = '';
          }}
        />
        <button
          type="button"
          className="primary"
          disabled={disabled || offline || loading}
          onClick={() => csvInputRef.current?.click()}
        >
          <Upload size={15} />{t('Tải tệp CSV nguồn mới', 'Upload new source CSV')}
        </button>
      </div>
      {loading && <p role="status">{t('Đang kiểm tra cột và mã băm dữ liệu…', 'Checking columns and dataset checksum…')}</p>}
      {error && (
        <div className="banner error" role="alert">
          <AlertCircle size={16} /><span>{error}</span>
        </div>
      )}
      {selectedDataset && profile && (
        <div className="reconnect-preview">
          <p className="fine">
            <strong>{selectedDataset.name}</strong> · {profile.rows} {t('dòng', 'rows')} · {profileColumns.length}{' '}
            {t('cột', 'columns')}
            {draft.task !== 'regression' && hasTarget && typeof profile.classes === 'number'
              ? ` · ${profile.classes} ${t('lớp', 'classes')}`
              : ''}
          </p>
          {!hasTarget && (
            <div className="banner warning" role="alert">
              <AlertCircle size={16} />
              <span>
                {t(
                  `Tệp này chưa có cột nhãn "${target}". Hãy chọn cột nhãn phù hợp bên dưới hoặc tải đúng tệp CSV.`,
                  `Target column "${target}" was not found. Pick a matching column below or upload the original CSV.`,
                )}
              </span>
            </div>
          )}
          {missingFeatures.length > 0 && (
            <div className="banner warning" role="alert">
              <AlertCircle size={16} />
              <span>
                {t(
                  `Thiếu đặc trưng đã lưu (${missingFeatures.join(', ')}). Nếu xác nhận gắn tệp này, danh sách đặc trưng sẽ đặt lại về toàn bộ cột còn lại.`,
                  `Missing saved features (${missingFeatures.join(', ')}). Confirming will reset selected features to all remaining columns.`,
                )}
              </span>
            </div>
          )}
          {hasTarget && !targetValid && (
            <div className="banner warning" role="alert">
              <AlertCircle size={16} />
              <span>
                {t(
                  'Cột nhãn hiện tại thiếu giá trị hoặc không hợp lệ với bài toán đã chọn.',
                  'The selected target has missing values or is incompatible with the project task.',
                )}
              </span>
            </div>
          )}
          <div className="form-grid">
            <label>
              {t('Cột nhãn sử dụng', 'Target column')}
              <select
                aria-label={t('Cột nhãn gắn lại', 'Reconnected target column')}
                value={hasTarget ? target : ''}
                disabled={loading || disabled}
                onChange={e => {
                  const next = e.target.value;
                  setTarget(next);
                  if (next) void inspect(selectedDataset.id, next);
                }}
              >
                {!hasTarget && <option value="">{t('Chọn cột nhãn…', 'Choose target…')}</option>}
                {profileColumns.map((c: DatasetColumnStat) => (
                  <option key={c.name} value={c.name}>{c.name}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="row spaced">
            <button
              type="button"
              className="primary"
              disabled={disabled || loading || !targetValid}
              onClick={() =>
                onAttach(
                  selectedDataset,
                  profile,
                  target,
                  missingFeatures.length === 0 ? savedFeatures : [],
                )
              }
            >
              <Check size={15} />{t('Xác nhận gắn vào dự án', 'Confirm attachment')}
            </button>
            <button
              type="button"
              className="text-btn"
              disabled={loading}
              onClick={() => {
                ticket.current++;
                setInspectingId(null);
                setProfile(null);
                setError('');
              }}
            >
              {t('Hủy', 'Cancel')}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
