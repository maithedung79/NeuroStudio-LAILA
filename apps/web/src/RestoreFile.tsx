import {useEffect,useRef,useState} from 'react';
import type {StudioApi} from './auth/bootstrap/session';
import {getLanguage} from './i18n';
import {terminal,statusNames} from './jobLabels';

const path='/system/restore-file';
const tr=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
const errText=(e:unknown)=>e instanceof Error?e.message:String(e);
interface RestoreTicket{token:string;chunk:number}
interface RestoreChunkResponse{received:number;destination?:string;expanded?:number}
interface RestoreJobResponse{id:string;state:string;error?:string|null;result?:{directory?:string}}
function explain(message:string){
  if(message.includes('CHECKSUM'))return tr('Mã SHA-256 không khớp. Kiểm tra tệp và mã đã lưu riêng.','Checksum mismatch. Check the file and separately stored SHA-256.');
  if(message.includes('EXISTS')||message.includes('FOLDER'))return tr('Chọn tên thư mục mới, không dùng đường dẫn hoặc thư mục đã có.','Choose a new folder name, not a path or existing directory.');
  if(message.includes('SPACE'))return tr('Kiểm tra quyền ghi và giải phóng dung lượng rồi thử lại.','Check write access and free disk space before retrying.');
  if(message.includes('FORMAT')||message.includes('MANIFEST'))return tr('Tệp không phải ZIP sao lưu kho hợp lệ. Chọn lại bản sao lưu cá nhân.','Invalid workspace ZIP. Choose a personal backup.');
  return message+' · '+tr('Kiểm tra Quản lý tác vụ và tệp sao lưu trước khi thử lại.','Check Task manager and the backup before retrying.');
}

export function RestoreFile({api,current}:{api:StudioApi;current:string}){
  const [file,setFile]=useState<File>();
  const [hash,setHash]=useState('');
  const [folder,setFolder]=useState(()=> 'LAILA-'+crypto.randomUUID().slice(0,8));
  const [progress,update]=useState(0);
  const [preview,review]=useState<{destination:string;expanded:number}|null>(null);
  const [stage,move]=useState<'idle'|'upload'|'confirm'|'submitting'|'restore'|'complete'>('idle');
  const [error,fail]=useState('');
  const [status,setStatus]=useState('');
  const token=useRef('');
  const job=useRef('');
  const version=useRef(0);
  const discard=()=>{
    version.current++;
    const pending=token.current;
    token.current='';
    if(pending)void api(path+'/'+pending,undefined,'DELETE').catch(()=>{});
  };
  useEffect(()=>()=>discard(),[]);
  async function inspect(){
    if(!file)return;
    const id=++version.current;
    move('upload');update(0);fail('');review(null);
    try{
      const ticket=await api<RestoreTicket>(path,{folder,size:file.size,sha256:hash.trim()});
      if(id!==version.current){await api(path+'/'+ticket.token,undefined,'DELETE');return}
      token.current=ticket.token;
      let offset=0;
      while(offset<file.size){
        const body=new FormData();
        body.append('file',file.slice(offset,offset+ticket.chunk),'part.zip');
        const result=await api<RestoreChunkResponse>(path+'/'+ticket.token+'/chunk?offset='+offset,body);
        if(id!==version.current)return;
        offset=result.received;update(offset);
        if(result.destination){review({destination:result.destination,expanded:result.expanded??0});move('confirm');return}
      }
    }catch(e:unknown){
      if(id===version.current){discard();fail(explain(errText(e)));move('idle')}
    }
  }
  async function restore(){
    const id=version.current;
    move('submitting');fail('');
    try{
      const submitted=await api<RestoreJobResponse>(path+'/'+token.current+'/confirm',{});
      if(id!==version.current)return;
      token.current='';job.current=submitted.id;
      move('restore');
      let result=submitted;
      while(!terminal.includes(result.state)){
        setStatus(getLanguage()==='en'?result.state:statusNames[result.state]);
        await new Promise(resolve=>setTimeout(resolve,750));
        if(id!==version.current)return;
        result=await api<RestoreJobResponse>('/runs/'+submitted.id);
        if(id!==version.current)return;
      }
      job.current='';
      if(result.state==='CANCELLED'){move('idle');fail(tr('Đã hủy. Có thể kiểm tra lại ZIP.','Cancelled. You can check the ZIP again.'));return}
      if(result.state!=='COMPLETED'||result.result?.directory!==preview?.destination)throw Error(result.error||result.state);
      move('complete');
    }catch(e:unknown){
      if(id===version.current){discard();move('idle');fail(explain(errText(e)))}
    }
  }
  const locked=stage!=='idle';
  return <section className="card restore-file">
    <h3>{tr('Khôi phục từ tệp','Restore from file')}</h3>
    <p>{tr('Chỉ mở ZIP sao lưu toàn kho do bạn tạo. ZIP cài offline, ZIP mô hình và JSON dự án không dùng được. Kho lạ có thể chứa mã hoặc mô hình không an toàn. Mã băm chỉ xác minh tệp khớp với bản đã lưu.','Use only your own workspace backup ZIP. Installer ZIPs, model ZIPs and project JSON are different. Untrusted backups may contain unsafe code or models. A checksum only verifies a file match.')}</p>
    <label>{tr('ZIP sao lưu cá nhân','Personal backup ZIP')}<input type="file" accept=".zip" disabled={locked} onChange={e=>setFile(e.target.files?.[0])}/></label>
    <label>SHA-256<input value={hash} disabled={locked} autoComplete="off" spellCheck={false} onChange={e=>setHash(e.target.value)}/></label>
    <label>{tr('Tên thư mục mới cạnh kho hiện tại','New folder next to current workspace')}<input value={folder} maxLength={100} disabled={locked} onChange={e=>setFolder(e.target.value)}/></label>
    {error&&<p role="alert">{error}</p>}
    {stage==='idle'&&<>
      {hash&&!/^[a-f0-9]{64}$/i.test(hash.trim())&&<p role="alert">{tr('Nhập đủ 64 ký tự hex.','Enter 64 hex characters.')}</p>}
      <button className="secondary" disabled={!file?.size||!/^[a-f0-9]{64}$/i.test(hash.trim())||!folder.trim()} onClick={inspect}>{tr('Kiểm tra ZIP','Check ZIP')}</button>
    </>}
    {stage==='upload'&&<p role="status">{tr('Đang kiểm tra','Checking')} <progress max={file?.size} value={progress}/></p>}
    {preview&&locked&&<p>{tr('Kho mới','New workspace')} · <code>{preview.destination}</code> · {Math.ceil(preview.expanded/1048576)} MiB</p>}
    {stage==='confirm'&&<button className="primary" onClick={restore}>{tr('Xác nhận khôi phục','Confirm restore')}</button>}
    {['upload','confirm'].includes(stage)&&<button className="secondary" onClick={()=>{discard();move('idle');review(null)}}>{tr('Hủy','Cancel')}</button>}
    {stage==='submitting'&&<p role="status">{tr('Đang tạo tác vụ…','Submitting…')}</p>}
    {stage==='restore'&&<div role="status">{status} · {job.current.slice(0,8)}
      <button className="secondary" onClick={()=>api('/runs/'+job.current+'/cancel',{}).catch((e:unknown)=>fail(explain(errText(e))))}>{tr('Hủy khôi phục','Cancel restore')}</button>
    </div>}
    {stage==='complete'&&<div role="status">
      <strong>{tr('Đã khôi phục vào kho mới.','Restored to a new workspace.')}</strong>
      <p>{tr('Dừng ứng dụng, chạy lại launcher cá nhân với tham số bên dưới. Kho đang mở không tự đổi.','Stop the app and restart the personal launcher with this argument. The current workspace is unchanged.')}</p>
      <code>--data-dir "{preview?.destination}"</code>
      <p>{tr('Quay lại kho cũ','Return to the original workspace')} · <code>--data-dir "{current}"</code></p>
      <button className="text-btn" onClick={()=>{move('idle');review(null)}}>{tr('Xong','Done')}</button>
    </div>}
  </section>
}
