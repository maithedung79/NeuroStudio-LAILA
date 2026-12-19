import { useEffect, useState } from 'react';
import { Activity, ArrowRight, RotateCcw, Square } from 'lucide-react';
import type { StudioApi } from './auth/bootstrap/session';
import { formatComputeDuration, formatResetTime, type ComputeUsage } from './computeFormat';
import { getLanguage, t } from './i18n';
import { statusNames, taskNames, terminal } from './jobLabels';
import type { RunSummary } from './types';
import { useRunHistory } from './useRunHistory';
import { pollScheduler } from './pollScheduler';

type Job = {
  id: string;
  name?: string;
  kind: string;
  state: string;
  created: number;
  compute_seconds?: number;
  compute_resource?: 'cpu'|'gpu';
  error?: string | null;
  project_id?: string | null;
  project_revision?: number | null;
  model_type?: string | null;
  dataset_name?: string | null;
  split_summary?: string | null;
};
type Resources = {
  cpu_percent: number;
  ram?: { used_gb: number; total_gb: number };
  gpus?: { index: number; name: string; utilization_percent: number; memory_used_mb: number; memory_total_mb: number }[];
  gpu_error?: string;
};
type Props = {
  api: StudioApi;
  jobs: Job[];
  queue?: { active: number; limit: number } | null;
  queuePosition?: number | null;
  compute?: ComputeUsage | null;
  gpuCompute?:ComputeUsage|null;
  onError: (error: unknown) => void;
  onOpenRun?: (job: Job) => void;
  onRetryRun?: (job: Job) => void;
};

export function TaskManager({ api, jobs, onError, queue, queuePosition, compute, gpuCompute, onOpenRun, onRetryRun }: Props) {
  const en = getLanguage() === 'en';
  const [usage, setUsage] = useState<Resources | null>(null);
  const [filter, setFilter] = useState('active');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let live = true, pending = false;
    async function poll() {
      if (pending) return;
      pending = true;
      try {
        const result = await api<Resources>('/system/resources');
        if (live) setUsage(result);
      } catch (error) {
        if (live) onError(error);
      } finally {
        pending = false;
      }
    }
    void poll();
    const timer = pollScheduler(poll, () => document.visibilityState === 'hidden' ? 30000 : 3000, {
      set: (cb, ms) => window.setTimeout(cb, ms),
      clear: id => window.clearTimeout(id as number | undefined),
    });
    const wake = () => { if (document.visibilityState !== 'hidden') timer.refresh(); };
    document.addEventListener('visibilitychange', wake);
    return () => { live = false; timer.stop(); document.removeEventListener('visibilitychange', wake); };
  }, [api]);

  const history = useRunHistory({
    api,
    state: filter === 'failed' ? 'FAILED' : undefined,
    enabled: filter !== 'active',
    liveJobs: jobs as RunSummary[],
  });

  const active = jobs.filter(job => !terminal.includes(job.state));
  const visible: Job[] = filter === 'active' ? active : (history.items as Job[]);
  const free = queue ? Math.max(0, queue.limit - queue.active) : 0;
  async function cancel(id: string) {
    setBusy(true);
    try {
      await api('/runs/' + id + '/cancel', {});
    } catch (error) {
      onError(error);
    } finally {
      setBusy(false);
    }
  }

  return <div className="content task-manager">
    <div className="page-heading">
      <div>
        <h1>{en ? 'Task manager' : 'Quản lý tác vụ'}</h1>
        <p>{queue
          ? en ? 'Your jobs take turns with other accounts. Hardware usage covers the whole server.'
            : 'Tác vụ của bạn chạy luân phiên với các tài khoản khác. Thống kê phần cứng tính trên toàn máy chủ.'
          : en ? 'Local jobs and machine usage. Hardware statistics include all processes on this device.'
            : 'Tác vụ cục bộ và tài nguyên máy. Thống kê phần cứng bao gồm mọi tiến trình trên máy này.'}</p>
      </div>
      <Activity size={30}/>
    </div>
    <div className={compute ? 'stats' : 'stats three'}>
      <div className="stat"><span>CPU</span><strong>{usage?.cpu_percent ?? '-'}%</strong></div>
      <div className="stat"><span>RAM</span><strong>{usage?.ram?.used_gb ?? '-'} / {usage?.ram?.total_gb ?? '-'} GB</strong></div>
      <div className="stat queue-summary">
        <span>{en ? 'Queued / running' : 'Đang chờ / chạy'}</span>
        <strong>{queue ? queue.active + ' / ' + queue.limit : active.length}</strong>
        {queue && <small role="status">{free
          ? (en ? 'Available slots: ' : 'Còn trống: ') + free
          : en ? 'Queue full. Wait for a job to finish or cancel one.' : 'Đã đầy. Hãy chờ hoặc hủy một tác vụ.'}</small>}
        {queuePosition != null && queuePosition > 0 && (
          <small className="queue-turn">
            {en ? `Queue turn: #${queuePosition}` : `Vị trí lượt chờ: #${queuePosition}`}
          </small>
        )}
      </div>
      {compute && (
        <div className="stat compute-summary">
          <span>{en ? 'CPU quota' : 'Hạn mức CPU'}</span>
          <strong>
            {formatComputeDuration(compute.used_seconds, en)} / {formatComputeDuration(compute.limit_seconds, en)}
          </strong>
          <small>
            {compute.remaining_seconds > 0
              ? (en
                  ? `Remaining: ${formatComputeDuration(compute.remaining_seconds, en)}`
                  : `Còn lại: ${formatComputeDuration(compute.remaining_seconds, en)}`)
              : (en
                  ? `Quota reached${compute.reset_at ? ' · resets ' + formatResetTime(compute.reset_at, en) : ''}`
                  : `Hết hạn mức${compute.reset_at ? ' · hồi ' + formatResetTime(compute.reset_at, en) : ''}`)}
          </small>
        </div>
      )}
    </div>
    {gpuCompute&&<section className="card gpu-compute-summary">
      <h3>{en?'GPU slot quota':'Hạn mức thời gian GPU'}</h3>
      <p>{formatComputeDuration(gpuCompute.used_seconds,en)} / {formatComputeDuration(gpuCompute.limit_seconds,en)} · {en?'Remaining: ':'Còn lại: '}{formatComputeDuration(gpuCompute.remaining_seconds,en)}</p>
      {gpuCompute.reset_at&&<p>{en?'Resets: ':'Hồi hạn mức: '}{formatResetTime(gpuCompute.reset_at,en)}</p>}
    </section>}
    <section className="card">
      <div className="section-head">
        <h2>
          {en ? 'Jobs' : 'Tác vụ'}
          {filter !== 'active' && history.total > 0 ? ` (${visible.length}/${history.total})` : ''}
        </h2>
        <select aria-label={en ? 'Job filter' : 'Lọc tác vụ'} value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="active">{en ? 'Active' : 'Đang hoạt động'}</option>
          <option value="all">{en ? 'All jobs' : 'Tất cả'}</option>
          <option value="failed">{en ? 'Failed' : 'Có lỗi'}</option>
        </select>
      </div>
      {filter !== 'active' && history.error && (
        <div className="banner error" role="alert">
          <span>{history.error}</span>
          <button type="button" className="secondary" onClick={() => void history.refresh()}>
            {en ? 'Retry' : 'Thử lại'}
          </button>
        </div>
      )}
      {filter !== 'active' && history.loading && visible.length === 0 ? (
        <p className="fine" role="status">{en ? 'Loading job history…' : 'Đang tải lịch sử tác vụ…'}</p>
      ) : visible.length ? <><div className="table-scroll"><table>
        <thead><tr>
          <th>{en ? 'Job' : 'Tác vụ'}</th><th>{en ? 'State' : 'Trạng thái'}</th>
          <th>{en ? 'Created' : 'Thời điểm tạo'}</th><th>{en ? 'Actions' : 'Thao tác'}</th>
        </tr></thead>
        <tbody>{visible.map(job => <tr key={job.id}>
          <td><strong>{job.name || t(taskNames[job.kind] || job.kind)}</strong> <small>{job.id.slice(0, 8)}</small>
            {job.kind === 'train' && (job.model_type || job.dataset_name || job.project_revision) && (
              <div className="fine">
                {[job.project_revision ? `v${job.project_revision}` : null, job.model_type, job.dataset_name, job.split_summary].filter(Boolean).join(' · ')}
              </div>
            )}
            {job.error && <p className="error-text">{t(job.error)}</p>}</td>
          <td>{t(statusNames[job.state] || job.state)}
            {typeof job.compute_seconds === 'number' && job.compute_seconds > 0 && (
              <div className="fine">{job.compute_resource==='gpu'?'GPU slot':'CPU'}: {formatComputeDuration(job.compute_seconds, en)}</div>
            )}
          </td>
          <td>{new Date(job.created * 1000).toLocaleString(en ? 'en-US' : 'vi-VN')}</td>
          <td><div className="row">{!terminal.includes(job.state) && <button className="secondary"
            disabled={busy || job.state === 'CANCEL_REQUESTED'} onClick={() => void cancel(job.id)}>
            <Square size={14}/>{en ? 'Cancel' : 'Hủy'}
          </button>}
          {job.kind === 'train' && job.project_id && onOpenRun && <button className="text-btn" onClick={() => onOpenRun(job)}>
            {en ? 'Open' : 'Mở'}<ArrowRight size={13}/>
          </button>}
          {job.kind === 'train' && job.project_id && ['FAILED', 'CANCELLED', 'INTERRUPTED'].includes(job.state) && onRetryRun && <button className="secondary" disabled={busy} onClick={() => onRetryRun(job)}>
            <RotateCcw size={13}/>{en ? 'Retry' : 'Chạy lại'}
          </button>}</div></td>
        </tr>)}</tbody>
      </table></div>
      {filter !== 'active' && history.hasMore && (
        <button
          type="button"
          className="secondary spaced"
          disabled={history.loadingMore}
          onClick={() => void history.loadMore()}
        >
          {history.loadingMore ? (en ? 'Loading more…' : 'Đang tải thêm…') : (en ? 'Load more history' : 'Tải thêm lịch sử')}
        </button>
      )}
      </> : <p className="fine">{filter === 'active'
        ? en ? 'No queued or running jobs.' : 'Không có tác vụ đang chờ hoặc đang chạy.'
        : filter === 'failed' ? en ? 'No failed jobs.' : 'Không có tác vụ bị lỗi.'
        : en ? 'No jobs yet.' : 'Chưa có tác vụ.'}</p>}
    </section>
    <section className="card">
      <h2>GPU</h2>
      {usage?.gpus?.length ? usage.gpus.map(g => <div className="column-stat" key={g.index}>
        <strong>GPU {g.index} - {g.name}</strong>
        <span>{g.utilization_percent}% - {g.memory_used_mb} / {g.memory_total_mb} MB</span>
      </div>) : <p>{en ? 'No NVIDIA GPU statistics available. CPU training remains available.'
        : 'Không đọc được thống kê NVIDIA GPU. Có thể huấn luyện bằng CPU.'}</p>}
      {usage?.gpu_error && <details><summary>{en ? 'Device details' : 'Chi tiết thiết bị'}</summary><pre>{usage.gpu_error}</pre></details>}
    </section>
  </div>;
}
