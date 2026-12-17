import {t} from './i18n';
import React,{useState} from 'react';
import type {Project,RunDetail} from './types';
import type {Act,Api} from './workspace/contracts';

interface StudyPanelProps{
 run:RunDetail|null;
 draft:Project;
 act:Act;
 edit:(fn:(p:Project)=>void)=>void;
 api:Api;
 offline:boolean;
}

export function StudyPanel({run,draft,act,edit,api,offline}:StudyPanelProps){
 const regression = run?.spec?.project?.task === 'regression';
 const fallback = regression ? 'r2_mean' : 'accuracy_mean';
 const alternative = regression ? 'neg_rmse_mean' : 'macro_f1_mean';
 const [choice, setMetric] = useState<string>();
 const saved = choice ?? run?.study?.metric;
 const metric = saved === alternative ? alternative : fallback;
 const [folds,setFolds]=useState(3),[budget,setBudget]=useState(120),[trials,setTrials]=useState(5),[mode,setMode]=useState('cv'),[space,setSpace]=useState(()=>{const params=run?.spec?.project?.graphs?.find((g)=>g.kind==='model')?.nodes[0]?.params||{};return JSON.stringify('C' in params?{C:[.1,1,10]}:'alpha' in params?{alpha:[.1,1,10]}:'n_neighbors' in params?{n_neighbors:[3,5,9]}:'max_depth' in params?{max_depth:[3,8,0]}:{fit_intercept:[true,false]})});
 const report=run?.study;const runProject=run?.spec?.project;
 if(!run||run.state!=='COMPLETED'||runProject?.backend!=='sklearn')return null;
 const submit=()=>act(async()=>{let parsed:Record<string,unknown>={};if(mode==='search'){try{parsed=JSON.parse(space) as Record<string,unknown>}catch{throw Error(t('Search space cần là JSON object: tên tham số → danh sách giá trị.'))}}await api('/runs/'+run.id+'/study',{mode,folds,budget_seconds:budget,trials,metric,space:parsed})});
 return <section className="card study-panel"><h3>{t("Kiểm tra chéo & tìm hyperparameters")}</h3><p>{t("Chạy lại toàn bộ preprocessing cho từng fold, chỉ trong tập train của run này. Validation và test được giữ ngoài quá trình chọn cấu hình.")}</p><div className="form-grid"><label>{t("Phương pháp")}<select value={mode} onChange={e=>setMode(e.target.value)}><option value="cv">Cross-validation</option><option value="search">{t("Tìm kiếm có giới hạn")}</option></select></label><label>{t("Số fold")}<input type="number" min={2} max={10} value={folds} onChange={e=>setFolds(Number(e.target.value))}/></label><label>{t("Giới hạn thời gian (giây)")}<input type="number" min={10} max={1800} value={budget} onChange={e=>setBudget(Number(e.target.value))}/></label><label>{t("Tiêu chí")}<select value={metric} onChange={e=>setMetric(e.target.value)}>{regression?<><option value="r2_mean">{t("R² trung bình")}</option><option value="neg_rmse_mean">{t("−RMSE trung bình")}</option></>:<><option value="accuracy_mean">{t("Accuracy trung bình")}</option><option value="macro_f1_mean">{t("Macro-F1 trung bình")}</option></>}</select>{metric==='neg_rmse_mean'&&<small>{t("−RMSE càng gần 0 càng tốt.")}</small>}</label>{mode==='search'&&<><label>{t("Số trial tối đa")}<input type="number" min={1} max={20} value={trials} onChange={e=>setTrials(Number(e.target.value))}/></label><label>Search space<textarea aria-label="Search space" rows={4} value={space} onChange={e=>setSpace(e.target.value)}/><small>{t("Dùng tên tham số của thuật toán đang chọn. Ví dụ RandomForest:")} {'{"max_depth":[3,8,0],"n_estimators":[50,100]}'}</small></label></>}</div><button className="primary" disabled={offline} onClick={submit}>{t("Chạy kiểm tra")}</button>{report&&<><p className="fine">{report.estimator} · {report.trials.length} trial · {report.elapsed_seconds.toFixed(1)} {t("giây")}{report.budget_exhausted?t(' · Đã hết budget'):''}</p><div className="table-scroll"><table><thead><tr><th>Trial</th><th>{regression ? 'R² CV' : 'Accuracy CV'}</th><th>{regression ? '−RMSE CV' : 'Macro-F1 CV'}</th><th>{t("Trạng thái")}</th></tr></thead><tbody>{report.trials.map((trial)=><tr key={trial.index}><td>{trial.index}</td><td>{(trial.accuracy_mean??trial.r2_mean)?.toFixed(4)??'-'}</td><td>{(trial.macro_f1_mean??trial.neg_rmse_mean)?.toFixed(4)??'-'}</td><td>{trial.error||trial.state}</td></tr>)}</tbody></table></div>{report.best&&<details open><summary>{t("Cấu hình tốt nhất · CV")}</summary><pre>{JSON.stringify(report.best.parameters,null,2)}</pre><button className="secondary" disabled={draft.task!==runProject.task} title={draft.task!==runProject.task?t('Chọn run cùng loại bài toán với bản nháp.'):undefined} onClick={()=>edit((p)=>{const model=p.graphs.find((g)=>g.kind==='model');if(model&&report.best)model.nodes=[{...model.nodes[0],type:report.estimator,version:1,params:report.best.parameters}];if(model)model.edges=[]})}>{t("Áp dụng vào bản nháp · cần train mới")}</button></details>}</>}</section>
}
