import { useEffect, useRef, useState } from 'react';
import type { StudioApi } from './auth/bootstrap/session';
import type { RunDetail, RunSummary, SavedProjectRecord } from './types';
import { getLanguage } from './i18n';
import { terminal } from './jobLabels';
import { Dialog } from './projects/ProjectLibrary';
import { useRunHistory } from './useRunHistory';
import { isAutomlReport, type AutomlTrial as Trial } from './automlReport';
const tr=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
type Candidate={candidate_id:string;family:string;parameters:Record<string,number|string|boolean|null>};
type Plan={schema_version:number;plan_hash:string;source_run:string;revision:number;task:string;target:string;seed:number;metric:string;folds:number;budget_seconds:number;max_fits:number;dataset_hash:string;split_hash:string;candidates:Candidate[]};
type Job=RunSummary&{result?:unknown};
export function AutomlPanel({api,source,created,openProject}:{api:StudioApi;source:RunDetail;created:(project:SavedProjectRecord)=>void;openProject:(id:string)=>void}) {
  const regression=source.spec.project?.task==='regression';
  const families=regression?['Ridge','DecisionTreeRegressor','RandomForestRegressor']:['LogisticRegression','DecisionTree','RandomForest'];
  const [chosen,setChosen]=useState(families.slice(0,2));
  const [metric,setMetric]=useState(regression?'neg_rmse_mean':'macro_f1_mean');
  const [folds,setFolds]=useState(3),[budget,setBudget]=useState(120),[limit,setLimit]=useState(6);
  const [plan,setPlan]=useState<Plan|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const [jobId,setJobId]=useState(''),[job,setJob]=useState<Job|null>(null),[readError,setReadError]=useState(false),[retry,setRetry]=useState(0);
  const [candidate,setCandidate]=useState<Trial|null>(null),[name,setName]=useState(''),[partial,setPartial]=useState(false),[copy,setCopy]=useState<SavedProjectRecord|null>(null);
  const pending=useRef({hash:'',key:''}),copyKey=useRef('');
  const input={source_run:source.id,families:chosen,metric,folds,candidates:limit,budget_seconds:budget};
  const inputKey=JSON.stringify(input);
  const latestInput=useRef(inputKey);latestInput.current=inputKey;
  const requestGeneration=useRef(0);
  const history=useRunHistory({api,kinds:['automl'],projectId:source.project_id,liveJobs:job?[job]:[]});
  useEffect(()=>{setPlan(null);pending.current={hash:'',key:''};},[inputKey]);
  useEffect(()=>()=>{requestGeneration.current++;},[]);
  useEffect(()=>{
    if(!jobId)return;
    let current=true;let timer:number|undefined;
    const controller=new AbortController();
    async function read(){
      try{
        const result=await api<Job>('/runs/'+jobId,undefined,'GET',controller.signal);
        if(!current)return;
        if(result.kind!=='automl'||result.parent_id!==source.id)throw Error('AUTOML_JOB_MISMATCH');
        setJob(result);setReadError(false);
        if(!terminal.includes(result.state))timer=window.setTimeout(read,document.visibilityState==='hidden'?10000:1500);
      }catch{if(current)setReadError(true);}
    }
    void read();
    return()=>{current=false;controller.abort();window.clearTimeout(timer);};
  },[jobId,api,retry,source.id]);
  async function preview(){
    const ticket=++requestGeneration.current;const key=inputKey;
    setBusy(true);setError('');
    try{const value=await api<Plan>('/local/automl/plan',input);if(ticket===requestGeneration.current&&latestInput.current===key){if(value.schema_version!==1)throw Error('AUTOML_SCHEMA');setPlan(value);}}
    catch(e){if(ticket===requestGeneration.current)setError(e instanceof Error?e.message:tr('Không xem trước được.','Preview unavailable.'));}
    finally{if(ticket===requestGeneration.current)setBusy(false);}
  }
  async function submit(){
    if(!plan||busy)return;setBusy(true);setError('');
    const ticket=requestGeneration.current;
    if(pending.current.hash!==plan.plan_hash)pending.current={hash:plan.plan_hash,key:crypto.randomUUID()};
    try{const value=await api<Job>('/local/automl/jobs',{...input,plan_hash:plan.plan_hash,idempotency_key:pending.current.key});if(ticket!==requestGeneration.current)return;pending.current={hash:'',key:''};setPlan(null);setJob(value);setJobId(value.id);void history.refresh();}
    catch(e){setError(e instanceof Error?e.message:tr('Chưa nhận được mã tác vụ. Gửi lại dùng cùng khóa.','No acknowledgement. Retry uses the same key.'));}
    finally{setBusy(false);}
  }
  const report=isAutomlReport(job?.result)?job.result:undefined;
  const invalidReport=job?.result!=null&&!report;
  const isPartial=!!job&&(job.state!=='COMPLETED'||report?.reason!=='COMPLETED');
  async function duplicate(){
    if(!candidate||!job||busy)return;setBusy(true);setError('');
    try{const value=await api<SavedProjectRecord>('/local/automl/jobs/'+job.id+'/copy',{candidate_id:candidate.candidate_id,name,idempotency_key:copyKey.current,allow_partial:partial});created(value);setCopy(value);setCandidate(null);}
    catch(e){setError(e instanceof Error?e.message:tr('Chưa nhận được dự án. Thử lại dùng cùng khóa.','No acknowledgement. Retry uses the same key.'));}
    finally{setBusy(false);}
  }
  function download(){
    if(!report)return;
    const summary={schema_version:1,source_run:report.plan.source_run,plan_hash:report.plan.plan_hash,seed:report.plan.seed,dataset_hash:report.plan.dataset_hash,split_hash:report.plan.split_hash,metric:report.plan.metric,folds:report.plan.folds,budget_seconds:report.plan.budget_seconds,reason:report.reason,job_state:job?.state,versions:Object.fromEntries(['numpy','pandas','scikit-learn'].map(key=>[key,report.versions[key]])),candidates:report.candidates.map(item=>({candidate_id:item.candidate_id,family:item.family,parameters:item.parameters,state:item.state,mean:item.mean,std:item.std,elapsed_seconds:item.elapsed_seconds,folds:item.folds.map(fold=>({fold:fold.fold,score:fold.score,train_count:fold.train_count,validation_count:fold.validation_count,train_hash:fold.train_hash,validation_hash:fold.validation_hash}))}))};
    const url=URL.createObjectURL(new Blob([JSON.stringify(summary,null,2)],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download='LAILA-automl.json';link.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <section className="card automl-panel">
    <h3>AutoML · CPU</h3>
    <p>{tr('Nguồn','Source')} {source.id.slice(0,8)} · v{source.spec.project_revision} · {source.spec.project?.data.target}</p>
    <p>{tr('Chỉ kiểm tra chéo trong tập train đã lưu. Validation và test được giữ riêng. Mỗi cấu hình cần huấn luyện mới để sử dụng.','Cross-validation uses the saved training split only. Validation and test remain separate. Using a configuration requires a new training run.')}</p>
    <fieldset disabled={busy}><legend>{tr('Họ mô hình','Model families')}</legend>{families.map(family=><label className="check" key={family}><input type="checkbox" checked={chosen.includes(family)} onChange={event=>setChosen(event.target.checked?[...chosen,family]:chosen.filter(item=>item!==family))}/>{family}</label>)}</fieldset>
    <div className="form-grid">
      <label>{tr('Chỉ số AutoML','AutoML metric')}<select value={metric} onChange={event=>setMetric(event.target.value)}>{(regression?['neg_rmse_mean','r2_mean']:['macro_f1_mean','accuracy_mean']).map(item=><option key={item}>{item}</option>)}</select></label>
      <label>{tr('Số fold AutoML','AutoML folds')}<input type="number" min={2} max={5} value={folds} onChange={event=>setFolds(Number(event.target.value))}/></label>
      <label>{tr('Ứng viên tối đa','Maximum candidates')}<input type="number" min={chosen.length} max={12} value={limit} onChange={event=>setLimit(Number(event.target.value))}/></label>
      <label>{tr('Ngân sách giây','Time budget in seconds')}<input type="number" min={10} max={600} value={budget} onChange={event=>setBudget(Number(event.target.value))}/></label>
    </div>
    <button className="secondary" disabled={busy||chosen.length<2} onClick={()=>void preview()}>{tr('Xem trước AutoML','Preview AutoML')}</button>
    {plan&&<><p>{plan.candidates.length} {tr('ứng viên','candidates')} × {plan.folds} fold · {tr('Tối đa','At most')} {plan.max_fits} fit · {plan.budget_seconds}s</p><p>{tr('Có thể hết thời gian trước khi thử hết ứng viên. −RMSE gần 0 hơn thì tốt hơn.','The budget may expire before every candidate finishes. A −RMSE closer to zero is better.')}</p><ul>{plan.candidates.map(item=><li key={item.candidate_id}>{item.family} · {JSON.stringify(item.parameters)}</li>)}</ul><button className="primary" disabled={busy} onClick={()=>void submit()}>{tr('Xác nhận chạy AutoML','Confirm AutoML')}</button></>}
    {error&&!candidate&&<p role="alert">{error}</p>}
    <label>{tr('Lịch sử AutoML của lượt nguồn','AutoML history for this source')}<select value={jobId} onChange={event=>{setJob(null);setJobId(event.target.value);}}><option value="">—</option>{history.items.filter(item=>item.parent_id===source.id).map(item=><option key={item.id} value={item.id}>{item.id.slice(0,8)} · {item.state}</option>)}</select></label>
    {history.hasMore&&<button className="text-btn" disabled={history.loadingMore} onClick={()=>void history.loadMore()}>{tr('Tải lịch sử cũ','Load older history')}</button>}
    {job&&<p role="status">{job.id.slice(0,8)} · {job.state} · {report?.completed_folds??0} fold · {report?.elapsed_seconds.toFixed(1)??'—'}s</p>}
    {job&&!terminal.includes(job.state)&&<button className="secondary" onClick={()=>void api('/runs/'+job.id+'/cancel',{}).then(()=>setRetry(value=>value+1)).catch(()=>setReadError(true))}>{tr('Hủy AutoML','Cancel AutoML')}</button>}
    {readError&&<p role="alert">{tr('Chưa đọc được tiến độ. Tác vụ vẫn có thể đang chạy.','Progress unavailable. The job may still be running.')} <button onClick={()=>setRetry(value=>value+1)}>{tr('Thử đọc lại','Retry reading')}</button></p>}
    {invalidReport&&<p role="alert">{tr('Không đọc được báo cáo AutoML: phiên bản hoặc nội dung không hợp lệ.','Cannot read this AutoML report: its version or contents are unsupported.')} <button onClick={()=>setRetry(value=>value+1)}>{tr('Thử đọc lại','Retry reading')}</button></p>}
    {report&&<>
      <p>{tr('Chỉ ứng viên đủ mọi fold mới được xếp hạng. Hòa điểm giữ thứ tự kế hoạch.','Only candidates with all folds are ranked. Ties keep plan order.')}</p>
      {report.best&&<p>{tr('Điểm cao nhất trong các ứng viên đã hoàn tất','Highest score among completed candidates')} · {report.best.family} · {report.best.mean}</p>}
      {isPartial&&<p role="status">{tr('Báo cáo chưa đầy đủ','Partial report')} · {report.reason}</p>}
      <div className="table-scroll"><table><thead><tr><th>{tr('Mô hình','Model')}</th><th>{tr('Trạng thái','State')}</th><th>{tr('Trung bình ± độ lệch','Mean ± standard deviation')}</th><th>Fold</th><th>s</th><th>{tr('Cấu hình','Configuration')}</th></tr></thead><tbody>{report.candidates.map(item=><tr key={item.candidate_id}><td>{item.family}</td><td>{item.state}</td><td>{item.mean??'—'} ± {item.std??'—'}</td><td><details><summary>{item.folds.length}/{report.plan.folds}</summary>{item.folds.map(fold=><p key={fold.fold}>Fold {fold.fold} · {fold.score} · {fold.train_count}/{fold.validation_count}</p>)}</details></td><td>{item.elapsed_seconds.toFixed(2)}</td><td><code>{JSON.stringify(item.parameters)}</code>{item.state==='COMPLETED'&&job&&terminal.includes(job.state)&&<button className="text-btn" onClick={()=>{setError('');setCandidate(item);setName('AutoML '+item.family);copyKey.current=crypto.randomUUID();setPartial(false);}}>{tr('Thử trong dự án mới','Try in a new project')}</button>}</td></tr>)}</tbody></table></div>
      <button className="secondary" onClick={download}>{tr('Tải tóm tắt AutoML','Download AutoML summary')}</button>
    </>}
    {copy&&<p>{tr('Đã tạo dự án, chưa huấn luyện.','Project created. Training has not started.')} <button className="secondary" onClick={()=>openProject(copy.id)}>{tr('Mở dự án mới','Open new project')}</button></p>}
    {candidate&&<Dialog title={tr('Thử cấu hình trong bản sao','Try configuration in a copy')} close={()=>setCandidate(null)} locked={busy}><p>{candidate.family} · {JSON.stringify(candidate.parameters)}</p>{error&&<p role="alert">{error}</p>}<p>{tr('Bản sao lấy từ revision gốc. Dự án hiện tại giữ nguyên, không sao chép mô hình đã fit.','The copy uses the source revision. Your current project is preserved. Fitted models are not copied.')}</p><label>{tr('Tên dự án mới','New project name')}<input maxLength={120} value={name} onChange={event=>setName(event.target.value)}/></label>{isPartial&&<label><input type="checkbox" checked={partial} onChange={event=>setPartial(event.target.checked)}/>{tr('Tôi hiểu báo cáo chưa đầy đủ.','I understand this report is partial.')}</label>}<button className="primary" disabled={busy||!name.trim()||(isPartial&&!partial)} onClick={()=>void duplicate()}>{tr('Tạo bản sao cấu hình','Create configuration copy')}</button></Dialog>}
  </section>;
}
