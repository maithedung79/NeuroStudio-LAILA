import {useMemo,useState} from 'react';
import {classScores} from './classScores';
import {datasetContentHash} from './datasetHash';
import {getLanguage} from './i18n';
import type {EvaluationResult,Graph,GraphNode,RunDetail} from './types';

const escape=(value:unknown)=>String(value??'—').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
const short=(hash?:string)=>hash?.slice(0,12)??'—';
const css=`
@page{size:A4;margin:15mm}
*{box-sizing:border-box}body{font:15px/1.55 system-ui,sans-serif;color:#1a293c;margin:auto;padding:4%;max-width:920px;overflow-wrap:anywhere}
header{border-top:5px solid #147569;padding:1.2rem 0;color:#147569;letter-spacing:.15em;font-weight:bold}
h1,h2,h3{line-height:1.25;break-after:avoid}h1{font-size:1.7rem}h2{border-bottom:1px solid #a8b6c7;padding-bottom:.4rem;margin-top:2rem}
th,td{padding:.45rem;text-align:left;border-bottom:1px solid #d2dbe4;vertical-align:top;white-space:normal}th{color:#225467;background:#eef6f7}
table{table-layout:fixed;width:100%;border-collapse:collapse;margin-bottom:1rem;font-variant-numeric:tabular-nums}
tr{break-inside:avoid}thead{display:table-header-group}
aside{border-left:4px solid #ac6118;padding:.7rem;white-space:pre-wrap}small{color:#455970}
.bar{display:block;height:.38rem;border-top:.38rem solid #147569;margin:.25rem 0}
@media print{body{max-width:none;padding:0;font-size:10pt}h1{font-size:16pt}h2{font-size:13pt}td,th{padding:2mm}*{print-color-adjust:exact}}
`;

// Only emit explicitly listed snapshot fields. No embedded run JSON or scripts.
export function reportHtml(runs:RunDetail[],note:string,warning:boolean,en:boolean){
  const t=(vi:string,eng:string)=>en?eng:vi;
  const table=(head:unknown[],rows:unknown[][],bars?:number[])=>'<table><thead><tr>'+
    head.map(h=>'<th>'+escape(h)+'</th>').join('')+'</tr></thead><tbody>'+
    rows.map((row,i)=>'<tr>'+row.map((v,j)=>'<td>'+escape(v)+
      (bars&&j===1&&Number.isFinite(bars[i])?'<span class="bar" aria-hidden="true" style="width:'+Math.max(0,Math.min(100,bars[i]*100))+'%"></span>':'')+
      '</td>').join('')+'</tr>').join('')+'</tbody></table>';
  const metrics=(result:EvaluationResult)=>{
    const regression=result.task==='regression';
    const mae=Number(result.mae??0),rmse=Number(result.rmse??0),r2=Number(result.r2??0);
    const values=regression?[['MAE',mae],['RMSE',rmse],['R²',r2]]:
      [['Accuracy',result.accuracy],['Macro F1',result.macro_f1]];
    const scale=regression?Math.max(mae,rmse,1e-12):1;
    let html=table([t('Chỉ số','Metric'),t('Giá trị','Value')],values,
      values.map(([,v],i)=>regression&&i===2?NaN:Number(v)/scale));
    if(regression)return html+'<small>'+t('Thanh MAE và RMSE dùng cùng thang đo. Sai số thấp hơn tốt hơn. R² có thể âm.','MAE and RMSE share a scale. Lower errors are better. R² can be negative.')+'</small>';
    const labels=result.labels??[];
    const scores=classScores({labels,confusion_matrix:result.confusion_matrix,report:result.report});
    html+='<h3>'+t('Chỉ số theo lớp','Per-class scores')+'</h3>'+
      table([t('Lớp','Class'),'Precision','Recall','F1',t('Số mẫu','Support')],labels.map((label:string,i:number)=>{
        const r=scores[i];
        return [label,r.precision,r.recall,r['f1-score'],r.support];
      }),scores.map(r=>r.precision));
    html+='<h3>'+t('Ma trận nhầm lẫn','Confusion matrix')+'</h3><p>'+
      t('Hàng là nhãn thật, cột là nhãn dự đoán. Thanh chỉ số có thang 0–1.','Rows show actual labels and columns show predictions. Score bars use a 0–1 scale.')+'</p>';
    for(let i=0;i<labels.length;i+=6){
      html+=table([t('Thật / Đoán','Actual / Predicted'),...labels.slice(i,i+6)],
        labels.map((name:string,k:number)=>[name,...(result.confusion_matrix?.[k]??[]).slice(i,i+6)]));
    }
    return html;
  };
  const title=t('Báo cáo thí nghiệm','Experiment report');
  const content=runs.map((run,index)=>{
    const spec=run.spec,p=spec?.project,d=p?.data,m=run.manifest;
    const model=p?.graphs?.find((g:Graph)=>g.kind==='model')?.nodes.map((n:GraphNode)=>n.type).join(' → ');
    const split=spec?.dataset?.split_counts;
    const dataHash=datasetContentHash(m);
    const splitText=split?[split.train,split.validation,split.test].join(' / '):d?[d.train,d.validation,d.test].map(v=>Math.round(100*v)+'%').join(' / '):'—';
    const rows=[
      [t('Phiên bản','Revision'),spec?.project_revision],['Run ID',run.id],
      [t('Bài toán','Task'),p?.task],[t('Mô hình','Model'),model],['Seed',m?.seed??p?.training?.seed],
      [t('Cột đích','Target'),d?.target],['Train / validation / test',splitText],
      [t('Mã băm dữ liệu / chia tập','Data / split hashes'),(dataHash?short(dataHash):t('Chưa có mã băm','Hash unavailable'))+' / '+short(m?.split_hash)],
    ];
    return '<article><h2>'+escape(p?.name)+'</h2>'+table([t('Cấu hình','Configuration'),t('Khi chạy','At training')],rows)+
      (!index&&note?'<aside>'+escape(note)+'</aside>':'')+
      '<h2>Validation</h2>'+(run.evaluation?metrics(run.evaluation):'<p>—</p>')+'<h2>Test</h2>'+
      (run.test_evaluation?metrics(run.test_evaluation):'<p>'+t('Chưa đánh giá test.','Test not evaluated.')+'</p>')+'</article>';
  }).join('');
  return '<!doctype html><html lang="'+(en?'en':'vi')+'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'+
    '<title>'+title+'</title><style>'+css+'</style></head><body><header>LAILA · NEURO STUDIO</header><h1>'+title+'</h1>'+
    (warning?'<aside>'+t('Khác mục tiêu, dữ liệu, tập validation hoặc thiếu thông tin. Không so sánh trực tiếp.','Targets, data or validation differ or cannot be verified. Avoid direct comparison.')+'</aside>':'')+
    content+'</body></html>';
}

export function ExperimentReport({run,compare,note,warning}:{run:RunDetail;compare:RunDetail|null;note:string;warning:boolean}){
  const [include,setInclude]=useState(false);
  const [open,setOpen]=useState(false);
  const en=getLanguage()==='en';
  const html=useMemo(()=>open?reportHtml(compare?.evaluation?[run,compare]:[run],include?note:'',warning,en):'',[open,run,compare,include,note,warning,en]);
  function download(){
    const url=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download='LAILA-'+run.id+'.html';link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <details className="experiment-report" onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary>{en?'Preview offline report':'Xem trước báo cáo ngoại tuyến'}</summary>
    {open&&<>
      <p>{en?'Review project names, labels and notes before sharing. Open the saved HTML and print on A4 or save as PDF.':'Kiểm tra tên dự án, nhãn và ghi chú trước khi chia sẻ. Mở HTML đã lưu để in A4 hoặc lưu PDF.'}</p>
      {note&&<label><input type="checkbox" checked={include} onChange={e=>setInclude(e.target.checked)}/>{en?'Include notes for this run':'Kèm ghi chú của lượt này'}</label>}
      <iframe sandbox="" title={en?'Report':'Báo cáo'} style={{background:'white',width:'100%',height:450,border:0}} srcDoc={html}/>
      <button className="secondary" onClick={download}>{en?'Download HTML':'Tải báo cáo HTML'}</button>
    </>}
  </details>
}
