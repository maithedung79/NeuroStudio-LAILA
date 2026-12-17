import {useEffect,useRef,useState} from 'react';
import {getLanguage} from './i18n';
import type {StudioApi} from './auth/bootstrap/session';

type Check={name:string;status:'ready'|'missing'|'unknown';reasons:string[];size?:number};
export function OfflineReadiness({api,lesson,home}:{api:StudioApi;lesson:string;home:()=>void}){
  const t=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
  const [rows,setRows]=useState<Check[]>([]);
  const [busy,setBusy]=useState(false);
  const [failed,setFailed]=useState(false);
  const section=useRef<HTMLElement>(null);
  const status={ready:t('Sẵn sàng','Ready'),missing:t('Thiếu thành phần','Missing components'),unknown:t('Chưa kiểm tra được','Unverified')};
  const names:Record<string,string>={
    iris:'Iris',diabetes:'Diabetes',image_classification:t('Phân loại ảnh','Image classification'),
    image_reconstruction:t('Tái tạo ảnh','Image reconstruction'),segmentation:t('Phân đoạn','Segmentation'),
    detection:t('Phát hiện vật thể','Object detection'),audio_classification:t('Phân loại âm thanh','Audio classification'),
    time_series:t('Chuỗi thời gian','Time series'),text_generation:t('Sinh văn bản','Text generation'),
    text_classification:t('Phân loại văn bản','Text classification'),
  };
  async function check(){
    setRows([]);setBusy(true);setFailed(false);
    try{setRows(await api<Check[]>('/system/offline-readiness'))}
    catch{setFailed(true)}finally{setBusy(false)}
  }
  useEffect(()=>{if(lesson){section.current?.focus();void check()}},[lesson]);
  const key=lesson==='regression'?'diabetes':lesson==='exploration'?'KMeans / PCA':lesson==='cifar10'?'CIFAR-10':
    lesson==='workflow:autoencoder'?'image_reconstruction':lesson==='workflow:causal_lm'?'text_generation':
    lesson.startsWith('task:')?lesson.slice(5):'iris';
  return <section className="card offline-readiness" tabIndex={-1} ref={section}>
    <h3>{t('Dùng khi ngắt mạng','Offline readiness')}</h3>
    <p>{t('Kiểm tra môi trường đang chọn, tệp trong kho và bộ nhớ đệm trọng số. Không tải hoặc cài đặt.','Check the active engine, workspace data and cached weights. No downloads or installation.')}</p>
    <div className="row">
      <button className="secondary" onClick={check} disabled={busy}>{busy?t('Đang kiểm tra…','Checking…'):t('Kiểm tra ngoại tuyến','Check offline readiness')}</button>
      <button className="text-btn" onClick={home}>{t('Về dự án để chọn Iris hoặc nhập CSV','Go to projects for Iris or CSV import')}</button>
    </div>
    {failed&&<p role="alert">{status.unknown} · {t('Thử lại sau khi kiểm tra môi trường.','Check the environment and retry.')}</p>}
    {rows.length>0&&<>
      <p className="fine">{t('Nếu thiếu thư viện, chọn môi trường bên dưới. Nhập dữ liệu ở Dự án hoặc Task Studio. Các dòng mô hình chỉ kiểm tra trọng số mặc định torchvision. Với Hugging Face, kiểm tra riêng mô hình và tokenizer.','For missing packages use the environment controls below. Import files in Projects or Task Studio. Model rows check default torchvision weights only. Check Hugging Face model and tokenizer separately.')}</p>
      <div className="table-scroll"><table><thead><tr><th>{t('Bài thực hành','Exercise')}</th><th>{t('Trạng thái','Status')}</th><th>{t('Cần kiểm tra','Check')}</th></tr></thead>
        <tbody>{[...rows].sort((a,b)=>Number(b.name===key)-Number(a.name===key)).map((r,i)=><tr key={i}>
          <td>{names[r.name]??r.name}</td><td>{status[r.status]}</td>
          <td>{r.reasons.map(reason=>reason==='dataset'?t('Bộ dữ liệu phù hợp','Compatible dataset'):reason).join(', ')||'—'} {r.size?('≈ '+Math.ceil(r.size)+' MB'):''}</td>
        </tr>)}</tbody></table></div>
    </>}
  </section>
}
