import { useRef, useState } from 'react';
import { getLanguage } from './i18n';
import { helpContent, helpSuggestions, type HelpFacts, type HelpId } from './contextHelp';
const tr=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
export function ContextHelp({facts,scope,follow,lesson}:{facts:HelpFacts;scope:string;follow:(field:string)=>void;lesson:(id:string)=>void}){
  const preference='neurostudio-help-'+Array.from(scope).reduce((hash,char)=>Math.imul(hash^char.charCodeAt(0),16777619)>>>0,2166136261).toString(16);
  const [enabled,setEnabled]=useState(()=>{try{return localStorage.getItem(preference)!=='0';}catch{return true;}});
  const toggleButton=useRef<HTMLButtonElement>(null);
  const [dismissed,setDismissed]=useState<HelpId[]>([]);
  function toggle(){const next=!enabled;setEnabled(next);try{localStorage.setItem(preference,next?'1':'0');}catch{/* Display remains usable without storage. */}}
  const suggestions=helpSuggestions(facts).filter(id=>!dismissed.includes(id));
  const primary=suggestions[0];
  const dismiss=(id:HelpId)=>{setDismissed(previous=>[...previous,id]);window.requestAnimationFrame(()=>toggleButton.current?.focus());};
  const render=(id:HelpId)=><div><p>{getLanguage()==='en'?helpContent[id].en:helpContent[id].vi}</p><button className="secondary" onClick={()=>follow(helpContent[id].field)}>{tr('Mở nơi kiểm tra','Open relevant controls')}</button>{helpContent[id].lesson&&<button className="text-btn" onClick={()=>lesson(helpContent[id].lesson!)}>{tr('Đọc bài liên quan','Read related lesson')}</button>}<button className="text-btn" onClick={()=>dismiss(id)}>{tr('Đóng gợi ý','Dismiss hint')}</button></div>;
  return <aside onKeyDown={event=>{if(event.key==='Escape'&&primary){event.preventDefault();dismiss(primary);}}} className="card context-help" aria-label={tr('Trợ giúp tại chỗ','Context help')}>
    <div className="section-head"><h3>{tr('Trợ giúp tại chỗ','Context help')}</h3><button ref={toggleButton} className="text-btn" aria-pressed={enabled} onClick={toggle}>{enabled?tr('Tắt gợi ý','Turn hints off'):tr('Bật gợi ý','Turn hints on')}</button></div>
    {enabled&&(primary?<>{render(primary)}{suggestions.length>1&&<details><summary>{tr('Gợi ý khác','More hints')}</summary>{suggestions.slice(1).map(id=><div key={id}>{render(id)}</div>)}</details>}</>:<details><summary>{tr('Cần giải thích thêm','Need more help')}</summary><p>{tr('Kiểm tra dữ liệu, chọn nhãn và giữ riêng các tập dữ liệu. Thư viện bài học có hướng dẫn đọc được khi mất mạng.','Check data, choose a target and keep data splits separate. The lesson library works offline.')}</p><button className="text-btn" onClick={()=>lesson('data')}>{tr('Mở bài dữ liệu','Open the data lesson')}</button></details>)}
  </aside>;
}
