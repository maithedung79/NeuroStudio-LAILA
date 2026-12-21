import {t,getLanguage} from './i18n';
import {acceleratorLabel} from './deviceOptions';
import React from 'react';
import {Cpu,Activity,Check,AlertCircle} from 'lucide-react';
import type {DoctorResult,HardwareInfo,SystemStatus} from './types';

interface HardwarePanelProps{
 hardware:HardwareInfo|null;
 system:SystemStatus|null;
 doctor:DoctorResult|null;
 check:()=>void;
 install:(profile:string)=>void;
}

export function HardwarePanel({hardware,system,doctor,check,install}:HardwarePanelProps){
 const gpus=hardware?.gpus||[];
 const cpuBuild=system?.torch_version?.includes('+cpu');
 const checked=!!doctor&&doctor.engine_python===system?.engine_python;
 const usable=checked&&!!doctor?.device&&doctor.device!=='cpu';
 const txt=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
 const pillLabel=usable?t('GPU sẵn sàng'):cpuBuild?'PyTorch CPU':system?.torch_version?'PyTorch':t('Chưa cài PyTorch');
 return <section className="card hardware-panel"><div className="section-head"><h3><Cpu size={18}/>{t("Thiết bị & khả năng tăng tốc")}</h3><span className={'pill '+(usable?'mint':'')}>{pillLabel}</span></div>
 <div className="hardware-grid"><div><small>{txt('GPU trên máy','GPUs on this machine')}</small><strong>{hardware?gpus.length+t(' thiết bị'):t('Đang kiểm tra…')}</strong></div><div><small>{t("PyTorch của engine")}</small><strong>{system?.torch_version||t('Chưa cài')}</strong></div></div>
 {!system?.torch_version&&<p className="fine">{t("Quy trình CSV và Iris vẫn chạy đầy đủ bằng CPU mà không cần cài PyTorch.")}</p>}
 {gpus.map((g,idx)=><div className="gpu-device" key={(g.backend||'cuda')+':'+(g.index??idx)}><Cpu size={20}/><div><strong>GPU {g.index??idx} · {g.name}</strong><small>{g.memory_mb?(g.memory_mb/1024).toFixed(1)+' GB':txt('Bộ nhớ chia sẻ/chưa đo','Shared/unmeasured memory')} · {acceleratorLabel(g.backend||'cuda')} {g.driver}</small></div></div>)}
 {hardware?.error&&gpus.length>0&&<p className="fine">{hardware.error}</p>}
 {hardware&&hardware.recommended_profile!=='cpu'&&gpus.length>0&&!usable&&(cpuBuild||checked)&&<div className="callout"><strong>{txt('Đã nhận GPU, cần runtime tương thích','GPU detected; a compatible runtime is required')}</strong><p>{txt('Cài PyTorch phù hợp với GPU và hệ điều hành, sau đó kiểm tra phép tính thực tế.','Install PyTorch for this GPU and operating system, then check an actual computation.')}</p><button className="primary" disabled={system?.setup?.state==='RUNNING'} onClick={()=>install(hardware.recommended_profile)}>{txt('Cài runtime GPU phù hợp','Install compatible GPU runtime')}</button></div>}
 {checked&&<div className={'hardware-result '+(usable?'success-text':'')}>
 {usable?<Check size={18}/>:<AlertCircle size={18}/>}<span>{usable?`${doctor?.device_name} · ${doctor?.device} ${t('đã chạy phép tính PyTorch')}`:t(doctor?.reason||t('Engine đang dùng CPU.'))}</span></div>}
 <button className="secondary" disabled={system?.setup?.state==='RUNNING'} onClick={check}><Activity size={15}/>{t("Kiểm tra máy")}</button>
 <details className="technical-details"><summary>{t("Thông tin kỹ thuật")}</summary><p>Python engine: <code>{system?.engine_python}</code></p>{doctor&&<pre>{JSON.stringify(doctor,null,2)}</pre>}</details>
 </section>
}
