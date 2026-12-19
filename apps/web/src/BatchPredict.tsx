import {useContext,useEffect,useRef,useState} from 'react';
import {AccountMode} from './auth/AccountMode';
import {MAX_BATCH_ROWS, MAX_BATCH_UTF8_BYTES, sendAdaptiveBatches} from './batchChunks';
import {computeQuotaMessage} from './computeFormat';
import {getLanguage} from './i18n';
import {csvCell,maxBytes,predictionHeaders,readCsv} from './csv';
import {WorkspaceError,type StudioApi} from './auth/bootstrap/session';
import {terminal} from './jobLabels';
import {booleanFeature} from './predictionValues';
import type {RunDetail,TabularInferenceItem} from './types';

type Table=ReturnType<typeof readCsv>;
type Prediction=TabularInferenceItem&{scores?:number[]};
const tr=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
const pause=()=>new Promise(resolve=>setTimeout(resolve,450));

export function BatchPredict({api,run,offline}:{api:StudioApi;run:RunDetail;offline:boolean}){
  const accountMode=useContext(AccountMode);
  const manifest=run.manifest;
  const features=manifest?.features??[];
  const types=manifest?.feature_dtypes??{};
  const labels=manifest?.labels??[];
  const target=run.spec.project?.data.target??'target';
  const regression=run.spec.project?.task==='regression';
  const [table,setTable]=useState<Table|null>(null);
  const [mapping,map]=useState<number[]>([]);
  const [results,show]=useState<Prediction[]>([]);
  const [include,includeSource]=useState(false);
  const [state,setState]=useState<'ready'|'running'|'cancelled'|'failed'|'done'>('ready');
  const [error,fail]=useState('');
  const work=useRef(0);
  const active=useRef<string|null>(null);
  const busy=state==='running';
  const missing=features.filter((_,i)=>mapping[i]<0);
  const duplicate=new Set(mapping).size!==mapping.length;
  const cancel=()=>{
    work.current++;
    if(active.current)void api('/runs/'+active.current+'/cancel',{}).catch(()=>{});
    active.current=null;
  };
  useEffect(()=>()=>{cancel()},[]);
  async function load(file?:File){
    const token=++work.current;
    show([]);fail('');setTable(null);includeSource(false);setState('ready');
    if(!file)return;
    if(file.size>maxBytes){fail(tr('Tệp vượt 2 MiB.','File exceeds 2 MiB.'));return}
    try{
      const parsed=readCsv(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()));
      if(token!==work.current)return;
      setTable(parsed);map(features.map(f=>parsed.headers.indexOf(f)));
    }catch(e:unknown){
      if(token!==work.current)return;
      const msg=e instanceof Error?e.message:String(e);
      const errors:Record<string,string>={
        ROWS:tr('Quá 2.000 dòng dữ liệu.','Over 2,000 data rows.'),
        COLUMNS:tr('Quá 500 cột.','Over 500 columns.'),
        EMPTY:tr('Cần tiêu đề và ít nhất một mẫu.','Include headers and at least one sample.'),
        HEADER:tr('Tên cột trống hoặc trùng.','Empty or duplicate column names.'),
      };
      fail(errors[msg]??(msg.startsWith('QUOTE')?tr('Sai dấu nháy ở dòng ','Malformed quote on line ')+msg.split(' ')[1]:tr('Hãy chọn CSV mã hóa UTF-8.','Choose a UTF-8 CSV.')));
    }
  }
  async function predict(){
    if(!table||busy||missing.length||duplicate||offline)return;
    const token=++work.current;
    const done:Prediction[]=[];
    fail('');show([]);setState('running');
    try{
      for(let start=0;start<table.rows.length;start+=128){
        if(work.current!==token)return;
        const batch=table.rows.slice(start,start+128);
        const valid:Record<string,unknown>[]=[];
        const chunk:Prediction[]=batch.map(({cells})=>{
          if(cells.length!==table.headers.length)return {error:tr('Sai số cột','Wrong column count')};
          const row:Record<string,unknown>=Object.create(null);
          for(const [i,f] of features.entries()){
            const value=cells[mapping[i]];
            if(!value.trim())return {error:tr('Thiếu giá trị','Missing value')+' · '+f};
            if(types[f]==='boolean'){
              const parsed=booleanFeature(value);
              if(parsed===undefined)return {error:tr('Cần true hoặc false','Expected true or false')+' · '+f};
              row[f]=parsed;
            }else if(types[f]==='numeric'){
              if(!Number.isFinite(Number(value))||!/^[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?$/i.test(value.trim()))
                return {error:tr('Cần số hữu hạn','Expected a finite number')+' · '+f};
              row[f]=Number(value);
            }else row[f]=value;
          }
          valid.push(row);
          return {};
        });
        if(valid.length){
          const batchResults=await sendAdaptiveBatches<Record<string,unknown>,Prediction>(
            valid,
            async(subBatch)=>{
              if(work.current!==token)return [];
              const job=await api<RunDetail>('/runs/'+run.id+'/inference',{sample:subBatch,row_errors:true});
              if(work.current!==token){void api('/runs/'+job.id+'/cancel',{}).catch(()=>{});return []}
              active.current=job.id;
              let status=job;
              while(!terminal.includes(status.state)){
                await pause();
                if(work.current!==token)return [];
                status=await api<RunDetail>('/runs/'+job.id);
                if(work.current!==token)return [];
              }
              active.current=null;
              if(status.state!=='COMPLETED'||status.id!==job.id||status.parent_id!==run.id||!Array.isArray(status.result)||status.result.length!==subBatch.length)
                throw Error(status.error||tr('Kết quả lô không khớp.','Batch result mismatch.'));
              return status.result as Prediction[];
            },
            {maxRows:MAX_BATCH_ROWS,maxBytes:MAX_BATCH_UTF8_BYTES},
          );
          if(work.current!==token)return;
          let index=0;
          for(const item of chunk){
            if(item.error)continue;
            const prediction=batchResults[index++];
            if(prediction.error==='INFERENCE_UNKNOWN_CATEGORY'){
              item.error=tr('Giá trị chưa có trong dữ liệu huấn luyện','Unknown category')+' · '+prediction.column;
            }else if(prediction.error==='INFERENCE_NUMERIC_RANGE'){
              item.error=tr('Giá trị vượt giới hạn số của mô hình','Value outside the model’s numeric range');
            }else Object.assign(item,prediction);
          }
        }
        done.push(...chunk);show([...done]);
      }
      setState('done');
    }catch(e:unknown){
      if(work.current===token){
        active.current=null;
        const code=e instanceof WorkspaceError?e.code:undefined;
        const resetAt=e instanceof WorkspaceError&&typeof e.payload?.reset_at==='number'?e.payload.reset_at:undefined;
        const errMessage=e instanceof Error?e.message:String(e);
        const msg=code==='JOB_LIMIT_REACHED'
          ?tr('Hàng đợi tài khoản đã đầy (tối đa 3 tác vụ). Bạn vẫn có thể tải phần kết quả đã xử lý hoặc thử lại sau khi tác vụ kết thúc.','Your account queue is full (up to 3 active jobs). You can download partial results or retry once a job finishes.')
          :code==='CPU_QUOTA_EXCEEDED'||code==='GPU_QUOTA_EXCEEDED'
          ?computeQuotaMessage(getLanguage()==='en',resetAt,code.startsWith('GPU')?'GPU':'CPU')
          :code==='WORKER_UNAVAILABLE'
          ?tr('Dịch vụ CPU đang tạm dừng. Bạn vẫn có thể tải phần kết quả đã xử lý hoặc thử lại sau.','CPU service is offline. You can download partial results or retry later.')
          :code==='STORAGE_LIMIT'
          ?tr('Đã hết dung lượng hoặc số tệp cho phép. Mở Tài khoản để dọn dữ liệu rồi thử lại.','Storage limit reached. Open My account to free space, then retry.')
          :errMessage;
        fail(msg);setState('failed');
      }
    }
  }
  function download(){
    if(!table||busy)return;
    const fields=['line','run_id','status','error',...(regression?['value']:['label',...labels.map(l=>'probability_'+l)])];
    const header=predictionHeaders(fields,include?table.headers:[]);
    const output=results.map((r,i)=>[
      table.rows[i].line,run.id,r.error?'error':'ok',r.error??'',
      ...(regression?[r.value]:[r.label,...labels.map((_,k)=>r.scores?.[k])]),
      ...(include?table.headers.map((_,k)=>table.rows[i].cells[k]):[]),
    ]);
    const csv=[header,...output].map(row=>row.map(csvCell).join(',')).join('\r\n');
    const url=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;
    link.download='LAILA-'+run.id+(state==='done'?'':'-partial')+'.csv';link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <details className="card batch-predict">
    <summary><strong>{tr('Dự đoán từ CSV','Predict from CSV')}</strong></summary>
    <p>{run.spec.project?.name} · v{run.spec.project_revision} · <code>{run.id}</code></p>
    <p className="fine">{accountMode
      ?tr('CSV UTF-8, dấu phẩy, tối đa 2 MiB, 2.000 dòng và 500 cột. Chỉ cột đã ghép được gửi theo từng lô (tối đa 128 dòng và trong giới hạn dung lượng JSON) vào hàng đợi tài khoản (tối đa 3 tác vụ đồng thời), không nhập vào thư viện dữ liệu.','UTF-8 comma-separated CSV, up to 2 MiB, 2,000 rows and 500 columns. Only mapped fields are sent in batches (up to 128 rows within the JSON payload limit) to your account queue (up to 3 active jobs), outside the dataset library.')
      :tr('CSV UTF-8, dấu phẩy, tối đa 2 MiB, 2.000 dòng và 500 cột. Chỉ cột đã ghép được gửi theo từng lô (tối đa 128 dòng và trong giới hạn dung lượng JSON) tới tác vụ cục bộ và lưu trong lịch sử, không nhập vào thư viện.','UTF-8 comma-separated CSV, up to 2 MiB, 2,000 rows and 500 columns. Only mapped fields go in batches (up to 128 rows within the JSON payload limit) to local jobs and remain in job history, outside the dataset library.')}</p>
    <input type="file" aria-label={tr('Tệp dự đoán','Prediction file')} accept=".csv" disabled={busy} onChange={e=>load(e.target.files?.[0])}/>
    {error&&<p role="alert">{error}</p>}
    {table&&<>
      {table.headers.includes(target)&&<p role="status">{tr('Không cần cột đích','Target column not needed')} · {target}</p>}
      <div className="form-grid">{features.map((f,i)=><label key={f}>{f}
        <select value={mapping[i]} disabled={busy} onChange={e=>{
          map(mapping.map((v,k)=>k===i?Number(e.target.value):v));show([]);setState('ready');fail('');
        }}><option value={-1}>—</option>{table.headers.map((h,k)=><option key={k} value={k}>{h}</option>)}</select>
      </label>)}</div>
      {missing.length>0?<p role="alert">{tr('Thiếu cột','Missing columns')} · {missing.join(', ')}</p>:duplicate&&<p role="alert">{tr('Cột ghép bị trùng.','Duplicate mapping.')}</p>}
      <div className="table-scroll"><table><thead><tr>{table.headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>
        {table.rows.slice(0,5).map(row=><tr key={row.line}>{row.cells.map((value,k)=><td key={k}>{value}</td>)}</tr>)}
      </tbody></table></div>
      <div className="row spaced">
        {busy?<button className="secondary" onClick={()=>{cancel();setState('cancelled')}}>{tr('Hủy dự đoán','Cancel predictions')}</button>:
          <button className="primary" disabled={offline||!!missing.length||duplicate} onClick={predict}>{tr('Dự đoán theo lô','Predict batch')}</button>}
        <p role="status">{state==='done'?tr('Hoàn tất','Complete'):busy?tr('Đang xử lý','Processing'):state==='ready'?tr('Xem trước','Preview'):tr('Chưa hoàn tất','Incomplete')} · {results.length}/{table.rows.length}</p>
      </div>
      {results.length>0&&<>
        <label><input type="checkbox" checked={include} onChange={e=>includeSource(e.target.checked)}/>{tr('Kèm cột gốc','Include original fields')}</label>
        {include&&<p className="fine">{tr('Cột gốc trùng tên sẽ được thêm tiền tố source_ và số thứ tự nếu cần.','Original fields with duplicate names get a source_ prefix and a number if needed.')}</p>}
        <button className="secondary" disabled={busy} onClick={download}>{state==='done'?tr('Tải kết quả CSV','Download results CSV'):tr('Tải phần đã xử lý','Download partial results')}</button>
        <div className="table-scroll" style={{maxHeight:300}}><table><thead><tr><th>{tr('Dòng','Line')}</th><th>{tr('Kết quả','Result')}</th></tr></thead><tbody>
          {results.map((r,i)=><tr key={i}><td>{table.rows[i].line}</td><td>{r.error??r.value??r.label}</td></tr>)}
        </tbody></table></div>
      </>}
    </>}
  </details>
}
