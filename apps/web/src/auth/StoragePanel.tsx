import { useEffect, useRef, useState } from 'react';
import { HardDrive, RefreshCw, Trash2 } from 'lucide-react';
import { formatComputeDuration, formatResetTime, type ComputeUsage } from '../computeFormat';
import { getLanguage } from '../i18n';
import { WorkspaceError, type StudioApi } from './bootstrap/session';

type Target = 'runs' | 'trash' | 'unused';
type Report = {
  bytes: number;
  files: number;
  limit_bytes: number;
  limit_files: number;
  reserved_bytes: number;
  reserved_files: number;
  categories: Record<string, number>;
  busy: boolean;
  compute?: ComputeUsage | null;
  pending: number;
  actions: Record<Target, {count: number; confirmation: string}>;
};

export function StoragePanel({ api, reload, disabled }: {
  api: StudioApi;
  reload: () => Promise<void>;
  disabled: boolean;
}) {
  const en = getLanguage() === 'en';
  const [report, setReport] = useState<Report | null>(null);
  const [pending, setPending] = useState(false);
  const [selection, setSelection] = useState<Target | null>(null);
  const [feedback, setFeedback] = useState('');
  const [error, setError] = useState('');
  const dialog = useRef<HTMLDialogElement>(null);
  const latest = useRef(0);
  const format = Intl.NumberFormat(en ? 'en-US' : 'vi-VN', { maximumFractionDigits: 1 });

  function size(value: number) {
    const unit = Math.min(4, Math.floor(Math.log(Math.max(value, 1)) / Math.log(1024)));
    return format.format(value / (1024 ** unit)) + ' ' + ['B', 'KiB', 'MiB', 'GiB', 'TiB'][unit];
  }
  const categories: Record<string, string> = {
    config: en ? 'Projects, versions & metadata' : 'Dự án, phiên bản và thông tin lưu',
    datasets: en ? 'Datasets' : 'Bộ dữ liệu',
    runs: en ? 'Runs and models' : 'Lượt chạy và mô hình',
    exports: en ? 'Exports' : 'Gói xuất',
    uploads: en ? 'Prediction samples' : 'Mẫu dự đoán',
  };
  const actions: Record<Target, [string, string]> = {
    trash: en
      ? ['Empty trash', 'Permanently delete the projects in the trash, their versions, runs, models and exports. Active projects and copies are kept.']
      : ['Dọn thùng rác', 'Xóa vĩnh viễn các dự án trong thùng rác cùng phiên bản, lượt chạy, mô hình và gói xuất của chúng. Các dự án đang dùng và bản sao được giữ lại.'],
    runs: en
      ? ['Clear run history', 'Permanently delete all jobs, models, prediction samples, exports and failed imports. Keep projects and imported datasets.']
      : ['Xóa lịch sử chạy', 'Xóa vĩnh viễn toàn bộ tác vụ, mô hình, mẫu dự đoán, gói xuất và tệp nhập bị lỗi. Giữ lại dự án và bộ dữ liệu đã nhập thành công.'],
    unused: en
      ? ['Delete unused datasets', 'Permanently delete datasets with no links to projects, older versions, jobs or derived datasets.']
      : ['Xóa dữ liệu không dùng', 'Xóa vĩnh viễn các bộ dữ liệu không còn liên kết với dự án, phiên bản cũ, tác vụ hay bộ dữ liệu khác.'],
  };
  async function refresh() {
    const id = ++latest.current;
    setPending(true);
    setError('');
    setFeedback('');
    try {
      const value = await api<Report>('/account/storage');
      if (id === latest.current) setReport(value);
    } catch {
      if (id === latest.current) setError(en ? 'Could not load storage. Try again.' : 'Chưa tải được dung lượng. Hãy thử lại.');
    } finally {
      if (id === latest.current) setPending(false);
    }
  }
  useEffect(() => {
    void refresh();
    return () => { latest.current++; };
  }, [api]);
  useEffect(() => {
    if (selection && !dialog.current?.open) dialog.current?.showModal();
  }, [selection]);
  async function clean() {
    if (!selection || !report || pending || disabled) return;
    setPending(true);
    setError('');
    setFeedback('');
    dialog.current?.close();
    try {
      const value = await api<Report>('/account/cleanup', { target: selection, confirmation: report.actions[selection].confirmation });
      setReport(value);
      setFeedback(en ? 'Cleanup complete.' : 'Đã dọn dữ liệu.');
      await reload();
    } catch (err) {
      if (err instanceof WorkspaceError && err.status === 409) {
        await refresh();
        setError(en ? 'Review the updated list before continuing.' : 'Kiểm tra lại danh sách vừa cập nhật trước khi tiếp tục.');
      } else {
        setError(en ? 'Refresh to check your storage.' : 'Bấm làm mới để kiểm tra lại dung lượng.');
      }
    } finally {
      setPending(false);
    }
  }
  const locked = pending || disabled;
  return (
    <section className="card storage-panel" aria-busy={pending}>
      <div className="storage-header">
        <h2><HardDrive size={19}/>{en ? 'Storage' : 'Dung lượng'}</h2>
        <button type="button" className="text-btn" disabled={locked} onClick={refresh} aria-label={en ? 'Refresh storage' : 'Làm mới dung lượng'}>
          <RefreshCw size={16}/>
        </button>
      </div>
      {report && <>
        <strong>{size(report.bytes)} / {size(report.limit_bytes)}</strong>
        <progress aria-label={en ? 'Used storage' : 'Dung lượng đã dùng'} value={Math.min(report.limit_bytes,report.bytes)} max={report.limit_bytes} />
        <small>{format.format(report.files)} / {format.format(report.limit_files)} {en ? 'files' : 'tệp'}</small>
        <dl>
          {Object.entries(categories).map(([key,name]) => <div key={key}>
            <dt>{name}</dt><dd>{size(report.categories[key])}</dd>
          </div>)}
        </dl>
        {report.compute && (
          <div className="compute-quota-block">
            <div className="storage-header">
              <span>{en ? 'CPU compute time' : 'Thời gian CPU chu kỳ'}</span>
              <strong>
                {formatComputeDuration(report.compute.used_seconds, en)} / {formatComputeDuration(report.compute.limit_seconds, en)}
              </strong>
            </div>
            <progress
              aria-label={en ? 'Used CPU compute time' : 'Thời gian CPU đã dùng'}
              value={Math.min(report.compute.limit_seconds, report.compute.used_seconds)}
              max={report.compute.limit_seconds}
            />
            <small>
              {report.compute.remaining_seconds > 0
                ? (en
                    ? `Remaining ${formatComputeDuration(report.compute.remaining_seconds, en)} in rolling ${Math.round(report.compute.window_seconds / 3600)}h window.`
                    : `Còn ${formatComputeDuration(report.compute.remaining_seconds, en)} trong cửa sổ ${Math.round(report.compute.window_seconds / 3600)} giờ.`)
                : (en
                    ? `CPU quota exceeded${report.compute.reset_at ? '. Resets at ' + formatResetTime(report.compute.reset_at, en) : ''}.`
                    : `Đã hết hạn mức CPU${report.compute.reset_at ? '. Hồi lúc ' + formatResetTime(report.compute.reset_at, en) : ''}.`)}
            </small>
          </div>
        )}
        {report.busy && <p role="status">
          {en ? 'Wait for active jobs or cancel them to free reserved space.' : 'Chờ hoặc hủy tác vụ để giải phóng phần dung lượng đã giữ chỗ.'}
          {' '}{size(report.reserved_bytes)} · {report.reserved_files} {en ? 'files' : 'tệp'}
        </p>}
        {(Object.keys(actions) as Target[]).map(key =>
          <button key={key} type="button" className="secondary cleanup-button"
            disabled={locked || report.busy || !report.actions[key].count} onClick={() => setSelection(key)}>
            <Trash2 size={15}/>{actions[key][0]} <span>{report.actions[key].count}</span>
          </button>)}
        <small>{en ? 'Clear run history first to release datasets still linked to jobs.' : 'Dọn lịch sử chạy trước để bỏ liên kết giữa tác vụ và bộ dữ liệu.'}</small>
        {report.pending > 0 && <p role="status">{en ? 'Some files are awaiting removal on the server.' : 'Máy chủ còn một số tệp đang chờ xóa.'}</p>}
        <dialog ref={dialog} onClose={() => setSelection(null)} aria-labelledby="storage-confirm-title">
          {selection && <>
            <h2 id="storage-confirm-title">{actions[selection][0]} ({report.actions[selection].count})</h2>
            <p>{actions[selection][1]}</p>
            <div className="row">
              <button className="secondary" type="button" autoFocus onClick={() => dialog.current?.close()}>{en ? 'Cancel' : 'Hủy'}</button>
              <button className="primary destructive" type="button" disabled={locked} onClick={clean}>{en ? 'Delete permanently' : 'Xóa vĩnh viễn'}</button>
            </div>
          </>}
        </dialog>
      </>}
      {error && <p role="alert" className="auth-banner-error">{error}</p>}
      {feedback && <p role="status" className="auth-banner-status">{feedback}</p>}
    </section>
  );
}
