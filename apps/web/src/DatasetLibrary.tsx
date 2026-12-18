import {useEffect, useState} from 'react';
import {getLanguage} from './i18n';
import {terminal} from './jobLabels';
import type {StudioApi} from './auth/bootstrap/session';
import type {DatasetColumnStat,DatasetDescriptor,DatasetPreviewRow,DatasetProfile,RunDetail,RunSummary,SavedProjectRecord} from './types';

const fold = (s:string) => s.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replace(/đ/g,'d').trim();

export function DatasetLibrary({api,datasets,projects,jobs,create,explore,disabled,accountMode=false,offline=false}:{
  api:StudioApi; datasets:DatasetDescriptor[]; projects:SavedProjectRecord[]; jobs:RunSummary[]; disabled:boolean;
  accountMode?:boolean; tabularOnly?:boolean; offline?:boolean;
  create:(data:DatasetDescriptor,profile:DatasetProfile,target:string,task:string)=>void;
  explore:(id:string,target:string)=>void;
}) {
  const t=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
  const [query,setQuery]=useState('');
  const [data,choose]=useState<DatasetDescriptor|null>(null);
  const [task,setTask]=useState('classification');
  const [target,setTarget]=useState('');
  const [profile,setProfile]=useState<DatasetProfile|null>(null);
  const [failed,setFailed]=useState(false);
  const [attempt,retry]=useState(0);
  const items=datasets.filter(d=>['csv','iris','diabetes'].includes(d.kind)&&fold(d.name).includes(fold(query)));
  useEffect(()=>{
    if(!data)return;
    let active=true;
    setFailed(false);
    setProfile(null);
    (async()=>{
      await api('/datasets/'+data.id+'/verify');
      if(!active)return;
      const job=await api<{id:string}>('/datasets/'+data.id+'/profile',{target:target||'target',library:true});
      while(active){
        const detail=await api<RunDetail>('/runs/'+job.id);
        if(!active)return;
        if(terminal.includes(detail.state)){
          if(detail.state!=='COMPLETED')throw Error();
          const p=detail.result as DatasetProfile|null;
          if(!p?.columns?.length)throw Error();
          if(!target&&!p.columns.some((c:DatasetColumnStat)=>c.name==='target')){
            setTarget(p.columns[p.columns.length-1].name);
            return;
          }
          setProfile(p);
          return;
        }
        await new Promise(resolve=>setTimeout(resolve,600));
      }
    })().catch(()=>{if(active)setFailed(true)});
    return ()=>{active=false};
  },[data,target,attempt]);
  const cols=profile?.columns??[];
  const previewRows=((profile?.kind==='tabular'&&Array.isArray(profile.preview))?profile.preview:[]) as DatasetPreviewRow[];
  const label=target||'target';
  const noFeatures=!!profile&&!cols.some(c=>c.name!==label);
  const infiniteTarget=task==='regression'&&(cols.find(c=>c.name===label)?.nonfinite??0)>0;
  const invalid=!!profile&&(noFeatures||infiniteTarget||(profile.target_missing??0)>0||!cols.some((c:DatasetColumnStat)=>c.name===label)||
    (task==='classification'?((profile.classes??0)<2||(profile.classes??0)>1000):!profile.summary?.[label]));
  return <details className="card dataset-library">
    <summary><strong>{accountMode?t('Thư viện dữ liệu của bạn','Your datasets'):t('Dữ liệu trên máy','Local datasets')}</strong></summary>
    {offline&&<p role="status">{t('Dịch vụ CPU đang tạm dừng nên chưa thể kiểm tra hoặc tạo dự án từ dữ liệu mới.','CPU service is offline; dataset verification is paused.')}</p>}
    {jobs.some(j=>j.kind==='import'&&!terminal.includes(j.state))&&
      <p role="status">{t('Đang nhập tệp. Xem tiến độ trong Quản lý tác vụ.','Import in progress. Check Task manager.')}</p>}
    {!data?<><label>{t('Tìm bộ dữ liệu','Find a dataset')}<input value={query} onChange={e=>setQuery(e.target.value)}/></label>
      {!items.length&&<p>{t('Không có kết quả.','No matches.')}</p>}
      {items.map(d=>{
        const users=projects.filter(p=>p.project.data.dataset_id===d.id);
        const rows=d.rows??(d.kind==='iris'?150:d.kind==='diabetes'?442:null);
        const counts=d.split_counts;
        return <div className="row spaced" key={d.id}>
          <button className="secondary" disabled={disabled||offline} onClick={()=>{
            setProfile(null);setFailed(false);choose(d);setTask(d.task||'classification');setTarget(d.target||'');
          }}>{d.name} · {d.hash?.slice(0,12)}</button>
          <span>{d.kind==='csv'?'CSV':t('Mẫu','Example')} · {rows!=null?rows+' '+t('dòng','rows')+' · ':''}
            {counts?['train','validation','test'].map(k=>k+' '+counts[k]).join(' / '):t('Chia khi huấn luyện','Split at training')}</span>
          {users.length>0&&<small>{t('Dự án','Projects')} · {users.map(p=>p.project.name).join(', ')}</small>}
        </div>
      })}
    </>:<>
      <h3>{data.name} · {data.hash?.slice(0,12)}</h3>
      {failed?<div role="alert">{t('Không đọc được tệp. Kiểm tra tệp gốc, mã băm hoặc nhập lại.','Cannot read dataset. Check the file and checksum or re-import.')}
        <button className="secondary" disabled={offline} onClick={()=>retry(n=>n+1)}>{t('Thử lại','Retry')}</button></div>:
        !profile?<p role="status">{t('Đang kiểm tra dữ liệu…','Checking data…')}</p>:<>
          <p>{profile.rows} {t('dòng','rows')}</p>
          <div className="table-scroll"><table><thead><tr>{cols.map((c:DatasetColumnStat)=><th key={c.name}>{c.name}</th>)}</tr></thead>
            <tbody>{previewRows.slice(0,5).map((row:DatasetPreviewRow,i:number)=><tr key={i}>{cols.map((c:DatasetColumnStat)=><td key={c.name}>{String(row[c.name]??'—')}</td>)}</tr>)}</tbody></table></div>
          <div className="form-grid">
            <label>{t('Tác vụ','Task')}<select value={task} disabled={!!data.task} onChange={e=>setTask(e.target.value)}>
              <option value="classification">{t('Phân loại','Classification')}</option>
              <option value="regression">{t('Hồi quy','Regression')}</option>
            </select></label>
            <label>{t('Cột đích','Target')}<select value={label} onChange={e=>{setProfile(null);setTarget(e.target.value)}}>
              {cols.map((c:DatasetColumnStat)=><option key={c.name}>{c.name}</option>)}</select></label>
          </div>
          {noFeatures?<p role="alert">{t('Cần ít nhất một cột đặc trưng ngoài cột đích. Thêm cột dữ liệu trước khi tạo dự án.','At least one feature column besides the target is required. Add an input column before creating a project.')}</p>:
            infiniteTarget?<p role="alert">{t('Cột đích chứa giá trị vô hạn. Sửa nhãn hoặc chọn cột đích hữu hạn trước khi tạo dự án.','The target contains infinite values. Fix the targets or select a finite target column before creating a project.')}</p>:
            invalid&&<p role="alert">{t('Chọn cột không thiếu nhãn, có 2–1000 lớp hoặc giá trị số cho hồi quy.','Choose a complete target with 2–1000 classes or numeric values for regression.')}</p>}
          <div className="row spaced">
            <button className="primary" disabled={disabled||offline||invalid} onClick={()=>create(data,profile,label,task)}>{t('Tạo dự án từ dữ liệu','Create project from dataset')}</button>
            <button className="secondary" disabled={disabled||offline} onClick={()=>explore(data.id,label)}>{t('Khám phá dữ liệu','Explore data')}</button>
          </div>
        </>}
      <button className="text-btn" disabled={disabled} onClick={()=>choose(null)}>{t('Hủy','Cancel')}</button>
    </>}
  </details>
}
