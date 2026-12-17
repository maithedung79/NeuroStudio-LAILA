import { useEffect, useRef, useState } from 'react';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { StudioApi } from './auth/bootstrap/session';
import { comparisonLoader, type ComparisonSlot } from './comparisonLoader';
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
  const [slots, setSlots] = useState<ComparisonSlot[]>([]);
  const loader = useRef<ReturnType<typeof comparisonLoader> | null>(null);
  const [axis, setAxis] = useState('');
  const active = query.length >= 2;
  const loading = active && slots.some(slot => slot.detail === 'loading' || slot.detail === 'waiting');
  useEffect(() => {
    setSlots([]);
    if (query.length < 2) return;
    const request = comparisonLoader(api, project, query, setSlots);
    loader.current = request;
    return () => { request.cancel(); loader.current = null; };

  }, [query, project, api]);

  function reset(ids: string[]) {
    setSlots([]);
    setQuery([]);
    setSelected(ids);
    setAxis('');
  }
  const matches = history.filter(r =>
    (!state || r.state === state) && (!metric || r.metrics.includes(metric)) &&
    [r.title, r.id, r.model].join(' ').toLocaleLowerCase().includes(label.trim().toLocaleLowerCase()));
  const snapshots: Snapshot[] = slots.filter(slot => slot.run).map(slot => ({run: slot.run!, events: slot.events ?? []}));
  const runs = snapshots.map(s => s.run);
  const allDetails = query.length >= 2 && query.every(id => slots.some(slot => slot.id === id && slot.detail === 'ready'));
  const missingHistory = slots.some(slot => slot.history !== 'ready');
  const warning = runs.slice(1).some(run => !comparable(runs[0], run));
  const changes = parameterDiff(runs);
  const displayed = axis || metric || (runs[0]?.manifest?.task === 'regression' ? 'rmse' : 'accuracy');
  const rows = epochRows(snapshots, displayed);

  function downloadReport() {
    if (!allDetails) return;
    const html = reportHtml(runs, '', warning, getLanguage() === 'en').replace('</body>', (missingHistory ? '<p>' + tr('Thiếu một phần lịch sử. Báo cáo gồm chỉ số cuối của tất cả lượt đã chọn.', 'Some event history is unavailable. This report includes final scores for every selected run.') + '</p>' : '') + '</body>');
    const url = URL.createObjectURL(new Blob([html], {type:'text/html;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'LAILA-comparison.html';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <details id="comparison-help" tabIndex={-1} className="multi-run">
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
        onClick={() => { setSlots([]); setQuery([...selected]); setAxis(metric); }}>
        {loading ? tr('Đang tải…', 'Loading…') : tr('Đối chiếu', 'Compare selection')} ({selected.length}/6)
      </button>
      <button className="text-btn" onClick={() => reset([])}>{tr('Bỏ chọn tất cả', 'Clear selection')}</button>
    </div>
    {active && <div aria-live="polite" className="comparison-status">
      {query.map((id, index) => {
        const slot = slots.find(item => item.id === id);
        return <div key={id} style={{borderLeft: '4px solid ' + colors[index], paddingLeft: 8}}>
          <strong>{id.slice(0,8)}</strong>
          {(['detail', 'history'] as const).map(part => <span key={part}> · {part === 'detail' ? tr('Chi tiết', 'Details') : tr('Nhật ký', 'History')}
            {' '}{slot?.[part] === 'ready' ? tr('Đã tải', 'Loaded') : slot?.[part] === 'error' ? tr('Không tải được', 'Unavailable') : tr('Đang chờ', 'Waiting')}
            {slot?.[part] === 'error' && <button className="text-btn" onClick={() => loader.current?.retry(id, part)}>{tr('Thử lại', 'Retry')}</button>}
          </span>)}
        </div>;
      })}
    </div>}
    {active && !allDetails && <p role="status">{tr('Đối chiếu chưa đầy đủ. Chờ hoặc thử lại từng phần bị lỗi.', 'Comparison is incomplete. Wait or retry the unavailable parts.')}</p>}
    {runs.length >= 1 && <>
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
              stroke={colors[query.indexOf(r.id)]} strokeWidth={2} strokeDasharray={i % 2 ? '6 3' : undefined}
              isAnimationActive={false} dot={{r:3}} type="linear"/>)}
          </LineChart>
        </ResponsiveContainer>
      </div> : <p>{tr('Không có điểm đo cho chỉ số này.', 'No observations for this metric.')}</p>}
      <div className="table-scroll experiment-diff">
        <table>
          <caption>{tr('Chỉ số cuối và siêu tham số khác nhau', 'Final scores and hyperparameter differences')}</caption>
          <thead><tr><th>{tr('Trường', 'Field')}</th>{query.map(id => <th key={id}>{id.slice(0, 8)}</th>)}</tr></thead>
          <tbody>
            {(['accuracy','macro_f1','mae','rmse','r2'] as const).map(key =>
              runs.some(r => r.evaluation?.[key] != null) && <tr key={key}>
                <th>Validation · {names[key]}</th>
                {query.map(id => <td key={id}>{runs.find(r => r.id === id)?.evaluation?.[key]?.toFixed(4) ?? '—'}</td>)}
              </tr>)}
            {changes.map(({key, cells}) => <tr key={key}><th>{key}</th>
              {query.map(id => <td key={id}>{cells[runs.findIndex(r => r.id === id)] ?? '—'}</td>)}</tr>)}
          </tbody>
        </table>
      </div>
      {!changes.length && <p>{tr('Không có khác biệt về siêu tham số.', 'No hyperparameter differences.')}</p>}
      <p>{tr('Báo cáo chứa tên dự án và nhãn lớp. Kiểm tra trước khi chia sẻ.', 'Review project names and class labels in the report before sharing.')}</p>
      <button className="secondary" disabled={!allDetails} onClick={downloadReport}>{tr('Tải báo cáo so sánh A4', 'Download A4 comparison')}</button>
    </>}
  </details>;
}
