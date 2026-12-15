import {useEffect, useState} from 'react';
import {ExperimentReport} from './ExperimentReport';
import {getLanguage} from './i18n';
import type {StudioApi} from './auth/bootstrap/session';

type Item=Record<string,any>;
const tr=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
export function comparable(a:Item,b:Item) {
  return ['dataset_hash','split_hash'].every(k=>a.manifest?.[k]&&a.manifest[k]===b.manifest?.[k])
    && a.spec?.project?.data?.target && a.spec.project.data.target===b.spec?.project?.data?.target
    && a.spec.project.task===b.spec?.project?.task;
}

function fields(run:Item) {
  const p=run.spec?.project;
  const d=p?.data;
  const graph=(kind:string)=>p?.graphs?.find((g:Item)=>g.kind===kind)?.nodes.map((n:Item)=>[n.type,n.params]);
  return [
    [tr('Bài toán','Task'),p?.task],
    [tr('Cột đích','Target'),d?.target],
    [tr('Dữ liệu','Data'),[run.spec?.dataset?.name,run.manifest?.dataset_hash?.slice(0,12)]],
    [tr('Chia tập','Split'),[d?.train,d?.validation,d?.test,d?.stratify,run.manifest?.split_hash?.slice(0,12)]],
    ['Seed',run.manifest?.seed??p?.training?.seed],
    [tr('Đặc trưng','Features'),run.manifest?.features??d?.features],
    [tr('Tiền xử lý','Preprocessing'),graph('data')],
    [tr('Mô hình','Model'),graph('model')],
    [tr('Huấn luyện','Training'),Object.fromEntries(Object.entries(p?.training??{}).filter(([key])=>!key.includes('code')))],
  ];
}

function Differences({a,b}:{a:Item;b:Item}) {
  const right=fields(b);
  const rows=fields(a).map(([name,value],i)=>[name,JSON.stringify(value),JSON.stringify(right[i][1])]).filter(([,x,y])=>x!==y);
  return <div className="experiment-diff">
    {!comparable(a,b)&&<p role="alert">{tr('Khác mục tiêu, dữ liệu, tập validation hoặc thiếu thông tin. Không xếp hạng trực tiếp.','Target, data or validation differs or cannot be verified. Avoid direct ranking.')}</p>}
    {rows.length?<div className="table-scroll"><table><thead><tr><th>{tr('Thay đổi','Changes')}</th><th>{a.id.slice(0,8)}</th><th>{b.id.slice(0,8)}</th></tr></thead>
      <tbody>{rows.map(([name,x,y])=><tr key={name}><td>{name}</td><td>{x??'—'}</td><td>{y??'—'}</td></tr>)}</tbody>
    </table></div>:<p>{tr('Không có khác biệt trong các trường đã lưu.','No differences in recorded fields.')}</p>}
  </div>
}

export function Experiments({api,project,run,compare,select,copy,blocked}:{
  api:StudioApi;project:string;run:Item|null;compare:Item|null;select:(id:string)=>void;
  copy:(run:Item)=>void;blocked:boolean;
}) {
  const path='/local/experiments/'+project;
  const [history,setHistory]=useState<Item>({runs:[],chosen:null});
  const [filter,setFilter]=useState('');
  const [error,setError]=useState('');
  const [refresh,reload]=useState(0);
  const [busy,setBusy]=useState(false);
  const [edited,edit]=useState<Item|null>(null);
  const [saved,notify]=useState(false);
  useEffect(()=>{
    let active=true;
    api(path).then(r=>{if(active)setHistory(r)}).catch(e=>{if(active)setError(e.message)});
    return ()=>{active=false};
  },[path,refresh,run?.id,run?.state]);
  const current=history.runs.find((x:Item)=>x.id===run?.id);
  const draft=edited?.id===run?.id&&edited?edited:current;
  const chosen=history.chosen===run?.id;
  const submit=async(mark:boolean)=>{
    if(busy||!current)return;
    setBusy(true);setError('');notify(false);
    try{
      if(mark){
        const result=await api(path+'/selection',{previous:history.chosen,chosen:chosen?null:run?.id},'PUT');
        setHistory(prev=>({...prev,chosen:result.chosen}));
      }else{
        const {title,note,revision}=draft;
        const result=await api(path+'/notes/'+draft.id,{title,note,revision},'PUT');
        setHistory(prev=>({...prev,runs:prev.runs.map((r:Item)=>r.id===draft.id?{...draft,...result}:r)}));
        edit(null);notify(true);
      }
    }catch(e:any){setError(e.message)}finally{setBusy(false)}
  };
  return <section className="card experiments">
    <h3>{tr('Sổ thí nghiệm','Experiment notebook')}</h3>
    <div className="form-grid">
      <label>{tr('Lọc theo mô hình hoặc dữ liệu','Filter by model or data')}<input value={filter} onChange={e=>setFilter(e.target.value)}/></label>
      <label>{tr('Lịch sử thí nghiệm','Experiment history')}<select value={run?.id??''} disabled={busy} onChange={e=>{notify(false);select(e.target.value)}}>
        <option value="">{tr('Chọn lượt','Choose run')}</option>
        {history.runs.filter((r:Item)=>[r.model,r.dataset,r.dataset_id,r.title,r.id].join(' ').toLowerCase().includes(filter.toLowerCase())).map((r:Item)=>
          <option key={r.id} value={r.id}>{r.id===history.chosen?'★ ':''}{r.title||r.id.slice(0,8)} · {r.model} · {r.dataset} · v{r.project_revision??'?'}</option>)}
      </select></label>
    </div>
    {current&&<>
      <label>{tr('Tên lượt chạy','Run title')}<input maxLength={80} disabled={busy} value={draft.title} onChange={e=>{notify(false);edit({...draft,title:e.target.value})}}/></label>
      <label>{tr('Ghi chú','Notes')}<textarea maxLength={4000} disabled={busy} value={draft.note} onChange={e=>{notify(false);edit({...draft,note:e.target.value})}}/></label>
      <div className="row spaced">
        <button className="secondary" disabled={busy||draft===current} onClick={()=>submit(false)}>{tr('Lưu ghi chú','Save notes')}</button>
        <button className="secondary" aria-pressed={chosen} disabled={busy||run?.state!=='COMPLETED'} onClick={()=>submit(true)}>{chosen?tr('Bỏ chọn lượt tốt nhất','Unmark best run'):tr('Chọn làm lượt tốt nhất','Mark best run')}</button>
        {run&&run.spec?.project?.backend==='sklearn'&&<button className="secondary" disabled={busy||blocked||!run.spec.project_revision} onClick={()=>copy(run)}>{tr('Tạo dự án từ lượt này','New project from run')}</button>}
        {saved&&<span role="status">{tr('Đã lưu ghi chú','Notes saved')}</span>}
      </div>
    </>}
    {run?.evaluation&&<ExperimentReport key={run.id} run={run} compare={compare} note={draft?.note??''} warning={!!compare&&!comparable(run,compare)}/>}
    {error&&<p role="alert">{error}</p>}
    <button className="text-btn" disabled={busy} onClick={()=>{if(edited&&!confirm(tr('Bỏ ghi chú chưa lưu?','Discard unsaved notes?')))return;edit(null);notify(false);setError('');reload(n=>n+1)}}>{tr('Đọc lại sổ','Refresh notebook')}</button>
    {run&&compare&&run.id!==compare.id&&<Differences a={run} b={compare}/>}
  </section>
}
