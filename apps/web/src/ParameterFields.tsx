import {getLanguage,t} from './i18n';
import React,{useEffect,useState} from 'react';
type Any=any;
export function ParameterFields({rules,values,onChange,prefix=''}:Any){
 return <div className="parameter-fields">{Object.entries(rules||{}).map(([name,rule]:[string,Any])=><ParameterField key={prefix+name} name={name} rule={rule} value={Object.prototype.hasOwnProperty.call(values,name)?values[name]:rule.default} onChange={(value:Any)=>onChange(name,value)}/>)}</div>
}
function ParameterField({name,rule,value,onChange}:Any){
 const en=getLanguage()==='en';
 const json=Array.isArray(rule.default)||rule.types?.some((kind:string)=>['list','NoneType','str'].includes(kind));
 const format=(v:Any)=>json?JSON.stringify(v):String(v);
 const [text,setText]=useState(format(value));
 const [fieldError,setFieldError]=useState('');
 useEffect(()=>{setText(format(value))},[JSON.stringify(value)]);
 const rangeText=()=>`${rule.minimum??'-∞'} .. ${rule.maximum??'∞'}`;
 const numericError=(parsed:number)=>{
  if(!Number.isFinite(parsed))return en?`${name}: enter a finite number.`:`${name}: nhập số hữu hạn.`;
  if(rule.type==='int'&&!Number.isInteger(parsed))return en?`${name}: enter an integer (${rangeText()}).`:`${name}: cần số nguyên (${rangeText()}).`;
  if((rule.minimum!=null&&parsed<rule.minimum)||(rule.maximum!=null&&parsed>rule.maximum))return en?`${name}: value must be within ${rangeText()}.`:`${name}: giá trị phải trong khoảng ${rangeText()}.`;
  return '';
 };
 useEffect(()=>{
  if(json||typeof rule.default==='boolean'||rule.options){setFieldError('');return}
  setFieldError(numericError(Number(value)));
 },[value,en]);
 const hint=<>{rule.description&&<small>{t(rule.description)}</small>}{json&&<small>{t('JSON: dùng số, array hoặc null theo kiểu tham số.')}</small>}</>;
 if(typeof rule.default==='boolean')return <label className="check"><input aria-label={name} type="checkbox" checked={!!value} disabled={rule.options?.length===1} onChange={e=>onChange(e.target.checked)}/>{name}{hint}</label>;
 if(rule.options)return <label>{name}<select aria-label={name} value={value} onChange={e=>onChange(e.target.value)}>{rule.options.map((option:string)=><option key={option} value={option}>{option}</option>)}</select>{hint}</label>;
 return <label>{name}<input aria-label={name} aria-invalid={fieldError?'true':undefined} type={json?'text':'number'} value={text} min={rule.minimum??undefined} max={rule.maximum??undefined} step={rule.type==='int'?1:'any'} spellCheck={false} onChange={e=>{
  const raw=e.target.value;setText(raw);e.target.setCustomValidity('');
  if(json){try{const parsed=JSON.parse(raw),kind=parsed===null?'NoneType':Array.isArray(parsed)?'list':typeof parsed==='number'?(Number.isInteger(parsed)?'int':'float'):typeof parsed==='boolean'?'bool':'str';const allowed=rule.types||['list'];if(!allowed.includes(kind)&&!(kind==='int'&&allowed.includes('float')))throw Error();if(typeof parsed==='number'&&((rule.minimum!=null&&parsed<rule.minimum)||(rule.maximum!=null&&parsed>rule.maximum)))throw Error();setFieldError('');onChange(parsed)}catch{const msg=t('Nhập JSON đúng kiểu và giới hạn của tham số.');setFieldError(msg);e.target.setCustomValidity(msg)}return}
  if(raw.trim()===''){setFieldError(en?`${name}: value is required.`:`${name}: không được để trống.`);return}
  const parsed=Number(raw);
  if(Number.isFinite(parsed)){
   const err=numericError(parsed);
   setFieldError(err);
   onChange(parsed);
  }else{
   setFieldError(en?`${name}: enter a valid number.`:`${name}: nhập một số hợp lệ.`);
  }
 }} onBlur={e=>{if(!e.target.checkValidity())e.target.reportValidity()}} required/>{fieldError&&<small className="error-text" role="alert">{fieldError}</small>}{hint}{!json&&(rule.minimum!=null||rule.maximum!=null)&&<small>{rule.minimum??'-∞'} … {rule.maximum??'∞'}</small>}</label>
}
export function ModelSettings({draft,edit,registry}:Any){
 const en=getLanguage()==='en';
 const graph=draft.graphs.find((g:Any)=>g.kind==='model');
 const [selected,setSelected]=useState(graph.nodes.find((n:Any)=>Object.keys(registry.find((r:Any)=>r.type===n.type)?.params||{}).length)?.id||graph.nodes[0]?.id);
 const node=graph.nodes.find((n:Any)=>n.id===selected)||graph.nodes[0];
 const spec=registry.find((r:Any)=>r.type===node?.type);
 const estimators=registry.filter((r:Any)=>r.backend==='sklearn'&&r.kind==='model'&&r.task===draft.task);
 const incompatibleEstimator=draft.backend==='sklearn'&&node&&!estimators.some((r:Any)=>r.type===node.type);
 const replace=(type:string)=>{const next=registry.find((r:Any)=>r.type===type);if(!next)return;edit((p:Any)=>{const model=p.graphs.find((g:Any)=>g.kind==='model');const original=model.nodes[0];model.nodes=[{...original,type,version:1,params:Object.fromEntries(Object.entries(next.params).map(([k,v]:[string,Any])=>[k,v.default]))}];model.edges=[]});};
 return <section className="model-settings"><h3>{t("Tham số mô hình")}</h3><p className="fine">{t("Thay đổi tại đây được lưu vào project và bộ Python export. Cấu hình của run đã hoàn tất được giữ riêng.")}</p>
 {draft.backend==='sklearn'?<label>{t("Thuật toán")}<select aria-label={t("Thuật toán")} aria-invalid={incompatibleEstimator?'true':undefined} value={node?.type} onChange={e=>replace(e.target.value)}>{incompatibleEstimator&&<option value={node.type}>{node.type} ({en?'incompatible with task':'không khớp bài toán'})</option>}{estimators.map((r:Any)=><option key={r.type} value={r.type}>{r.type}</option>)}</select></label>:<label>{t("Lớp cần cấu hình")}<select aria-label={t("Lớp cần cấu hình")} value={node?.id||''} onChange={e=>setSelected(e.target.value)}>{graph.nodes.map((n:Any)=><option key={n.id} value={n.id}>{n.type} · {n.id}</option>)}</select></label>}
 {spec&&node&&<><p className="fine">{t(spec.description)}</p><ParameterFields prefix={node.id+node.type} rules={spec.params} values={node.params} onChange={(key:string,value:Any)=>edit((p:Any)=>{p.graphs.find((g:Any)=>g.kind==='model').nodes.find((n:Any)=>n.id===node.id).params[key]=value})}/>{!Object.keys(spec.params).length&&<p className="fine">{t("Block này không có tham số cấu hình.")}</p>}</>}
 </section>
}
