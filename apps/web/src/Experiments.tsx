import {MultiRunComparison} from './MultiRunComparison';
import {useEffect, useRef, useState} from 'react';
import {ExperimentReport} from './ExperimentReport';
import {getLanguage} from './i18n';
import type {StudioApi} from './auth/bootstrap/session';
import type {Graph,GraphNode,ProjectExperimentRun,ProjectExperimentsResponse,RunDetail} from './types';

const tr=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
export function comparable(a:RunDetail,b:RunDetail) {
  return !!a.manifest?.dataset_hash && a.manifest.dataset_hash===b.manifest?.dataset_hash
    && !!a.manifest?.split_hash && a.manifest.split_hash===b.manifest?.split_hash
    && a.spec?.project?.data?.target && a.spec.project.data.target===b.spec?.project?.data?.target
    && a.spec.project.task===b.spec?.project?.task;
}

function fields(run:RunDetail):Array<[string,unknown]> {
  const p=run.spec?.project;
  const d=p?.data;
  const graph=(kind:string)=>p?.graphs?.find((g:Graph)=>g.kind===kind)?.nodes.map((n:GraphNode)=>[n.type,n.params]);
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

function Differences({a,b}:{a:RunDetail;b:RunDetail}) {
  const right=fields(b);
  const rows=fields(a).map(([name,value],i):[string,string,string]=>[name,JSON.stringify(value)??'—',JSON.stringify(right[i][1])??'—']).filter(([,x,y])=>x!==y);
  return <div className="experiment-diff">
    {!comparable(a,b)&&<p role="alert">{tr('Khác mục tiêu, dữ liệu, tập validation hoặc thiếu thông tin. Không xếp hạng trực tiếp.','Target, data or validation differs or cannot be verified. Avoid direct ranking.')}</p>}
    {rows.length?<div className="table-scroll"><table><thead><tr><th>{tr('Thay đổi','Changes')}</th><th>{a.id.slice(0,8)}</th><th>{b.id.slice(0,8)}</th></tr></thead>
      <tbody>{rows.map(([name,x,y])=><tr key={name}><td>{name}</td><td>{x}</td><td>{y}</td></tr>)}</tbody>
    </table></div>:<p>{tr('Không có khác biệt trong các trường đã lưu.','No differences in recorded fields.')}</p>}
  </div>
}

// Keep drafts in this workspace tab across navigation, never in shared storage.
export function useExperimentDrafts(){
  const [edits,setEdits]=useState<Record<string,ProjectExperimentRun>>({});
  function put(draft:ProjectExperimentRun){
    setEdits(prev=>({...prev,[draft.id]:draft}));
  }
  function discard(id:string){
    setEdits(prev=>{
      const next={...prev};
      delete next[id];
      return next;
    });
  }
  return {edits,put,discard,dirty:Object.keys(edits).length>0};
}

export function Experiments({api,project,run,compare,select,copy,blocked,notes}:{
  api:StudioApi;project:string;run:RunDetail|null;compare:RunDetail|null;select:(id:string)=>void;
  copy:(run:RunDetail)=>void;blocked:boolean;notes:ReturnType<typeof useExperimentDrafts>;
}) {
  const path='/experiments/'+project;
  const [history,setHistory]=useState<ProjectExperimentsResponse>({runs:[],chosen:null});
  const [filter,setFilter]=useState('');
  const [error,setError]=useState<{id?:string;message:string}|null>(null);
  const [refresh,reload]=useState(0);
  const [working,setWorking]=useState(false);
  const {edits,put,discard}=notes;
  const saving=!!(run&&edits[run.id]?.saving);
  const busy=working||saving;
  const [saved,notify]=useState<string|null>(null);
  const read=useRef(0);
  useEffect(()=>{
    const request=++read.current;
    api<ProjectExperimentsResponse>(path).then(r=>{if(request===read.current)setHistory(r)})
      .catch((e:unknown)=>{if(request===read.current)setError({message:e instanceof Error?e.message:String(e)})});
    return ()=>{read.current++};
  },[path,refresh,run?.id,run?.state,saving]);
  const current=history.runs.find((x)=>x.id===run?.id);
  const draft=current&&(edits[current.id]??current);
  const chosen=history.chosen===run?.id;
  const matches=history.runs.filter((r)=>[r.model,r.dataset,r.dataset_id,r.title,r.id].join(' ').toLowerCase().includes(filter.toLowerCase()));
  function edit(next:ProjectExperimentRun){
    notify(null);
    put({...next,saveError:undefined});
  }
  function refreshNotebook(){
    if(current&&edits[current.id]){
      if(!confirm(tr('Bỏ ghi chú chưa lưu của lượt này?','Discard unsaved notes for this run?')))return;
      discard(current.id);
    }
    notify(null);setError(null);reload(n=>n+1);
  }
  const submit=async(mark:boolean)=>{
    if(busy||!current||!draft)return;
    setWorking(true);setError(null);notify(null);
    try{
      if(mark){
        const result=await api<{chosen:string|null}>(path+'/selection',{previous:history.chosen,chosen:chosen?null:run?.id},'PUT');
        read.current++;
        setHistory(prev=>({...prev,chosen:result.chosen}));
      }else{
        const {title,note,revision}=draft;
        put({...draft,saving:true,saveError:undefined});
        const result=await api<Partial<ProjectExperimentRun>>(path+'/notes/'+draft.id,{title,note,revision},'PUT');
        read.current++;
        setHistory(prev=>({...prev,runs:prev.runs.map((r)=>r.id===draft.id?{...r,title:title.trim(),note,...result}:r)}));
        discard(draft.id);notify(draft.id);
      }
    }catch(e:unknown){
      const msg=e instanceof Error?e.message:String(e);
      if(mark)setError({id:current.id,message:msg});
      else put({...draft,saving:false,saveError:msg});
    }finally{setWorking(false)}
  };
  return <section className="card experiments">
    <h3>{tr('Sổ thí nghiệm','Experiment notebook')}</h3>
    <div className="form-grid">
      <label>{tr('Lọc theo mô hình hoặc dữ liệu','Filter by model or data')}<input value={filter} onChange={e=>setFilter(e.target.value)}/></label>
      <label>{tr('Lịch sử thí nghiệm','Experiment history')}<select value={run?.id??''} disabled={busy} onChange={e=>select(e.target.value)}>
        <option value="">{tr('Chọn lượt','Choose run')}</option>
        {current&&!matches.includes(current)&&<option disabled value={current.id}>{current.title||current.id.slice(0,8)} · {tr('Ngoài bộ lọc','Outside filter')}</option>}
        {matches.map((r)=>
          <option key={r.id} value={r.id}>{r.id===history.chosen?'★ ':''}{r.title||r.id.slice(0,8)} · {r.model} · {r.dataset} · v{r.project_revision??'?'}</option>)}
      </select></label>
    </div>
    <MultiRunComparison api={api} history={history.runs} project={project} comparable={comparable}/>
    {current&&draft&&<>
      <label>{tr('Tên lượt chạy','Run title')}<input maxLength={80} disabled={busy} value={draft.title} onChange={e=>edit({...draft,title:e.target.value})}/></label>
      <label>{tr('Ghi chú','Notes')}<textarea maxLength={4000} disabled={busy} value={draft.note} onChange={e=>edit({...draft,note:e.target.value})}/></label>
      <div className="row spaced">
        <button className="secondary" disabled={busy||draft===current} onClick={()=>submit(false)}>{tr('Lưu ghi chú','Save notes')}</button>
        <button className="secondary" aria-pressed={chosen} disabled={busy||run?.state!=='COMPLETED'} onClick={()=>submit(true)}>{chosen?tr('Bỏ chọn lượt tốt nhất','Unmark best run'):tr('Chọn làm lượt tốt nhất','Mark best run')}</button>
        {run&&run.spec?.project?.backend==='sklearn'&&<button className="secondary" disabled={busy||blocked||!run.spec.project_revision} onClick={()=>copy(run)}>{tr('Tạo dự án từ lượt này','New project from run')}</button>}
        {saved===current.id&&<span role="status">{tr('Đã lưu ghi chú','Notes saved')}</span>}
        {draft!==current&&<span role="status">{tr('Ghi chú chưa lưu','Unsaved notes')}</span>}
      </div>
    </>}
    {run?.evaluation&&<ExperimentReport key={run.id} run={run} compare={compare} note={draft?.note??''} warning={!!compare&&!comparable(run,compare)}/>}
    {error&&(!error.id||error.id===current?.id)&&<p role="alert">{error.message}</p>}
    {draft?.saveError&&<p role="alert">{draft.saveError}</p>}
    <button className="text-btn" disabled={busy} onClick={refreshNotebook}>{tr('Đọc lại sổ','Refresh notebook')}</button>
    {run&&compare&&run.id!==compare.id&&<Differences a={run} b={compare}/>}
  </section>
}
