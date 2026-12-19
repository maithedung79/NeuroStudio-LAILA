import {useEffect,useRef,useState} from 'react';
import type {StudioApi} from './auth/bootstrap/session';
import {getLanguage} from './i18n';
import {terminal,statusNames} from './jobLabels';
import {restoreArgument} from './restoreArgument';

const path='/system/restore-file';
const tr=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
const errText=(e:unknown)=>e instanceof Error?e.message:String(e);
interface RestoreTicket{token:string;chunk:number;operation_id:string}
interface RestoreOperation {id:string;state:string;folder:string;restored:boolean}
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
  const [stage,move]=useState<'idle'|'upload'|'confirm'|'submitting'|'restore'|'complete'|'unknown'>('idle');
  const [error,fail]=useState('');
  const [status,setStatus]=useState('');
  const [readVersion,setReadVersion]=useState(0);
  const markerKey = 'neurostudio-restore-' + Array.from(current).reduce((hash, char) => Math.imul(hash ^ char.charCodeAt(0), 16777619) >>> 0, 2166136261).toString(16);
  const operation=useRef('');
  const token=useRef('');
  const job=useRef('');
  const version=useRef(0);
  const discard=()=>{
    version.current++;
    const pending=token.current;
    token.current='';
    if(pending)void api(path+'/'+pending,undefined,'DELETE').catch(()=>{});
  };
  const saveMarker = () => {
    try { localStorage.setItem(markerKey, JSON.stringify({id:operation.current, expires:Date.now()+7*86400000})); } catch { /* Lookup remains available through task history. */ }
  };
  const clearMarker = () => { try { localStorage.removeItem(markerKey); } catch { /* Storage may be unavailable. */ } };
  useEffect(()=>{
    try {
      const marker = JSON.parse(localStorage.getItem(markerKey) || 'null');
      if (marker && /^[a-f0-9]{32}$/.test(marker.id) && marker.expires > Date.now()) {
        operation.current=marker.id;move('unknown');
        void lookup();
      } else clearMarker();
    } catch { clearMarker(); }
    return () => discard();
  },[markerKey]);
  async function inspect(){
    if(!file)return;
    const id=++version.current;
    move('upload');update(0);fail('');review(null);
    try{
      const ticket=await api<RestoreTicket>(path,{folder,size:file.size,sha256:hash.trim()});
      if(id!==version.current){await api(path+'/'+ticket.token,undefined,'DELETE');return}
      token.current=ticket.token;operation.current=ticket.operation_id;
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
  async function lookup(){
    const id=++version.current;
    fail('');
    try {
      const result=await api<RestoreOperation>(path+'/operations/'+operation.current);
      if(id!==version.current)return;
      job.current=result.id;
      setFolder(result.folder);
      setStatus(getLanguage()==='en'?result.state:statusNames[result.state]);
      if(result.state==='COMPLETED'){
        if(!result.restored)throw Error('RESTORE_VERIFICATION');
        move('complete');clearMarker();
      }else if(terminal.includes(result.state)){
        move('idle');clearMarker();job.current='';
        fail(tr('Tác vụ đã dừng. Kiểm tra Quản lý tác vụ trước khi chọn ZIP lại.','The job has stopped. Check Task manager before selecting the ZIP again.'));
      }else {move('restore');setReadVersion(value=>value+1);}
    }catch(e:unknown){
      if(id===version.current){move('unknown');fail(tr('Chưa xác định được kết quả. Thử tra cứu lại hoặc mở Quản lý tác vụ. Không cần tải lại ZIP.','Result unknown. Look up again or open Task manager. No ZIP re-upload is needed.'));}
    }
  }
  async function restore(){
    if(stage!=='confirm'||!token.current)return;
    const id=version.current;
    const upload=token.current;
    // Once confirm may have reached the server, only the worker owns the upload.
    token.current='';saveMarker();move('submitting');fail('');
    try{
      const submitted=await api<RestoreJobResponse>(path+'/'+upload+'/confirm?operation_id='+operation.current,{});
      if(id!==version.current)return;
      job.current=submitted.id;move('restore');
    }catch{
      if(id===version.current){move('unknown');void lookup();}
    }
  }
  useEffect(()=>{
    if(stage!=='restore')return;
    let live=true;
    const timer=window.setTimeout(()=>{if(live)void lookup();},1000);
    return ()=>{live=false;window.clearTimeout(timer);};
  },[stage,readVersion]);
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
    {stage==='unknown'&&<div role="status"><p>{tr('Đang giữ mã tra cứu cho lần khôi phục trước.','A lookup code is saved for the previous restore.')}</p><button className="secondary" onClick={()=>void lookup()}>{tr('Tra cứu kết quả','Look up result')}</button><p>{tr('Có thể tìm tác vụ trong Quản lý tác vụ. Không gửi xác nhận lần nữa.','You can also find the job in Task manager. Do not confirm it again.')}</p><button className="text-btn" onClick={()=>{discard();clearMarker();job.current='';review(null);fail('');move('idle');}}>{tr('Bỏ theo dõi trên trình duyệt','Stop tracking in this browser')}</button></div>}
    {stage==='submitting'&&<p role="status">{tr('Đang tạo tác vụ…','Submitting…')}</p>}
    {stage==='restore'&&<div role="status">{status} · {job.current.slice(0,8)}
      <button className="secondary" onClick={()=>api('/runs/'+job.current+'/cancel',{}).catch((e:unknown)=>fail(explain(errText(e))))}>{tr('Hủy khôi phục','Cancel restore')}</button>
    </div>}
    {stage==='complete'&&<div role="status">
      <strong>{tr('Đã khôi phục vào kho mới.','Restored to a new workspace.')}</strong>
      <p>{tr('Dừng ứng dụng rồi chạy lại launcher cá nhân. Chọn tham số đúng với Bash hoặc PowerShell bên dưới. Kho đang mở không tự đổi.','Stop the app and restart the personal launcher. Choose the argument for Bash or PowerShell below. The current workspace is unchanged.')}</p>
      {([
        ['new',tr('Kho đã khôi phục','Restored workspace'),preview?.destination || current.replace(/[^/\\]+$/, () => folder)],
        ['original',tr('Quay lại kho cũ','Return to the original workspace'),current],
      ] as const).map(([key,label,directory])=><div key={key} data-restore-workspace={key}>
        <p>{label} · <code data-restore-path>{directory}</code></p>
        <p>Bash (Linux) · <code data-restore-shell="bash">{restoreArgument(directory,'bash')}</code></p>
        <p>PowerShell (Windows) · <code data-restore-shell="powershell">{restoreArgument(directory,'powershell')}</code></p>
      </div>)}
      <button className="text-btn" onClick={()=>{move('idle');review(null)}}>{tr('Xong','Done')}</button>
    </div>}
  </section>
}
