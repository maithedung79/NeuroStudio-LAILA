import packageInfo from '../package.json';
import {AccountMode} from './auth/AccountMode';
import {accountGuide} from './auth/accountGuide';
import type {StudioApi} from './auth/bootstrap/session';
import type {BuildInfo} from './types';
import React,{useContext,useState} from 'react';
import {Check,Copy,ExternalLink,BookOpen,Download,Info,ShieldCheck} from 'lucide-react';
import {PrivacyPolicy, downloadAccountDiagnostics} from './PrivacyPolicy';
import {getLanguage,t} from './i18n';
const website='http://laila.thvphuong.id.vn/';
export function AboutUs({build}:{build?:BuildInfo}){
 const en=getLanguage()==='en';
 const [copied,setCopied]=useState(false);
 const [copyFailed,setCopyFailed]=useState(false);
 const buildId=build?.build_id||packageInfo.version;
 async function copyBuildId(){
  try{
   if (!navigator.clipboard?.writeText) {
    setCopied(false);
    setCopyFailed(true);
    return;
   }
   await navigator.clipboard.writeText(buildId);
   setCopyFailed(false);
   setCopied(true);
   window.setTimeout(()=>setCopied(false),2500);
  }catch{
   setCopyFailed(true);
   setCopied(false);
  }
 }
 return <div className="content"><div className="page-heading"><div><div className="eyebrow">NEURO STUDIO</div><h1>{en?'About LAILA':'Về LAILA'}</h1><p className="release-version">Neuro Studio {build?.version||packageInfo.version}</p><div className="row" style={{marginTop:4,marginBottom:8,gap:8,alignItems:'center'}}><span className="fine">Build ID: <code data-testid="build-id">{buildId}</code></span><button type="button" className="secondary" onClick={()=>void copyBuildId()}>{copied?<><Check size={14}/>{en?'Copied':'Đã sao chép'}</>:<><Copy size={14}/>{en?'Copy Build ID':'Sao chép Build ID'}</>}</button>{copyFailed&&<span role="status">{en?'Select and copy the Build ID manually.':'Hãy chọn và sao chép mã bản dựng thủ công.'}</span>}{build?.git_sha&&<span className="fine">commit <code>{build.git_sha}</code></span>}</div><p className="subtitle">{en?'A visual workspace for learning and applying machine learning.':t('Không gian trực quan để học và ứng dụng machine learning.')}</p></div><Info size={30}/></div><div className="grid-two"><section className="card"><img className="laila-logo" src="/laila-logo.webp" alt="LAILA logo"/><h2>{en?'Product development team':t('Đội ngũ phát triển sản phẩm')}</h2><strong>LAILA Technical Team</strong><p>{en?'Team credits will be updated as the project develops.':t('Thông tin thành viên sẽ được cập nhật trong các phiên bản tiếp theo.')}</p></section><section className="card"><h2>{en?'About LAILA':'Về LAILA'}</h2><p>{en?'LAILA is the Le Quy Don AI Club: Learning and Applying. The club brings students together to explore artificial intelligence through shared learning, hands-on projects and community activities.':t('LAILA là câu lạc bộ AI Lê Quý Đôn, với tinh thần học hỏi và ứng dụng. Câu lạc bộ kết nối học sinh qua hoạt động học tập, thực hành dự án và chia sẻ kiến thức AI.')}</p><p><a className="text-btn" href={website} target="_blank" rel="noreferrer">Website LAILA <ExternalLink size={14}/></a></p><p><a className="text-btn" href="https://www.facebook.com/profile.php?id=61580590178314" target="_blank" rel="noreferrer">Facebook <ExternalLink size={14}/></a></p></section></div></div>;
}
export function PrivacyPage({onNavigate,isAccount}:{onNavigate:(page:string)=>void;isAccount:boolean}){
 const en=getLanguage()==='en';
 return <div className="content">
  <div className="page-heading">
   <div>
    <div className="eyebrow">NEURO STUDIO</div>
    <h1>{en?'Privacy & data policy':'Quyền riêng tư & Chính sách dữ liệu'}</h1>
   </div>
   <ShieldCheck size={30}/>
  </div>
  <PrivacyPolicy/>
  <div className="row spaced">
   {isAccount&&<button className="secondary" onClick={()=>onNavigate('account')}>{en?'Open My account':'Mở Tài khoản của tôi'}</button>}
   <button className="secondary" onClick={()=>onNavigate('guide')}>{en?'Open User guide':'Mở Hướng dẫn'}</button>
   <button className="primary" onClick={()=>onNavigate('home')}>{en?'My projects':'Dự án của tôi'}</button>
  </div>
 </div>;
}

export function UserGuide({onNavigate,api}:{onNavigate:(page:string)=>void;api?:StudioApi}){const en=getLanguage()==='en';const accountMode=useContext(AccountMode);const [diagBusy,setDiagBusy]=useState(false);const [diagStatus,setDiagStatus]=useState('');const [diagErr,setDiagErr]=useState(false);
 async function triggerDiagnostics(){
  if(!api||diagBusy)return;
  setDiagBusy(true);setDiagStatus('');setDiagErr(false);
  try{
   await downloadAccountDiagnostics(api);
   setDiagStatus(en?'Anonymous diagnostics JSON downloaded.':'Đã tải tệp JSON chẩn đoán ẩn danh.');
  }catch{
   setDiagErr(true);
   setDiagStatus(en?'Could not download diagnostics right now.':'Chưa thể tải JSON chẩn đoán lúc này.');
  }finally{
   setDiagBusy(false);
  }
 }
 const sections=accountMode?accountGuide(en):en?[
 ['Get started','Choose a demo on My projects. CPU demos use offline data. Open System & setup to prepare your training environment.','home'],
 ['Bring your data','Import CSV, image folders or a task dataset ZIP. Select the target and features. Keep validation/test separate from training; Task Studio supports explicit split manifests.','home'],
 ['Build and connect','In Model Lab, select a block to edit parameters. Select a connection and press Delete or Backspace, or remove it in the Connections list. Recommendations suggest compatible additions; you decide whether to apply them.','home'],
 ['Train and monitor','Choose metrics to watch and a primary metric for checkpoint selection. Use a loss compatible with your task. Auto prefers a usable GPU and falls back to CPU. Task Manager shows jobs and system usage.','monitor'],
 ['Evaluate and export','Tune with validation, then evaluate the untouched test set. Export includes model code, preprocessing, configuration and fitted weights. Raw data is excluded.','home'],
 ['Back up and update','Use Workspace backup & restore before updating. Stop the launcher, replace source files and restart with the same data directory. Restore always creates a new directory.','setup'],
 ['Pretrained and custom code','Pretrained weights download on first use and are cached. Custom Python metrics/loss run locally with your current user permissions, are saved with the run and exported with it. Use your own trusted code.','tasks'],
 ['Troubleshooting','If CUDA is unavailable, install a CUDA-enabled engine in System & setup. Reduce batch size or image size for memory errors. Cancel a job from Task Manager; dataset and project metadata remain available.','setup']
]:[
 [t('Bắt đầu'),t('Chọn demo tại Dự án của tôi. Demo CPU dùng dữ liệu offline. Chuẩn bị môi trường tại Máy & cài đặt.'),'home'],
 [t('Nhập dữ liệu'),t('Nhập CSV, thư mục ảnh hoặc ZIP dataset theo task. Chọn target/features và giữ validation/test riêng. Task Studio hỗ trợ manifest khai báo từng split.'),'home'],
 [t('Xây mô hình và kết nối'),t('Chọn block để chỉnh tham số. Chọn đường nối rồi nhấn Delete/Backspace, hoặc xóa trong danh sách kết nối. Gợi ý kết nối cần được bạn chủ động áp dụng.'),'home'],
 [t('Huấn luyện và theo dõi'),t('Chọn các metric theo dõi và một primary metric để chọn checkpoint. Dùng loss phù hợp task. Auto ưu tiên GPU khả dụng, fallback CPU. Task Manager hiển thị job và tài nguyên máy.'),'monitor'],
 [t('Đánh giá và export'),t('Tune bằng validation, sau đó đánh giá trên test độc lập. Export gồm code, preprocessing, config và weights; không kèm dữ liệu gốc.'),'home'],
 [t('Sao lưu và cập nhật'),t('Backup workspace trước khi cập nhật. Dừng launcher, thay source rồi chạy lại với cùng data directory. Restore luôn tạo thư mục mới.'),'setup'],
 [t('Pretrained và custom code'),t('Weights pretrained được tải lần đầu và cache. Custom Python metric/loss chạy trên máy với quyền của user hiện tại, được lưu cùng run và export. Chỉ dùng code do bạn viết hoặc tin cậy.'),'tasks'],
 [t('Khắc phục lỗi'),t('Nếu CUDA không khả dụng, cài engine có CUDA trong Máy & cài đặt. Giảm batch/image size khi thiếu bộ nhớ. Hủy job tại Task Manager; dữ liệu và metadata dự án được giữ.'),'setup']];return <div className="content"><div className="page-heading"><h1>{en?'User guide':'Hướng dẫn'}</h1><BookOpen size={28}/></div><p className="subtitle">{en?'From your first dataset to an independent Python model.':t('Từ dataset đầu tiên tới model Python chạy độc lập.')}</p>{sections.map(([title,body,page],i)=><details className="card" key={title} open={i===0}><summary>{i+1}. {title}</summary><p>{body}</p><button className="secondary" onClick={()=>onNavigate(page)}>{en?'Open workspace':t('Mở trang tương ứng')}</button></details>)}{accountMode&&<section className="card"><h2>{en?'Privacy & anonymous bug reporting':'Quyền riêng tư & báo lỗi ẩn danh'}</h2><p>{en?'Download redacted diagnostics JSON (excludes server paths, emails, credentials, raw datasets, and other accounts). Never attach raw private CSV files when reporting an issue.':'Tải tệp JSON chẩn đoán ẩn danh cho tài khoản của bạn (không gồm đường dẫn máy chủ, email, khóa phiên, dữ liệu gốc hay thông tin tài khoản khác). Không đính kèm tệp CSV riêng tư khi báo lỗi.'}</p><div className="row">{api&&<button type="button" className="secondary" disabled={diagBusy} onClick={()=>void triggerDiagnostics()}><Download size={15}/>{en?'Download anonymous diagnostics JSON':'Tải JSON chẩn đoán ẩn danh'}</button>}<button type="button" className="secondary" onClick={()=>onNavigate('privacy')}>{en?'Privacy & data policy':'Quyền riêng tư & Chính sách dữ liệu'}</button></div>{diagStatus&&<p role={diagErr?'alert':'status'} className={diagErr?'error-text':'fine'}>{diagStatus}</p>}</section>}{!accountMode&&<section className="card"><h2>{en?'Safe bug reporting':'Báo lỗi an toàn'}</h2><p>{en?'Download redacted diagnostics JSON (excludes datasets, model weights, local home paths and credentials). Never attach raw private CSV/images when reporting an issue.':'Tải tệp JSON chẩn đoán đã ẩn thông tin nhạy cảm (không gồm dữ liệu gốc, trọng số mô hình, đường dẫn thư mục người dùng và thông tin xác thực). Không đính kèm dữ liệu riêng tư khi báo lỗi.'}</p><a className="secondary" href="/api/v1/system/diagnostics" download="laila-diagnostics.json">{en?'Download diagnostics JSON':'Tải JSON chẩn đoán'}</a></section>}</div>}
