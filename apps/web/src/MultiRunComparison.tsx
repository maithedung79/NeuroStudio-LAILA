import { useEffect, useState } from 'react';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { StudioApi } from './auth/bootstrap/session';
import { epochRows, parameterDiff, type Snapshot } from './comparison';
import { reportHtml } from './ExperimentReport';
import { getLanguage, t } from './i18n';
import { statusNames, terminal } from './jobLabels';
import type { ProjectExperimentRun, RunDetail, RunEvent } from './types';

const colors = ['#4178de', '#de7816', '#21916e', '#a85dbe', '#d34e69', '#758321'];
const tr = (vi: string, en: string) => getLanguage() === 'en' ? en : vi;
const names: Record<string, string> = {accuracy:'Accuracy', macro_f1:'Macro F1', rmse:'RMSE', mae:'MAE', r2:'R²', loss:'Loss'};
type Props = {
  api: StudioApi;
  project: string;
  history: ProjectExperimentRun[];
  comparable: (a: RunDetail, b: RunDetail) => unknown;
};

export function MultiRunComparison({ api, project, history, comparable }: Props) {
  const [selected, setSelected] = useState<string[]>([]);
  const [label, setLabel] = useState('');
  const [state, setState] = useState('');
  const [metric, setMetric] = useState('');
  const [query, setQuery] = useState<string[]>([]);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [error, setError] = useState(false);
  const [axis, setAxis] = useState('');
  const active = query.length >= 2;
  const loading = active && !snapshots.length && !error;
  useEffect(() => {
    if (query.length < 2) return;
    let current = true;
    Promise.all(query.map(async id => {
      const [run, events] = await Promise.all([
        api<RunDetail>('/runs/' + id),
        api<RunEvent[]>('/runs/' + id + '/events'),
      ]);
      if (run.project_id !== project || run.kind !== 'train' || run.id !== id) throw new Error('RUN_MISMATCH');
      return { run, events };
    })).then(results => { if (current) setSnapshots(results); })
      .catch(() => { if (current) setError(true); });
    return () => { current = false; };
  }, [query, project, api]);

  function reset(ids: string[]) {
    setSnapshots([]);
    setQuery([]);
    setError(false);
    setSelected(ids);
    setAxis('');
  }
  const matches = history.filter(r =>
    (!state || r.state === state) && (!metric || r.metrics.includes(metric)) &&
    [r.title, r.id, r.model].join(' ').toLocaleLowerCase().includes(label.trim().toLocaleLowerCase()));
  const runs = snapshots.map(s => s.run);
  const warning = runs.slice(1).some(run => !comparable(runs[0], run));
  const changes = parameterDiff(runs);
  const displayed = axis || metric || (runs[0]?.manifest?.task === 'regression' ? 'rmse' : 'accuracy');
  const rows = epochRows(snapshots, displayed);

  function downloadReport() {
    const html = reportHtml(runs, '', warning, getLanguage() === 'en');
    const url = URL.createObjectURL(new Blob([html], {type:'text/html;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'LAILA-comparison.html';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <details className="multi-run">
    <summary>{tr('So sánh nhiều lượt chạy', 'Compare multiple runs')} · 2–6</summary>
    <div className="form-grid">
      <label>{tr('Nhãn hoặc mã lượt', 'Run label or ID')}
        <input value={label} onChange={e => setLabel(e.target.value)} />
      </label>
      <label>{tr('Trạng thái lượt', 'Run status')}<select value={state} onChange={e => setState(e.target.value)}>
        <option value="">{tr('Tất cả', 'All')}</option>
        {[...new Set(history.map(r => r.state))].map(s => <option key={s} value={s}>{t(statusNames[s])}</option>)}
      </select></label>
      <label>{tr('Lọc theo chỉ số', 'Filter by metric')}<select value={metric} onChange={e => setMetric(e.target.value)}>
        <option value="">{tr('Tất cả', 'All')}</option>
        {[...new Set(history.flatMap(r => r.metrics))].map(m => <option key={m} value={m}>{names[m] ?? m}</option>)}
      </select></label>
    </div>
    <div className="comparison-options">
      {matches.map(r => <label key={r.id}>
        <input type="checkbox" checked={selected.includes(r.id)}
          disabled={!terminal.includes(r.state) || (selected.length >= 6 && !selected.includes(r.id))}
          onChange={e => reset(e.target.checked ? [...selected, r.id] : selected.filter(id => id !== r.id))}/>
        {r.title && r.title + ' · '}{r.id.slice(0, 8)} · {r.model} · {t(statusNames[r.state])}
      </label>)}
      {!matches.length && <p>{tr('Không có lượt phù hợp.', 'No matching runs.')}</p>}
    </div>
    <div className="row spaced">
      <button className="secondary" disabled={selected.length < 2 || loading}
        onClick={() => { setError(false); setSnapshots([]); setQuery([...selected]); setAxis(metric); }}>
        {loading ? tr('Đang tải…', 'Loading…') : tr('Đối chiếu', 'Compare selection')} ({selected.length}/6)
      </button>
      <button className="text-btn" onClick={() => reset([])}>{tr('Bỏ chọn tất cả', 'Clear selection')}</button>
    </div>
    {error && <p role="alert">{tr('Không tải được lượt. Hãy chọn lại và thử lại.', 'Could not load runs. Check selection and retry.')}</p>}
    {runs.length >= 2 && <>
      {warning && <p role="alert">{tr('Khác dữ liệu, mục tiêu hoặc cách chia tập. Không xếp hạng trực tiếp.',
        'Data, targets or splits differ or are unknown. Avoid direct ranking.')}</p>}
      <label>{tr('Đường cong theo epoch', 'Curve by epoch')}
        <select value={displayed} onChange={e => setAxis(e.target.value)}>
          {Object.entries(names).map(([key, name]) => <option key={key} value={key}>Validation · {name}</option>)}
          <option value="train_loss">{tr('Huấn luyện', 'Training')} · Loss</option>
        </select>
      </label>
      {rows.length ? <div className="comparison-chart">
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={rows} margin={{top:12,right:18,bottom:6,left:0}}>
            <CartesianGrid strokeDasharray="3 3"/>
            <XAxis dataKey="epoch" type="number" domain={['dataMin','dataMax']} allowDecimals={false}/>
            <YAxis width={51} domain={['auto','auto']} tickFormatter={v => Number(v.toPrecision(3)).toString()}/>
            <Tooltip labelFormatter={value => 'Epoch ' + value} />
            <Legend />
            {runs.map((r, i) => <Line key={r.id} name={r.id.slice(0, 8)} dataKey={'series'+i}
              stroke={colors[i]} strokeWidth={2} strokeDasharray={i % 2 ? '6 3' : undefined}
              isAnimationActive={false} dot={{r:3}} type="linear"/>)}
          </LineChart>
        </ResponsiveContainer>
      </div> : <p>{tr('Không có điểm đo cho chỉ số này.', 'No observations for this metric.')}</p>}
      <div className="table-scroll experiment-diff">
        <table>
          <caption>{tr('Chỉ số cuối và siêu tham số khác nhau', 'Final scores and hyperparameter differences')}</caption>
          <thead><tr><th>{tr('Trường', 'Field')}</th>{runs.map(r => <th key={r.id}>{r.id.slice(0, 8)}</th>)}</tr></thead>
          <tbody>
            {(['accuracy','macro_f1','mae','rmse','r2'] as const).map(key =>
              runs.some(r => r.evaluation?.[key] != null) && <tr key={key}>
                <th>Validation · {names[key]}</th>
                {runs.map(r => <td key={r.id}>{r.evaluation?.[key]?.toFixed(4) ?? '—'}</td>)}
              </tr>)}
            {changes.map(({key, cells}) => <tr key={key}><th>{key}</th>
              {cells.map((value,i) => <td key={runs[i].id}>{value}</td>)}</tr>)}
          </tbody>
        </table>
      </div>
      {!changes.length && <p>{tr('Không có khác biệt về siêu tham số.', 'No hyperparameter differences.')}</p>}
      <p>{tr('Báo cáo chứa tên dự án và nhãn lớp. Kiểm tra trước khi chia sẻ.', 'Review project names and class labels in the report before sharing.')}</p>
      <button className="secondary" onClick={downloadReport}>{tr('Tải báo cáo so sánh A4', 'Download A4 comparison')}</button>
    </>}
  </details>;
}
