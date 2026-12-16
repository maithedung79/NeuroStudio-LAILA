import React, {useState,useEffect,useRef,useCallback} from 'react';
import type {WorkspaceSession} from './auth/bootstrap/session';
import type {Preferences} from './auth/bootstrap/SessionGate';
import GraphEditor from './GraphEditor';
import {classScores} from './classScores';
import {RegressionEvaluation} from './RegressionEvaluation';
import {StudyPanel} from './StudyPanel';
import {TrainingSettings} from './TrainingSettings';
import {ModelSettings} from './ParameterFields';
import {t, getLanguage} from './i18n';
import {WorkspaceNav, WorkspaceHeader, Environment} from './WorkspaceNav';
import {AccountSettings} from './auth/AccountSettings';
import {AccountMode} from './auth/AccountMode';
import {Experiments,useExperimentDrafts,comparable as canCompare} from './Experiments';
import {DatasetLibrary} from './DatasetLibrary';
import {DatasetReconnect} from './DatasetReconnect';
import {ProjectLibrary, RenameProject, TrashProject, VersionHistory} from './projects/ProjectLibrary';
import {LocalDraftRecovery, useLocalDraft, validSplit} from './projects/LocalDraft';
import {draftStorageKey} from './projects/draftStorage';
import type {SavedProject} from './projects/ProjectLibrary';
import {WorkspaceError} from './auth/bootstrap/session';
import './workspace.css';
import {DemoGallery} from './DemoGallery';
import {ExplorationStudio} from './ExplorationStudio';
import {LearningStudio} from './LearningStudio';
import {TaskStudio} from './TaskStudio';
import {ProjectSwitcher} from './ProjectSwitcher';
import {AboutUs,PrivacyPage,UserGuide} from './ProductPages';
import {TaskManager} from './TaskManager';
import {SplitImport} from './SplitImport';
import {MaintenancePanel} from './MaintenancePanel';
import {RestoreFile} from './RestoreFile';
import {OfflineReadiness} from './OfflineReadiness';
import {HardwarePanel} from './HardwarePanel';
import {BatchPredict} from './BatchPredict';
import {computeQuotaMessage} from './computeFormat';
import {TabularPredict} from './TabularPredict';
import '@xyflow/react/dist/style.css';
import {AreaChart,Area,LineChart,Line,CartesianGrid,XAxis,YAxis,Tooltip,ResponsiveContainer,BarChart,Bar} from 'recharts';
import {History,Activity,ArrowRight,ArrowLeft,BookOpen,Box,Check,ChevronDown,ChevronRight,Copy,Database,Download,FileCode2,FlaskConical,FolderOpen,GitBranch,HelpCircle,Layers3,Leaf,LoaderCircle,Play,Plus,RotateCcw,RotateCw,Save,Search,Settings2,ShieldCheck,Square,Upload,X,ZoomIn,AlertCircle,Cpu,Trash2} from 'lucide-react';
type Any=any;
type PendingImport =
 | {mode:'create';image:boolean;task:'classification'|'regression';target?:string;activeProjectIdAtStart:string|null}
 | {mode:'attach';projectId:string;image:boolean};
import {taskNames, terminal, statusNames} from './jobLabels';
const labs=[{name:'Dữ liệu',en:'Data Lab',icon:Database},{name:'Mô hình',en:'Model Lab',icon:GitBranch},{name:'Huấn luyện',en:'Training Lab',icon:Activity},{name:'Đánh giá',en:'Evaluation Lab',icon:FlaskConical},{name:'Xuất dự án',en:'Export Lab',icon:FileCode2}];
const clone=(x:Any)=>structuredClone(x);
const effectiveInputMode=(p:Any)=>(p?.backend==='sklearn'?'tabular':['image','tabular','sequence_cl','sequence_lf'].includes(p?.data?.input_mode)?p.data.input_mode:'image');
export default function Workspace(props: WorkspaceSession & Preferences){
 const {user,api,theme,setTheme,language}=props;
 const [historySource,setHistorySource]=useState<SavedProject|null>(null);
 const [offlineLesson,setOfflineLesson]=useState('');
 const [explorationStart,setExplorationStart]=useState<{id:string;target:string}>();
 const [conflict,setConflict]=useState(false);
 const [retry,setRetry]=useState(0);
 const [deleteTarget,setDeleteTarget]=useState<Any>(null),[trashed,setTrashed]=useState<Any[]>([]);
 const [hardware,setHardware]=useState<Any>(null);
 const importReads=useRef(new Map<string,number>());
 const [pausedImports,setPausedImports]=useState<string[]>([]);
 const importContext=useRef(new Map<string,{page:number;draft:Any}>());
 const navigation=useRef(0);
 const pendingImports=useRef<Record<string,PendingImport>>({});
 const activeHomeImport=useRef<string|null>(null);
 const importSubmitting=useRef(false);
 const [importing,setImporting]=useState(false);
 const [ready,setReady]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [taskPreset,setTaskPreset]=useState('segmentation');
 const [projects,setProjects]=useState<Any[]>([]),[templates,setTemplates]=useState<Any>({}),[registry,setRegistry]=useState<Any[]>([]),[datasets,setDatasets]=useState<Any[]>([]);
 const [record,setRecord]=useState<Any>(null),[draft,setDraft]=useState<Any>(null),[lab,setLab]=useState(0),[page,setPage]=useState('home');
 const pageRef=useRef(page);
 pageRef.current=page;
 const templatesRef=useRef<Any>({});
 templatesRef.current=templates;
 const [advanced,setAdvanced]=useState(false),[learning,setLearning]=useState(false);
 const [validationGeneration,setValidationGeneration]=useState(0);
 const [validation,setValidation]=useState<Any>(null),[profile,setProfile]=useState<Any>(null),[system,setSystem]=useState<Any>(null),[doctor,setDoctor]=useState<Any>(null);
 const [jobs,setJobs]=useState<Any[]>([]),[run,setRun]=useState<Any>(null),[events,setEvents]=useState<Any[]>([]),[busy,setBusy]=useState(false),[saving,setSaving]=useState(false),[dirty,setDirty]=useState(false);
 const [curriculum,setCurriculum]=useState<Any>(null),[progress,setProgress]=useState<Any>({}),[lessonPath,setLessonPath]=useState('all'),[compare,setCompare]=useState<Any>(null),[transformPreview,setTransformPreview]=useState<Any>(null),[explanation,setExplanation]=useState<Any>(null),[featureMaps,setFeatureMaps]=useState<Any>(null),[backupJobs,setBackupJobs]=useState<Any[]>([]),[environments,setEnvironments]=useState<Any>(null),[filter,setFilter]=useState(''),[cell,setCell]=useState<Any>(null);
 const undo=useRef<Any[]>([]),redo=useRef<Any[]>([]),recordRef=useRef<Any>(null),draftRef=useRef<Any>(null),savingRef=useRef<Promise<Any>|null>(null),importRef=useRef<HTMLInputElement>(null),folderRef=useRef<HTMLInputElement>(null),projectImport=useRef<HTMLInputElement>(null);
 const selectedRun=useRef<string|null>(null),seen=useRef(new Set<string>());
 const runRequest=useRef(0),comparisonRequest=useRef(0);
 const [loadingRun,setLoadingRun]=useState(''),[loadingComparison,setLoadingComparison]=useState('');
 const trainSubmitting=useRef(false),pendingTrainKey=useRef<{sig:string;key:string}|null>(null);
 const projectLabsRef=useRef<Record<string,number>>({});
 const syncedLocalRef=useRef<{projectId:string;labs:Record<string,number>}>({projectId:'',labs:{}});
 const workspaceScope=user?.id||system?.data_directory||'local';
 function readStepStore(key:string):Any{try{const raw=localStorage.getItem(key);return raw?JSON.parse(raw):null}catch{return null}}
 function writeStepStore(key:string,val:Any){try{localStorage.setItem(key,JSON.stringify(val))}catch{}}
 const draftScopeKey = ready
  ? (user ? draftStorageKey({kind: 'account', userId: user.id})
    : system?.data_directory ? draftStorageKey({kind: 'local', folder: system.data_directory}) : undefined)
  : undefined;
 const draftUnavailable = useLocalDraft(draftScopeKey,record,draft,dirty);
 const experimentDrafts=useExperimentDrafts();
 const [saveFailed,setSaveFailed] = useState(false);
 const [renaming,setRenaming]=useState(false);
 function confirmDelete(project:SavedProject){setError('');setDeleteTarget(project)}
 const langTxt=(vi:string,en:string)=>getLanguage()==='en'?en:vi;
 const storageError=()=>langTxt('Đã hết dung lượng hoặc số tệp cho phép. Mở Tài khoản để dọn dữ liệu.','Storage limit reached. Open My account to free up space.');
 const workerError=()=>langTxt('Dịch vụ CPU đang tạm dừng. Hãy thử lại khi kết nối được khôi phục.','The CPU service is offline. Try again when the connection returns.');
 const formatError=(e:Any)=>e?.code==='WORKER_UNAVAILABLE'?workerError():e?.code==='STORAGE_LIMIT'?storageError():e?.code==='CPU_QUOTA_EXCEEDED'?computeQuotaMessage(getLanguage()==='en',e?.payload?.reset_at):e?.code==='JOB_LIMIT_REACHED'?langTxt(e.message,'Your queue is full. Wait for a job to finish or cancel one in Task Manager, then try again.'):/Failed to fetch|NetworkError|Load failed/.test(e?.message||'')?t('Mất kết nối với ứng dụng. Kiểm tra launcher còn chạy rồi tải lại trang.'):typeof e==='string'?t(e):e?.message||String(e);
 const importErrorMessage=(e:Any)=>{const base=formatError(e);const hint=langTxt('Không có thay đổi dự án nào được lưu. Kiểm tra hoặc sửa tệp rồi thử nhập lại.','No project changes were saved. Check or fix the file and try importing again.');return base.includes(hint)?base:`${base} ${hint}`};
 const alertError=(e:Any)=>{if(e?.name==='AbortError')return;setError(formatError(e))};
 const act=async(fn:()=>Promise<Any>)=>{setError('');setBusy(true);try{return await fn()}catch(e){alertError(e)}finally{setBusy(false)}};
 useEffect(()=>{setError('');(async()=>{try{const [p,t,r,d,s,c,pr,j]=await Promise.all([api('/projects'),api('/templates'),api('/catalog/blocks'),api('/datasets'),api('/system/status'),api('/curriculum'),api('/learning'),api('/runs')]);const localState=!user?await api('/local/state').catch(()=>({})):{};if(localState?.project_labs&&typeof localState.project_labs==='object')projectLabsRef.current={...localState.project_labs};syncedLocalRef.current={projectId:typeof localState?.last_project_id==='string'?localState.last_project_id:'',labs:{...projectLabsRef.current}};const scope=user?.id||s?.data_directory||'local';const savedLesson=localState?.last_lesson_id||readStepStore('neurostudio-lesson:'+scope)?.id;if(typeof savedLesson==='string'&&savedLesson)setLessonPath(savedLesson);setProjects(p);setTemplates(t);setRegistry(r);setDatasets(d);setSystem(s);api('/project-trash').then(setTrashed).catch(()=>{});api('/system/hardware').then(setHardware).catch(()=>{});setCurriculum(c);setProgress(pr);setJobs(j);setBackupJobs(j.filter((x:Any)=>x.kind==='backup'));seen.current=new Set(j.filter((x:Any)=>terminal.includes(x.state)).map((x:Any)=>x.id));setReady(true);if(p.length){const last=readStepStore('neurostudio-last-view:'+scope);const activeTrain=j.find((x:Any)=>x.kind==='train'&&!terminal.includes(x.state)&&p.some((proj:Any)=>proj.id===x.project_id));const preferredId=activeTrain?.project_id||localState?.last_project_id||last?.projectId;const initial=p.find((proj:Any)=>proj.id===preferredId)||p[0];const savedStep=projectLabsRef.current[initial.id]??(typeof last?.lab==='number'&&last.projectId===initial.id?last.lab:0);open(initial,activeTrain?2:savedStep);pageRef.current='home';setPage('home');const recent=activeTrain||j.find((x:Any)=>x.kind==='train'&&x.project_id===initial.id);if(recent)await selectExperiment(recent.id)}}catch(e){alertError(e)}})()},[retry]);
 useEffect(()=>{window.scrollTo(0,0)},[page,lab]);
 useEffect(()=>{if(!ready||!record?.id)return;projectLabsRef.current[record.id]=lab;writeStepStore('neurostudio-last-view:'+workspaceScope,{projectId:record.id,lab});writeStepStore('neurostudio-project-step:'+workspaceScope+':'+record.id,{lab});if(user)return;if(syncedLocalRef.current.projectId===record.id&&syncedLocalRef.current.labs[record.id]===lab)return;const pid=record.id;const timer=window.setTimeout(()=>{syncedLocalRef.current={projectId:pid,labs:{...syncedLocalRef.current.labs,[pid]:lab}};api('/local/state',{last_project_id:pid,project_labs:{[pid]:lab}},'PUT').catch(()=>{})},150);const clear=()=>window.clearTimeout(timer);window.addEventListener('pagehide',clear);return ()=>{window.removeEventListener('pagehide',clear);clear()}},[ready,record?.id,lab,workspaceScope,user]);
 const updateLessonPath=useCallback((next:string)=>{setLessonPath(next);writeStepStore('neurostudio-lesson:'+workspaceScope,{id:next});if(!user)api('/local/state',{last_lesson_id:next},'PUT').catch(()=>{})},[user,workspaceScope]);
 function open(r:Any,initialLab=0){setConflict(false);setSaveFailed(false);setNotice('');changeRun(null);recordRef.current=r;draftRef.current=clone(r.project);setRecord(r);setDraft(clone(r.project));setDirty(false);undo.current=[];redo.current=[];setProfile(null);setLab(initialLab);pageRef.current='studio';setPage('studio');setValidation(null);setValidationGeneration(g=>g+1);setTransformPreview(null)}
 const splitSum=draft?Math.round((draft.data.train+draft.data.validation+draft.data.test)*100):100;
 const splitInvalid=!!draft&&!validSplit(draft.data);
 const edit=useCallback((fn:(p:Any)=>void)=>{if(!draftRef.current)return;const p=clone(draftRef.current);fn(p);undo.current.push(clone(draftRef.current));if(undo.current.length>80)undo.current.shift();redo.current=[];draftRef.current=p;setDraft(p);setDirty(true);setTransformPreview(null);pendingTrainKey.current=null},[]);
 function history(back:boolean){const source=back?undo.current:redo.current,target=back?redo.current:undo.current;if(!source.length)return;target.push(clone(draftRef.current));const p=source.pop();draftRef.current=p;setDraft(p);setDirty(true);setTransformPreview(null);pendingTrainKey.current=null}
 async function save():Promise<Any>{
  while(savingRef.current)await savingRef.current;
  const current=recordRef.current,p=clone(draftRef.current);if(!current)return;
  if(JSON.stringify(current.project)===JSON.stringify(p)){setDirty(false);setSaveFailed(false);return current}
  setSaving(true);const promise=api('/projects/'+current.id,{revision:current.revision,project:p},'PUT');savingRef.current=promise;
  try{const r=await promise;if(saveFailed)setError('');setSaveFailed(false);recordRef.current=r;setRecord(r);setDirty(JSON.stringify(draftRef.current)!==JSON.stringify(p));setProjects(prev=>[r,...prev.filter(x=>x.id!==r.id)]);return r}
  catch(e){
   if(e instanceof WorkspaceError && (e.status===409||e.status===404))setConflict(true);
   setSaveFailed(true);
   alertError(e);throw e
  }finally{savingRef.current=null;setSaving(false)}
 }
 useEffect(()=>{if(!dirty||conflict||splitInvalid)return;const id=setTimeout(()=>{save().catch(()=>{})},800);return()=>clearTimeout(id)},[draft,dirty,conflict,splitInvalid]);
 const validationKey=JSON.stringify(draft&&{...draft,graphs:draft.graphs.map((g:Any)=>({...g,nodes:g.nodes.map(({position,...n}:Any)=>n)}))});
 useEffect(()=>{if(!draft)return;if(splitInvalid){setValidation({ok:false,errors:[{code:'SPLIT_SUM',graph:'data',message:langTxt(`Tổng tỷ lệ chia tập đang là ${splitSum}%, cần bằng 100%.`,`Split percentages sum to ${splitSum}%, must equal 100%.`)}]});return}let alive=true;const id=setTimeout(()=>{api('/graphs/validate',draft).then(x=>{if(alive)setValidation(x)}).catch(e=>{if(alive){setValidation({ok:false,errors:[{code:'VALIDATION_ERROR',message:formatError(e)}]});alertError(e)}})},350);return()=>{alive=false;clearTimeout(id)}},[validationKey,validationGeneration,splitInvalid,splitSum]);
 useEffect(()=>{const before=(e:BeforeUnloadEvent)=>{if(dirty||experimentDrafts.dirty){e.preventDefault();e.returnValue=''}};window.addEventListener('beforeunload',before);return()=>window.removeEventListener('beforeunload',before)},[dirty,experimentDrafts.dirty]);
 useEffect(()=>{if(!ready)return;let polling=false;const timer=setInterval(async()=>{if(polling)return;polling=true;try{const [j,s]=await Promise.all([api('/runs'),api('/system/status')]);setJobs(j);setBackupJobs(j.filter((x:Any)=>x.kind==='backup'));setSystem(s);
   for(const job of j){
    if(job.kind==='inference'||job.kind==='task_predict')continue; // The requesting panel owns prediction feedback.
    if((job.state==='FAILED'||job.state==='CANCELLED'||job.state==='INTERRUPTED')&&!seen.current.has(job.id)){
     seen.current.add(job.id);
     const intent=pendingImports.current[job.id];
     if(intent){
      importContext.current.delete(job.id);
      delete pendingImports.current[job.id];
      if(activeHomeImport.current===job.id){activeHomeImport.current=null;setImporting(false)}
      setNotice('');
      if(job.state==='CANCELLED'){
       setError('');
       setNotice(intent.mode==='create'
        ?langTxt('Đã hủy nhập dữ liệu. Không có dự án mới nào được tạo; bạn có thể chọn tệp và thử lại.','Data import cancelled. No new project was created; choose a file and try again.')
        :langTxt('Đã hủy nhập dữ liệu. Dự án hiện tại được giữ nguyên; bạn có thể thử lại.','Data import cancelled. Your current project is unchanged; you can try again.'));
      }else{
       const raw=job.error?.startsWith('WORKER_UNAVAILABLE')?langTxt('Tác vụ bị gián đoạn. Hãy kiểm tra trạng thái dịch vụ CPU trước khi chạy lại.','Job interrupted. Check the CPU service before retrying.'):job.error?.startsWith('STORAGE_LIMIT')?storageError():job.error||t('Tác vụ thất bại. Xem Máy & cài đặt.');
       setError(importErrorMessage(raw));
      }
     }else if(job.state==='FAILED'){
      // Exploration Studio already shows the error alongside its recovery actions.
      if(job.kind==='exploration'&&pageRef.current==='exploration')continue;
      if(job.kind==='import'||job.kind==='download'||job.kind==='clean')setNotice('');
      setError(job.error?.startsWith('WORKER_UNAVAILABLE')?langTxt('Tác vụ bị gián đoạn. Hãy kiểm tra trạng thái dịch vụ CPU trước khi chạy lại.','Job interrupted. Check the CPU service before retrying.'):job.error?.startsWith('STORAGE_LIMIT')?storageError():job.error||t('Tác vụ thất bại. Xem Máy & cài đặt.'))
     }
     continue;
    }
    if(job.state!=='COMPLETED'||seen.current.has(job.id))continue;
    const importingData=['import','download','clean'].includes(job.kind);
    let detail;
    try{
     detail=await api('/runs/'+job.id);
     if(importingData)setDatasets(await api('/datasets'));
    }catch(e){
     if(!pendingImports.current[job.id])throw e;
     const attempts=(importReads.current.get(job.id)??0)+1;
     importReads.current.set(job.id,attempts);
     if(attempts>=3){
      seen.current.add(job.id);
      setPausedImports(ids=>[...ids,job.id]);
      if(activeHomeImport.current===job.id){activeHomeImport.current=null;setImporting(false)}
      setNotice('');
     }
     continue;
    }
    importReads.current.delete(job.id);
    seen.current.add(job.id);
    if(job.kind==='doctor')setDoctor(detail.result);
    if(job.kind==='preview')setTransformPreview(detail.result);
    if(job.kind==='explain')setExplanation(detail.result);
    if(job.kind==='feature_maps')setFeatureMaps(detail.result);
    if(job.kind==='restore')setNotice(detail.result.directory+' · '+detail.result.message);
    if(job.kind==='profile'&&!detail.spec.library&&detail.spec.dataset.id===draftRef.current?.data.dataset_id&&detail.spec.target===draftRef.current?.data.target){setProfile(detail.result);if(draftRef.current.task!=='regression'&&detail.result.classes>1&&draftRef.current.classes!==detail.result.classes)edit(p=>{p.classes=detail.result.classes})}
    if(importingData){
     const context=importContext.current.get(job.id);
     importContext.current.delete(job.id);
     const unchanged=()=>context?.page===navigation.current&&context.draft===draftRef.current;
     const intent=pendingImports.current[job.id];
     delete pendingImports.current[job.id];
     if(activeHomeImport.current===job.id){activeHomeImport.current=null;setImporting(false)}
     const data=detail.result?.dataset,preview=detail.result?.profile;
     if(intent?.mode==='create'&&data){
      const stillOnHome=unchanged()&&pageRef.current==='home'&&(recordRef.current?.id??null)===intent.activeProjectIdAtStart;
      if(stillOnHome){
       if(recordRef.current)await save();
       if(!unchanged())continue;
       const project=buildImportedProject(intent.image,intent.task,data,preview,intent.target);
       // The server may have committed before the response was lost. Never replay the POST.
       let saved;
       try{saved=await api('/projects',project)}
       catch(e){
        const entries=await api('/projects');
        setProjects(entries);
        saved=entries.find((p:Any)=>p.project.data.dataset_id===data.id);
        if(!saved){setNotice('');throw e}
       }
       if(!unchanged()){
        setProjects(prev=>[saved,...prev.filter(p=>p.id!==saved.id)]);
        setNotice(langTxt('Dự án đã có trong Dự án của tôi.','The project is available in My projects.'));
        continue;
       }
       addAndOpen(saved);
       setProfile(preview||null);setLab(0);pageRef.current='studio';setPage('studio');
       setNotice(t('Đã chọn dữ liệu vừa nhập. Kiểm tra nhãn, số lớp và chia tập trước khi huấn luyện.'));
       if(preview?.kind==='tabular'&&!preview.classes&&saved.project.task!=='regression')await api('/datasets/'+data.id+'/profile',{target:saved.project.data.target});
      }else{
       setNotice(langTxt(`Dữ liệu "${data.name}" đã nhập xong và có sẵn trong danh sách dataset để chọn khi cần.`,`Dataset "${data.name}" finished importing and is ready in the dataset list.`));
      }
     }else if(intent?.mode==='attach'&&data&&unchanged()&&intent.projectId===recordRef.current?.id&&pageRef.current==='studio'){
      const prev=draftRef.current;
      const cols:string[]=preview?.kind==='tabular'&&Array.isArray(preview.columns)?preview.columns.map((c:Any)=>c.name):[];
      const nextTarget=!cols.length||cols.includes(prev?.data?.target)?prev?.data?.target:cols.at(-1);
      const savedFeatures:string[]=Array.isArray(prev?.data?.features)?prev.data.features:[];
      const missingFeatures=savedFeatures.length&&cols.length?savedFeatures.filter(f=>!cols.includes(f)||f===nextTarget):[];
      const nextFeatures=missingFeatures.length===0?savedFeatures:[];
      edit(p=>{p.data.dataset_id=data.id;p.data.target=nextTarget;p.data.features=nextFeatures;
       if(p.task!=='regression'&&preview?.classes>1){p.classes=preview.classes;if(p.backend==='torch'){const model=p.graphs.find((g:Any)=>g.kind==='model');const head=[...model.nodes].reverse().find((n:Any)=>n.type==='Linear');if(head)head.params.out_features=p.classes}}
      });
      setProfile(preview||null);setLab(0);pageRef.current='studio';setPage('studio');
      setNotice(missingFeatures.length
       ?langTxt(`Đã gắn "${data.name}". Một số đặc trưng đã lưu (${missingFeatures.join(', ')}) không có trong tệp mới nên đã đặt lại danh sách đặc trưng.`,`Attached "${data.name}". Saved features missing in this file (${missingFeatures.join(', ')}) were reset.`)
       :t('Đã chọn dữ liệu vừa nhập. Kiểm tra nhãn, số lớp và chia tập trước khi huấn luyện.'));
      if(preview?.kind==='tabular'&&!preview.classes&&draftRef.current?.task!=='regression')await api('/datasets/'+data.id+'/profile',{target:draftRef.current?.data.target});
     }else{
      if(detail.result?.profile&&data?.id===draftRef.current?.data.dataset_id)setProfile(detail.result.profile);
      setNotice(data?langTxt(`Dữ liệu "${data.name}" đã sẵn sàng trong danh sách dataset.`,`Dataset "${data.name}" is ready in the dataset list.`):t('Dữ liệu đã sẵn sàng trong danh sách dataset.'));
     }
    }
   }
   if(selectedRun.current){
    const request=runRequest.current;
    try{
     const detail=await api('/runs/'+selectedRun.current);
     if(request===runRequest.current&&detail.id===selectedRun.current)setRun(detail);
    }catch(e){if(request===runRequest.current)alertError(e)}
   }
  }catch(e){alertError(e)}finally{polling=false}},1500);const stop=()=>clearInterval(timer);window.addEventListener('pagehide',stop);return()=>{window.removeEventListener('pagehide',stop);stop()}},[ready]);
 useEffect(()=>{if(!run?.id)return;setEvents([]);let after=0,disposed=false;let source:EventSource|undefined;
  const stop=()=>{disposed=true;source?.close()};
  const eventError=(e:Any)=>{if(!disposed&&selectedRun.current===run.id)alertError(e)};
  window.addEventListener('pagehide',stop);
  async function load(){const old=await api('/runs/'+run.id+'/events');if(disposed)return;setEvents(old);after=old.at(-1)?.seq||0;if(terminal.includes(run.state))return;
   source=new EventSource('/api/v1/runs/'+run.id+'/events?stream=true&after_seq='+after);source.onmessage=e=>{const x=JSON.parse(e.data);setEvents(prev=>prev.some(v=>v.seq===x.seq)?prev:[...prev,x]);if(x.type==='status'&&terminal.includes(x.data.state)){source?.close();api('/runs/'+run.id).then(r=>{if(!disposed&&selectedRun.current===r.id)setRun(r)}).catch(eventError)}};
   source.onerror=()=>{source?.close();if(disposed)return;api('/runs/'+run.id+'/events').then(x=>{if(!disposed)setEvents(x)}).catch(eventError)};
  }load().catch(eventError);return()=>{window.removeEventListener('pagehide',stop);stop()}
 },[run?.id]);
 async function refreshLibrary(){
  const [entries,trash,lessons,list,history]=await Promise.all([api('/projects'),api('/project-trash'),api('/learning'),api('/datasets'),api('/runs')]);
  setProjects(entries);setTrashed(trash);setProgress(lessons);setDatasets(list);setJobs(history)
  if(selectedRun.current&&!history.some((job:Any)=>job.id===selectedRun.current)){
    changeRun(null)
  }
 }
 function copyName(name:string){
  const suffix=language==='vi'?' (bản sao)':' (copy)';
  return Array.from(name).slice(0,120-suffix.length).join('').trimEnd()+suffix
 }
 function addAndOpen(entry:SavedProject){
  setProjects(previous=>[entry,...previous.filter(p=>p.id!==entry.id)]);
  open(entry)
 }
 function finishCopy(entry:SavedProject,unchanged:boolean){
  if(unchanged)return addAndOpen(entry);
  setProjects(previous=>[entry,...previous.filter(p=>p.id!==entry.id)]);
  setNotice(langTxt('Đã tạo bản sao. Các chỉnh sửa mới hơn vẫn ở bản nháp đang mở.','Copy created. Your newer edits are still in the open draft.'));
 }
 async function saveBeforeOpening(){
  const leaving=draftRef.current;
  const current=await save();
  if(draftRef.current!==leaving)throw Error(langTxt('Bản nháp vừa thay đổi. Hãy thử lại.','Draft changed. Please try again.'));
  return current;
 }
 function duplicate(entry:SavedProject){
  return act(async()=>{
   const saved=await saveBeforeOpening();
   const leaving=draftRef.current;
   const source=saved?.id===entry.id?saved:entry;
   const copy=await api('/projects/'+source.id+'/clone',{name:copyName(source.project.name)});
   finishCopy(copy,draftRef.current===leaving)
  })
 }
 function showHistory(entry:SavedProject){
  return act(async()=>{
   const current=await saveBeforeOpening();
   setHistorySource(current?.id===entry.id?current:entry)
  })
 }
 function recoverDraft(asCopy:boolean){
  return act(async()=>{
   const draft=draftRef.current;
   const source=recordRef.current;
   // The editor is still live while the request is in flight. A response
   // only covers the draft that was submitted, even after a confirmed discard.
   const unchanged=()=>draftRef.current===draft&&recordRef.current===source;
   const keepEdits=()=>setNotice(langTxt('Bản nháp vừa thay đổi nên chưa tải lại dự án.','The draft changed, so the project was not reloaded.'));
   if(asCopy){
    const entry=await api('/projects',{...draft,name:copyName(draft.name)});
    finishCopy(entry,unchanged());
    await refreshLibrary();
    return;
   }
   try{
    const entry=await api('/projects/'+source.id);
    if(!unchanged())return keepEdits();
    addAndOpen(entry);
   }catch(e){
    if(e instanceof WorkspaceError&&e.status===404){
     if(!unchanged())return keepEdits();
     setConflict(false);setSaveFailed(false);setDirty(false);
     recordRef.current=null;draftRef.current=null;setRecord(null);setDraft(null);
     await refreshLibrary();
     navigate('home');
     setNotice(langTxt('Dự án gốc đã nằm trong thùng rác. Bạn có thể khôi phục từ Thùng rác ở trang Dự án.','The original project is in Trash. You can restore it from Trash on My projects.'));
     return;
    }
    throw e;
   }
   await refreshLibrary();
  })
 }
 async function create(name:string){await act(async()=>{if(record)await save();const r=await api('/projects',{...templates[name],name:t(templates[name].name)});setProjects(p=>[r,...p]);open(r)})}
 async function select(id:string,targetLab?:number,targetRunId?:string){
  if(busy)return;
  // Opening another record clears the tab's recovery slot. Resolve unsaved edits first.
  if(conflict||(dirty&&splitInvalid)){
   navigate('studio');
   if(splitInvalid){
    setLab(0);
    setError(langTxt('Chưa đổi dự án. Chỉnh tổng tỷ lệ chia tập về 100% rồi thử lại.','Project unchanged. Set the split total to 100% and try again.'));
   }
   return;
  }
  return act(async()=>{
   const leaving=draftRef.current;
   if(record)await save();
   const loaded=await api('/projects/'+id);
   // Inputs can still change while the save or fetch is in flight.
   if(draftRef.current!==leaving)throw Error(langTxt('Bản nháp vừa thay đổi. Hãy thử mở dự án lại.','Draft changed. Try opening the project again.'));
   const activeTrain=jobs.find(j=>j.kind==='train'&&j.project_id===id&&!terminal.includes(j.state));
   const stored=readStepStore('neurostudio-project-step:'+workspaceScope+':'+id);
   const remembered=projectLabsRef.current[id]??(typeof stored?.lab==='number'?stored.lab:0);
   const nextLab=targetLab!==undefined?targetLab:activeTrain?2:remembered;
   open(loaded,nextLab);
   const recentId=targetRunId||activeTrain?.id||jobs.find(j=>j.kind==='train'&&j.project_id===id)?.id;
   if(recentId)await selectExperiment(recentId);
   return loaded;
  })
 }
 function validTrainInputs(){const invalid=document.querySelector<HTMLInputElement>('main input:invalid,[aria-invalid="true"]');if(invalid){if('reportValidity' in invalid)invalid.reportValidity();setError(t('Kiểm tra giá trị tham số đang nhập trước khi chạy.'));return false}return true}
 async function train(resume?:string){if(trainSubmitting.current||!validTrainInputs())return;trainSubmitting.current=true;try{await act(async()=>{const saved=await save();const sig=`${saved.id}:${saved.revision}:${resume||''}`;const key=pendingTrainKey.current?.sig===sig?pendingTrainKey.current.key:crypto.randomUUID();pendingTrainKey.current={sig,key};const j=await api('/runs',{project_id:saved.id,revision:saved.revision,idempotency_key:key,...(resume?{resume_from:resume}:{})});pendingTrainKey.current=null;changeRun(j);setJobs(prev=>[j,...prev.filter(x=>x.id!==j.id)]);setLab(2)})}finally{trainSubmitting.current=false}}
 const retryKeys=useRef(new Map<string,string>());
 const retryView=useRef(0);
 useEffect(()=>{retryView.current++},[page,lab]);
 async function retryRunJob(job:Any){
  if(!job?.project_id||busy||trainSubmitting.current)return;
  const fromStudio=pageRef.current==='studio';
  if(fromStudio&&(lab!==2||selectedRun.current!==job.id||recordRef.current?.id!==job.project_id||!validTrainInputs()))return;
  if(conflict||splitInvalid||dirty||saving){
   navigate('studio');
   setError(langTxt('Hãy lưu hoặc xử lý bản nháp trước khi chạy lại.','Save or resolve the open draft before retrying.'));
   return;
  }
  trainSubmitting.current=true;
  try{
   await act(async()=>{
    const leaving=draftRef.current;
    const visit=retryView.current;
    const selection=runRequest.current;
    const current=()=>visit===retryView.current&&draftRef.current===leaving&&
     (fromStudio?pageRef.current==='studio'&&runRequest.current===selection&&selectedRun.current===job.id:pageRef.current==='monitor');
    let target;
    try{
     target=await api('/projects/'+job.project_id);
    }catch(e){
     if(!current())return;
     if(e instanceof WorkspaceError&&e.status===404)
      throw Error(langTxt('Không tìm thấy dự án gốc. Khôi phục từ Thùng rác ở Dự án của tôi rồi thử lại.','Original project missing. Restore it from Trash in My projects and retry.'));
     throw Error(langTxt('Chưa đọc được dự án gốc. Kiểm tra kết nối rồi thử lại.','Could not load the original project. Check your connection and retry.'));
    }
    if(target.id!==job.project_id||!current())return;
    const {id,revision,project}=target;
    // Studio has the full run snapshot. Task manager supplies a summary.
    const previousRevision=job.spec?.project_revision??job.project_revision;
    if(revision!==previousRevision){
     const modelName=(p:Any)=>p?.backend==='torch'?'PyTorch':p?.graphs?.find((g:Any)=>g.kind==='model')?.nodes[0]?.type;
     const previous='v'+(previousRevision??'?')+' · '+(job.spec?.dataset?.id??job.dataset_id??'?')+' · '+(modelName(job.spec?.project)??job.model_type??'?');
     const latest='v'+revision+' · '+project.data.dataset_id+' · '+modelName(project);
     const message=langTxt('Phiên bản đã thay đổi. Chạy bản hiện tại? Hủy để xem lại.','Revision changed. Run the current revision? Cancel to review.');
     if(!window.confirm(project.name+'\n'+previous+' → '+latest+'\n'+message))return;
    }
    // A lost response can be retried even after visiting a different project.
    const signature=job.id+':'+id+':'+revision;
    const key=retryKeys.current.get(signature)??crypto.randomUUID();
    retryKeys.current.set(signature,key);
    const submitted=await api('/runs',{project_id:id,revision,idempotency_key:key});
    retryKeys.current.delete(signature);
    setJobs(prev=>[submitted,...prev.filter(x=>x.id!==submitted.id)]);
    if(current()){
     open(target,2);
     changeRun(submitted);
    }
   })
  }finally{trainSubmitting.current=false}
 }
 // All run pickers share one selection. A late read, even after A → B → A,
 // must not replace a newer choice or re-enable actions for the wrong model.
 function changeRun(detail:Any, pending=''){
  runRequest.current++;
  comparisonRequest.current++;
  selectedRun.current=detail?.id??null;
  setLoadingRun(pending);setRun(detail);
  const next=detail?.id??pending;
  setLoadingComparison('');
  setCompare((previous:Any)=>next&&previous?.id!==next?previous:null);
  setEvents([]);setCell(null);setFilter('');setExplanation(null);setFeatureMaps(null);
 }
 async function selectExperiment(id:string){
  changeRun(null,id);
  if(!id)return;
  const request=runRequest.current;
  try{
   const detail=await api('/runs/'+id);
   if(request===runRequest.current)changeRun(detail);
  }catch(e){
   if(request===runRequest.current){changeRun(null);alertError(e)}
  }
 }
 async function selectComparison(id:string){
  const request=++comparisonRequest.current;
  setCompare(null);setLoadingComparison(id);
  if(!id)return;
  try{
   const detail=await api('/runs/'+id);
   if(request===comparisonRequest.current&&detail.id!==selectedRun.current)setCompare(detail);
  }catch(e){
   if(request===comparisonRequest.current)alertError(e);
  }finally{
   if(request===comparisonRequest.current)setLoadingComparison('');
  }
 }
 function copyExperiment(source:Any){
  return act(async()=>{
   const leaving=draftRef.current;
   const version=await api('/projects/'+source.project_id+'/versions/'+source.spec.project_revision);
   const checked=await api('/datasets/'+version.project.data.dataset_id+'/verify');
   if(checked.hash!==source.manifest?.dataset_hash)throw Error(langTxt('Dữ liệu đã thay đổi hoặc chưa xác minh được.','Dataset changed or could not be verified.'));
   if(leaving!==draftRef.current||source.id!==selectedRun.current)return;
   const created=await api('/projects',{...version.project,name:copyName(version.project.name)});
   if(leaving===draftRef.current&&source.id===selectedRun.current)addAndOpen(created);
   else setProjects(prev=>[created,...prev]);
  })
 }
 async function inspectDataset(){await act(async()=>{setProfile(null);await api('/datasets/'+draft.data.dataset_id+'/profile',{target:draft.data.target})})}
 function buildImportedProject(image:boolean,task:'classification'|'regression',data:Any,preview:Any,preferredTarget?:string){
  const sourceTemplates=templatesRef.current;
  const project=clone(sourceTemplates[image?'cifar10':task==='regression'?'regression':'iris']);
  project.name=image?t('Phân loại ảnh của tôi'):task==='regression'?langTxt('Hồi quy dữ liệu của tôi','My regression project'):t('Phân loại dữ liệu của tôi');
  project.data.dataset_id=data.id;
  project.data.features=[];
  if(preferredTarget&&(!preview?.columns||preview.columns.some((c:Any)=>c.name===preferredTarget))){
   project.data.target=preferredTarget;
  }else if(preview?.kind==='tabular'&&preview.columns?.length&&!preview.columns.some((c:Any)=>c.name===project.data.target)){
   project.data.target=preview.columns.at(-1).name;
  }
  if(project.task!=='regression'&&preview?.classes>1){
   project.classes=preview.classes;
   if(project.backend==='torch'){
    const model=project.graphs.find((g:Any)=>g.kind==='model');
    const head=[...model.nodes].reverse().find((n:Any)=>n.type==='Linear');
    if(head)head.params.out_features=project.classes;
   }
  }
  return project;
 }
 function prepareImportIntent(image:boolean,task:'classification'|'regression'='classification',target?:string):PendingImport{
  if(pageRef.current!=='home'&&draftRef.current&&recordRef.current){
   if((effectiveInputMode(draftRef.current)==='image')!==image)throw Error(t('Chọn CSV cho dự án bảng hoặc chuỗi 1D, ZIP/thư mục ảnh cho dự án ảnh PyTorch.'));
   return {mode:'attach',projectId:recordRef.current.id,image};
  }
  return {mode:'create',image,task,target,activeProjectIdAtStart:recordRef.current?.id??null};
 }
 async function runImportSubmission(intent:PendingImport,submit:()=>Promise<Any>,noticeText:string){
  if(importSubmitting.current)return;
  importSubmitting.current=true;setError('');setNotice('');setBusy(true);
  try{
   const context={page:navigation.current,draft:draftRef.current};
   const j=await submit();
   importContext.current.set(j.id,context);
   seen.current.delete(j.id);
   pendingImports.current[j.id]=intent;
   if(intent.mode==='create'){activeHomeImport.current=j.id;setImporting(true)}
   setNotice(noticeText);
   setJobs(p=>[j,...p.filter((x:Any)=>x.id!==j.id)]);
  }catch(e){
   setNotice('');
   setError(importErrorMessage(e));
  }finally{
   importSubmitting.current=false;setBusy(false);
  }
 }
 async function upload(file?:File){
  if(!file)return;
  try{
   const intent=prepareImportIntent(file.name.toLowerCase().endsWith('.zip'));
   const form=new FormData();form.append('file',file);
   await runImportSubmission(intent,()=>api('/datasets/import',form),t('Đang nhập và kiểm tra dữ liệu…'));
  }catch(e){setNotice('');setError(importErrorMessage(e))}
 }
 async function uploadFolder(files:File[]){
  if(!files.length)return;
  try{
   const intent=prepareImportIntent(true);
   const data=new FormData();for(const f of files)data.append('files',f,f.webkitRelativePath||f.name);
   await runImportSubmission(intent,()=>api('/datasets/folder',data),t('Đang nhập và kiểm tra thư mục ảnh…'));
  }catch(e){setNotice('');setError(importErrorMessage(e))}
 }
 async function uploadSplits(data:FormData,image:boolean,task:string){
  try{
   const normalizedTask=task==='regression'?'regression':'classification';
   const intent=prepareImportIntent(image,normalizedTask,String(data.get('target')||'target'));
   await runImportSubmission(intent,()=>api('/datasets/import-splits',data),t('Đang nhập và kiểm tra dữ liệu…'));
  }catch(e){setNotice('');setError(importErrorMessage(e))}
 }
 function chooseDataset(id:string){edit(p=>{p.data.dataset_id=id;p.data.features=[]});setProfile(null);setError('')}

 async function deleteProject(){if(!deleteTarget)return;await act(async()=>{
  const id=deleteTarget.id;let current=deleteTarget;if(recordRef.current?.id===id)current=await save();
  await api('/projects/'+id,{revision:current.revision},'DELETE');setProjects(prev=>prev.filter(p=>p.id!==id));
  if(recordRef.current?.id===id){recordRef.current=null;draftRef.current=null;changeRun(null);setRecord(null);setDraft(null);setDirty(false);setPage('home')}
  setDeleteTarget(null);setTrashed(await api('/project-trash'));setNotice(t('Đã chuyển dự án vào thùng rác. Có thể khôi phục ở trang Dự án.'));
 })}
 async function restoreProject(id:string){await act(async()=>{const restored=await api('/project-trash/'+id+'/restore',{});setProjects(p=>[restored,...p]);setTrashed(await api('/project-trash'));setNotice(t('Đã khôi phục dự án.'));})}
 function downloadJson(name:string,value:Any){const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url)}
 const trainJobs=jobs.filter(j=>j.kind==='train'&&j.project_id===record?.id);
 const metrics=events.filter(e=>e.type==='metric').map(e=>e.data);
 const active=run&&!terminal.includes(run.state);
 const evaluating=jobs.some(j=>j.kind==='evaluate'&&j.parent_id===run?.id&&!terminal.includes(j.state));
 const selectedDataset=datasets.find(d=>d.id===draft?.data.dataset_id);
 const inputMode=draft?effectiveInputMode(draft):'tabular';
 const tabularProject=!draft?true:draft.backend==='sklearn'||inputMode!=='image';
 const compatibleDataset=(d:Any)=>!tabularProject?['images','cifar10'].includes(d.kind):['iris','csv','diabetes'].includes(d.kind)&&(!d.task||d.task===draft?.task);
 const visibleSplit=selectedDataset?.split_counts?Object.fromEntries(Object.entries(selectedDataset.split_counts).map(([k,v])=>[k,Number(v)/(Object.values(selectedDataset.split_counts) as number[]).reduce((a,b)=>a+b,0)])):draft?.data;
 const suggestedDataset=!tabularProject?'cifar10':draft?.task==='regression'?'diabetes':'iris';
 const runTask=run?.spec?.project?.task||draft?.task;
 const runBackend=run?.spec?.project?.backend||draft?.backend;
 const modalityMismatch=!!draft&&!!selectedDataset&&!compatibleDataset(selectedDataset);
 const gpuOptions=doctor?.engine_python===system?.engine_python&&doctor?.cuda_available?Array.from({length:doctor.cuda_device_count||0},(_,i)=>i):[];
 const txt=(vi:string,en:string)=>language==='vi'?vi:en;
 const storageWarning=draftScopeKey&&draftUnavailable
  ?txt('Trình duyệt không giữ được bản nháp. Lưu hoặc tải JSON trước khi rời trang.','Draft storage unavailable. Save or download JSON before leaving.')
  :null;
 const downloadDraft=draftScopeKey&&dirty&&
  <button className="text-btn" onClick={()=>downloadJson('LAILA-draft.json',draft)}>
   <Download size={16}/>{txt('Tải JSON','Download JSON')}
  </button>;
 function navigate(next:string){if(next!==pageRef.current)navigation.current++;setNotice('');setError('');pageRef.current=next;setPage(next)}
 const nav={user,labs,page,lab,navigate,setLab,count:projects.length,disabled:!draft||busy};
 const tabularOnly=system?.worker_mode==='docker-cpu';
 const workerOffline=tabularOnly&&!system.engine_ready;
 const device=workerOffline?txt('CPU tạm dừng','CPU offline'):tabularOnly?'Docker · CPU':doctor&&doctor.engine_python===system?.engine_python?doctor.device:system?.engine_ready?'CPU · ML':txt('Môi trường','Environment');
 if(!ready)return <div className="loading"><Leaf size={42}/><h2>Neuro Studio</h2><p>{error||t('Đang mở không gian làm việc…')}</p>
   {error&&<button className="primary" onClick={()=>setRetry(value=>value+1)}>{txt('Thử lại','Try again')}</button>}</div>;
 return <AccountMode.Provider value={!!user}><div className={'app '+(advanced?'advanced-mode':'guided-mode')}>
  <a className="skip-link" href="#main-content">{txt('Chuyển đến nội dung chính','Skip to main content')}</a>
  <WorkspaceNav {...nav}/>
  {draftScopeKey&&<LocalDraftRecovery key={draftScopeKey} storageKey={draftScopeKey} projects={projects} api={api}
    open={addAndOpen} copyName={copyName} download={downloadJson}/>}
  {historySource&&<VersionHistory source={historySource} api={api} datasets={datasets} close={()=>setHistorySource(null)}
    download={downloadJson} restored={entry=>{
     setHistorySource(null);addAndOpen(entry);
     const recent=jobs.find(j=>j.kind==='train'&&j.project_id===entry.id);
     if(recent)void selectExperiment(recent.id)
     setNotice(txt('Đã khôi phục thành phiên bản mới','Restored as a new version')+' · v'+entry.revision)
    }}/>}
  {deleteTarget&&<TrashProject name={deleteTarget.project.name} busy={busy} error={error}
    remove={deleteProject} close={()=>{setDeleteTarget(null);setError('')}}/>}
  {renaming&&draft&&<RenameProject initialName={draft.name}
    close={()=>setRenaming(false)} apply={name=>{edit(project=>{project.name=name});setRenaming(false)}}/>}
  <main id="main-content" tabIndex={-1}>
   <WorkspaceHeader prefs={props} nav={nav} name={draft?.name} device={device}/>
   {draftScopeKey&&dirty&&!conflict&&(saveFailed||draftUnavailable)&&<div className="banner warning save-conflict local-draft" role="alert">
    <span>{error&&saveFailed&&<>{error} </>}{storageWarning??txt('Bản nháp chỉ còn trong tab này. Thử lưu lại hoặc tải JSON trước khi đóng tab.','This draft is only in this tab. Retry saving or download JSON before closing.')}</span>
    <button className="secondary" disabled={busy||saving} onClick={()=>act(save)}>{txt('Thử lưu lại','Retry save')}</button>
    {downloadDraft}
   </div>}
   {conflict&&<div className="banner warning save-conflict" role="alert">
    <span>{txt('Chưa thể lưu bản nháp. Dự án gốc đã thay đổi hoặc đã được chuyển vào thùng rác. Lưu bản sao hoặc tải lại bản mới trước khi đổi dự án.','Draft not saved. The original project changed or was moved to trash. Save a copy or reload the latest version before switching projects.')}
     {storageWarning&&<><br/>{storageWarning}</>}
    </span>
    <button className="secondary" disabled={busy} onClick={()=>recoverDraft(true)}>{txt('Lưu thành bản sao','Save as a copy')}</button>
    {downloadDraft}
    <button className="text-btn" disabled={busy} onClick={()=>{if(window.confirm(txt('Bỏ bản nháp và mở bản mới nhất?','Discard draft and open the latest version?')))recoverDraft(false)}}>{txt('Tải lại bản mới','Reload latest')}</button>
   </div>}
   {user&&page==='account'&&<AccountSettings {...props} user={user} save={save} reload={refreshLibrary} onOpenPrivacy={()=>navigate('privacy')}/>}
   {user&&page==='setup'&&<Environment system={system}/>}
   {error&&!deleteTarget&&!conflict&&!(draftScopeKey&&dirty&&saveFailed)&&<div className="banner error" role="alert"><AlertCircle size={18}/><span>{error}</span><button onClick={()=>setError('')} aria-label={t("Đóng lỗi")}><X size={16}/></button></div>}
   {pausedImports.map(id=><div key={id} role="alert" className="banner warning">
    <span>{txt('Đã nhập nhưng chưa đọc được kết quả. Không cần gửi lại tệp.','Import complete but the result is unavailable. No need to upload again.')} {id.slice(0,8)}</span>
    <button className="secondary" onClick={()=>{
     importReads.current.delete(id);seen.current.delete(id);
     setPausedImports(ids=>ids.filter(v=>v!==id));
     setNotice(txt('Đang đọc lại kết quả…','Retrieving import result…'));
    }}>{txt('Lấy lại kết quả','Retrieve result')}</button>
   </div>)}
   {notice&&<div className="banner notice" role="status"><Check size={17}/><span>{notice}</span><button onClick={()=>setNotice('')} aria-label={t("Đóng thông báo")}><X size={16}/></button></div>}
   {!user&&system&&(!system.engine_ready||(draft?.backend==='torch'&&!system.engine_torch))&&<div className="banner warning"><Cpu size={18}/><span>{t("Một bước trước khi bắt đầu: chuẩn bị môi trường Python để train model. API và giao diện đã sẵn sàng.")}</span><button className="primary" disabled={system.setup?.state==='RUNNING'} onClick={()=>{setPage('setup');act(()=>api('/system/setup',{profile:draft?.backend==='torch'?'auto':'tabular'}))}}>{draft?.backend==='torch'?t('Cài PyTorch tự động'):t('Cài ML nhẹ · Iris / CSV')}</button></div>}
   {!user&&page==='studio'&&draft?.backend==='torch'&&hardware?.gpus?.length>0&&system?.torch_version?.includes('+cpu')&&<div className="banner warning"><Cpu size={18}/><span>{t("Máy có")} {hardware.gpus.length} {t("GPU NVIDIA, nhưng engine đang dùng PyTorch CPU.")}</span><button className="secondary" onClick={()=>setPage('setup')}>{t("Thiết lập GPU")}</button></div>}
   {workerOffline&&['home','studio','monitor','setup'].includes(page)&&
    <div className="banner warning worker-offline" role="status">
     <Cpu size={18} aria-hidden="true"/>
     <span>{txt('Dịch vụ CPU tạm dừng. Bạn vẫn có thể xem và lưu dự án. Các nút chạy sẽ tự bật lại khi kết nối được khôi phục.','CPU service offline. You can still view and save projects. Run controls will return when the connection is restored.')}</span>
    </div>}
   {user&&!workerOffline&&page==='studio'&&draft&&(!system.engine_ready||(draft.backend==='torch'&&!system.engine_torch))&&
    <div className="banner warning"><Cpu size={18}/><span>{txt('Máy chủ chưa có công cụ cần thiết cho dự án này.','This project needs an engine that is not installed.')}</span>
     <button className="secondary" onClick={()=>setPage('setup')}>{txt('Xem môi trường','View environment')}</button>
    </div>}
   {(page==='home'||(!draft&&page==='studio'))?<div className="content home">
    <div className="eyebrow">NEURO STUDIO</div>
    <h1>{txt('Dự án học máy của bạn','Your machine learning projects')}</h1>
    <p className="subtitle">{projects.length?txt('Tiếp tục một dự án hoặc bắt đầu từ mẫu mới.','Continue a project or start with a new template.'):txt('Chọn dự án mẫu đầu tiên hoặc nhập dữ liệu của bạn.','Choose your first template or import your own data.')}</p>
    {!projects.length&&<section className="card onboarding-guide" aria-label={txt('Hướng dẫn bắt đầu nhanh','Quick start guide')}>
     <div className="section-head">
      <h2>{txt('Bắt đầu nhanh trong 3 bước','Quick start in 3 steps')}</h2>
      <button className="text-btn" onClick={()=>navigate('guide')}><BookOpen size={15}/>{txt('Xem hướng dẫn chi tiết','Open user guide')}</button>
     </div>
     <ol>
      <li>{txt('Chọn mẫu Iris (phân loại), Diabetes (hồi quy) hoặc nhập tệp CSV của bạn ở bên dưới.','Pick Iris (classification), Diabetes (regression), or import your own CSV below.')}</li>
      <li>{txt('Kiểm tra cột nhãn, đặc trưng, cách chia tập và cấu hình mô hình trong Studio.','Inspect target, features, split ratios and model blocks in Studio.')}</li>
      <li>{txt('Huấn luyện, so sánh nhiều cấu hình trên validation, dự đoán mẫu mới và xuất dự án Python độc lập.','Train, compare configurations on validation, predict new samples and export standalone Python.')}</li>
     </ol>
    </section>}
    {user&&!workerOffline&&!system.engine_ready&&<div className="banner warning">
     <Cpu size={18}/><span>{txt('Bạn có thể tạo dự án ngay. Cần cài thêm thư viện trước khi huấn luyện.','You can create projects now. Training needs an engine installed on the server.')}</span>
     <button className="secondary" onClick={()=>navigate('setup')}>{txt('Xem môi trường','View environment')}</button>
    </div>}
    <DatasetLibrary api={api} datasets={datasets} projects={projects} jobs={jobs} disabled={busy||dirty||saving||conflict}
      accountMode={!!user} tabularOnly={tabularOnly} offline={workerOffline}
      explore={(id,target)=>{setExplorationStart({id,target});navigate('exploration')}}
      create={(data,preview,target,task)=>act(async()=>{
       const leaving=draftRef.current;
       await api('/datasets/'+data.id+'/verify');
       if(leaving!==draftRef.current||pageRef.current!=='home')return;
       const config=buildImportedProject(false,task==='regression'?'regression':'classification',data,preview,target);
       config.name=Array.from(String(data.name)).slice(0,120).join('');
       const saved=await api('/projects',config);
       if(leaving!==draftRef.current||pageRef.current!=='home'){setProjects(prev=>[saved,...prev]);return}
       addAndOpen(saved);setProfile(preview)
      })}/>
    <ProjectLibrary projects={projects} trash={trashed} busy={busy} select={select}
      remove={confirmDelete} restore={restoreProject} duplicate={duplicate} history={showHistory}
      importProject={()=>projectImport.current?.click()} />
    <DemoGallery tabularOnly={tabularOnly} onCreate={create} busy={busy}/>
    <section className="card custom-import"><div><h2>{t("Dùng dữ liệu của bạn")}</h2><p>{tabularOnly?txt('Tải tệp CSV lên không gian làm việc của bạn.','Upload a CSV file to your workspace.'):user?txt('Tải CSV hoặc bộ ảnh lên máy chủ vào không gian làm việc của tài khoản.','Upload a CSV or image dataset to your workspace on the server.'):t('Tạo dự án từ CSV hoặc bộ ảnh. Dữ liệu được nhập vào workspace và chỉ xử lý trên máy này.')}</p></div><div className="row"><button className="primary" disabled={busy||importing||workerOffline} onClick={()=>{if(importRef.current){importRef.current.accept='.csv';importRef.current.click()}}}><Upload size={16}/>{t("Nhập CSV")}</button>{!tabularOnly&&<><button className="secondary" disabled={busy||importing} onClick={()=>{if(importRef.current){importRef.current.accept='.zip';importRef.current.click()}}}>{t("Nhập ZIP ảnh")}</button><button className="secondary" disabled={busy||importing} onClick={()=>folderRef.current?.click()}><FolderOpen size={16}/>{t("Chọn thư mục ảnh")}</button></>}</div></section></div>:null}
   {page==='home'&&<div className="content"><SplitImport offline={workerOffline} disabled={busy||importing} tabularOnly={tabularOnly} onSubmit={uploadSplits}/></div>}
   {page==='about'&&<AboutUs/>}{page==='privacy'&&<PrivacyPage onNavigate={navigate} isAccount={!!user}/>}{page==='guide'&&<UserGuide onNavigate={navigate} api={api}/>} {page==='monitor'&&<TaskManager queue={system?.queue} queuePosition={system?.queue_position} compute={system?.compute} api={api} jobs={jobs} onError={alertError} onOpenRun={job=>job.project_id&&select(job.project_id,2,job.id)} onRetryRun={retryRunJob}/>}
   {tabularOnly&&page==='tasks'&&<section className="content">
    <h1>{txt('Máy chủ chỉ hỗ trợ dữ liệu bảng','This server runs tabular projects only')}</h1>
    <p className="subtitle">{txt('Chọn mẫu Iris, Diabetes hoặc nhập CSV để huấn luyện bằng CPU.','Choose Iris, Diabetes or a CSV file to train on CPU.')}</p>
    <button className="primary" onClick={()=>navigate('home')}>{txt('Về dự án của tôi','My projects')}</button>
   </section>}
   {page==='exploration'&&<ExplorationStudio tabularOnly={tabularOnly} offline={workerOffline} initial={explorationStart} api={api} datasets={datasets} jobs={jobs} onError={alertError} onSetup={user?undefined:()=>setPage('setup')}/>}
   {!tabularOnly&&page==='tasks'&&<TaskStudio key={taskPreset} initialTask={taskPreset} api={api} jobs={jobs} onError={alertError} onSetup={()=>setPage('setup')}/>}
   {page==='studio'&&draft&&<>
    <div className="project-bar"><ProjectSwitcher projects={projects} value={record.id} onChange={select} disabled={busy||saving}/><button className="icon-btn" aria-label={t("Đổi tên dự án")} disabled={busy} onClick={()=>setRenaming(true)}><Settings2 size={14}/></button><button className="icon-btn" aria-label={txt('Lịch sử phiên bản','Version history')} title={txt('Lịch sử phiên bản','Version history')} disabled={busy} onClick={()=>showHistory(record)}><History size={17}/></button><button className="icon-btn danger" aria-label={t("Xóa dự án hiện tại")} disabled={busy} onClick={()=>confirmDelete(record)}><Trash2 size={15}/></button><span className="saved" role="status">{conflict?<><AlertCircle size={13}/>{txt('Xung đột','Conflict')}</>:saveFailed?<><AlertCircle size={13}/>{txt('Lỗi lưu','Save error')}</>:saving?<><LoaderCircle size={13} className="spin"/>{t("Đang lưu")}</>:dirty?<><Save size={13}/>{t("Chưa lưu")}</>:<><Check size={13}/>{t("Đã lưu")}</>}</span><div className="grow"/><button className={'mode '+(!advanced?'active':'')} onClick={()=>setAdvanced(false)}>{txt('Cơ bản','Guided')}</button><button className={'mode '+(advanced?'active':'')} onClick={()=>setAdvanced(true)}>{txt('Nâng cao','Advanced')}</button><button className={'learning-toggle '+(learning?'on':'')} aria-label={txt('Gợi ý học tập','Learning hints')} title={txt('Gợi ý học tập','Learning hints')} onClick={()=>setLearning(!learning)}><BookOpen size={15}/>{txt('Gợi ý','Hints')}</button></div>
    <div className="content studio"><div className="page-heading"><div><div className="eyebrow">{txt('BƯỚC','STEP')} 0{lab+1} / 05 · {labs[lab].en.toUpperCase()}</div><h1>{txt([t('Dữ liệu'),t('Kiến trúc mô hình'),t('Huấn luyện mô hình'),t('Đánh giá kết quả'),t('Xuất mô hình & mã nguồn')][lab],['Understand your data','Shape your architecture','Let your model learn','Understand your results','Take your model further'][lab])}</h1><p className="subtitle">{[t('Mọi mô hình tốt đều bắt đầu từ việc hiểu dữ liệu.'),t('Kết nối các khối. Quan sát shape. Xây dựng từng lớp một.'),t('Theo dõi quá trình học bằng những con số và biểu đồ thực tế.'),t('Khám phá kết quả, các nhầm lẫn và điều cần cải thiện.'),t('Code Python độc lập, đầy đủ preprocessing và model của bạn.')][lab]}</p></div>{lab===2?<button className="primary" disabled={busy||!system?.engine_ready||modalityMismatch||!selectedDataset||!validation?.ok||active||(draft.backend==='torch'&&!system?.engine_torch)} onClick={()=>train()}><Play size={15}/>{txt('Bắt đầu huấn luyện','Start training')}</button>:lab===4?<button className="secondary" onClick={()=>navigate('home')}><FolderOpen size={16}/>{txt('Về dự án','Back to projects')}</button>:<button className="secondary" onClick={()=>setLab(lab+1)}>{t("Bước tiếp theo")} <ArrowRight size={16}/></button>}</div>
    {!selectedDataset&&!modalityMismatch&&<div className="banner warning"><Database size={18}/><span>{t("Dataset chưa sẵn sàng. Tải dữ liệu mẫu hoặc nhập dữ liệu của bạn trước khi huấn luyện.")}</span><button className="secondary" onClick={()=>setLab(0)}>{t("Mở Dữ liệu")}</button></div>}
    {modalityMismatch&&<div className="banner warning" role="alert"><AlertCircle size={18}/><span>{t("Dự án")} {!tabularProject?t('ảnh PyTorch'):t('dữ liệu bảng')} {t("đang chọn dataset")} {selectedDataset.name} {t("không tương thích. Chọn lại dữ liệu; kiến trúc được giữ nguyên.")}</span><button className="secondary" onClick={()=>{chooseDataset(suggestedDataset);setLab(0)}}>{t("Chọn")} {suggestedDataset==='cifar10'?'CIFAR-10':suggestedDataset==='diabetes'?'Diabetes':'Iris'}</button></div>}
    {learning&&<div className="learn-strip"><BookOpen size={21}/><div><strong>{t("Góc học tập ·")} {labs[lab].en}</strong><p>{[t('Train là để học, validation để chọn cấu hình, test chỉ để đánh giá cuối cùng. Không fit scaler trên toàn bộ dữ liệu.'),t('B là số mẫu trong một batch. Conv2D dùng [B,C,H,W]; Linear biến đổi chiều cuối. Shape được kiểm tra bằng Python trước khi chạy.'),t('Loss đo sai lệch; optimizer cập nhật trọng số. Nếu train tốt dần nhưng validation xấu đi, có thể model đang overfit.'),t('Accuracy là tỷ lệ đúng; macro-F1 đánh giá đều các lớp, hữu ích khi lớp mất cân bằng. Confidence chưa chắc là xác suất đã hiệu chỉnh.'),t('Export giữ preprocessing đã fit và label map. Chỉ weights là chưa đủ để tái tạo một dự đoán.')][lab]}</p></div><button className="icon-btn" onClick={()=>setLearning(false)} aria-label={t("Đóng giải thích")}><X size={16}/></button></div>}
    {lab===0&&<>{tabularProject&&!selectedDataset&&<DatasetReconnect api={api} draft={draft} datasets={datasets} disabled={busy||importing} offline={workerOffline} onUploadCsv={()=>{if(importRef.current){importRef.current.accept='.csv';importRef.current.click()}}} onAttach={(data,preview,target,features)=>{edit(p=>{p.data.dataset_id=data.id;p.data.target=target;p.data.features=features;if(p.task!=='regression'&&preview?.classes>1){p.classes=preview.classes;if(p.backend==='torch'){const model=p.graphs.find((g:Any)=>g.kind==='model');const head=[...model.nodes].reverse().find((n:Any)=>n.type==='Linear');if(head)head.params.out_features=p.classes}}});setProfile(preview);setError('');setNotice(txt(`Đã gắn "${data.name}" vào dự án.`,`Reconnected "${data.name}" to the project.`))}}/>}{draft.backend==='sklearn'&&<section className="card"><label>{t("Loại bài toán")}<select aria-label={t("Loại bài toán")} value={draft.task} onChange={e=>edit(p=>{p.task=e.target.value;p.training.metrics=[];p.training.primary_metric=null;p.training.metric_formulas={};p.training.metric_code='';p.data.stratify=p.task==='classification';const type=p.task==='regression'?'Ridge':'LogisticRegression';const model=p.graphs.find((g:Any)=>g.kind==='model');model.nodes=[{...model.nodes[0],type,params:{}}];model.edges=[]})}><option value="classification">{t("Classification · Phân loại")}</option><option value="regression">{t("Regression · Dự đoán giá trị số")}</option></select></label><p className="fine">{t("Chọn loại bài toán theo nhãn mục tiêu. Hồi quy cần cột nhãn là số liên tục.")}</p></section>}<div className="data-top"><section className="card dataset-card"><div className="section-head"><h3><Database size={17}/>{t("Nguồn dữ liệu")}</h3><span className="pill">{!tabularProject?'IMAGE':draft.backend==='torch'?'TORCH · 1D/TABULAR':'TABULAR'}</span></div><select aria-label="Dataset" value={draft.data.dataset_id} onChange={e=>chooseDataset(e.target.value)}>{modalityMismatch&&<option disabled value={draft.data.dataset_id}>{selectedDataset.name} {t("· không tương thích")}</option>}{datasets.filter(compatibleDataset).map(d=><option key={d.id} value={d.id}>{d.name}</option>)}{!tabularProject&&!datasets.some(d=>d.id==='cifar10')&&draft.data.dataset_id!=='cifar10'&&<option value="cifar10">{t("CIFAR-10 · tải khi chọn")}</option>}{!datasets.some(d=>d.id===draft.data.dataset_id)&&<option value={draft.data.dataset_id}>{draft.data.dataset_id} {t("· chưa tải")}</option>}</select><div className="row"><button className="secondary" disabled={busy||!system?.engine_ready||modalityMismatch||!selectedDataset} onClick={inspectDataset}><Search size={15}/>{t("Khám phá dữ liệu")}</button><button className="secondary" disabled={busy} onClick={()=>{if(importRef.current){importRef.current.accept=tabularProject?'.csv':'.zip';importRef.current.click()}}}><Upload size={15}/>{tabularProject?t('Nhập CSV'):t('Nhập ZIP ảnh')}</button>{!tabularProject&&<button className="secondary" disabled={busy||importing} onClick={()=>folderRef.current?.click()}><FolderOpen size={15}/>{t("Thư mục ảnh")}</button>}</div>{draft.data.dataset_id==='cifar10'&&!datasets.some(d=>d.id==='cifar10')&&<div className="callout"><p>{t("CIFAR-10 cần tải một lần (~170 MB). Dữ liệu được lưu để dùng offline; giữ nguyên test chính thức.")}</p><button className="primary" onClick={()=>act(()=>api('/datasets/cifar10/download',{}))}><Download size={15}/>{t("Tải CIFAR-10")}</button></div>}<p className="fine">{t("CSV tối đa 100 MB. ZIP ảnh: mỗi lớp là một thư mục. Dữ liệu nhập được sao chép vào workspace.")}</p></section><section className="card split-card"><div className="section-head"><h3>{t("Chia tập dữ liệu")}</h3><span className="pill mint"><ShieldCheck size={12}/>{t("TÁCH TẬP ĐỘC LẬP")}</span></div><div className="split-visual"><span style={{width:visibleSplit.train*100+'%'}}>Train</span><span style={{width:visibleSplit.validation*100+'%'}}>Val</span><span style={{width:visibleSplit.test*100+'%'}}>Test</span></div><div className="split-inputs">{['train','validation','test'].map(key=><label key={key}>{key}<input aria-label={key+' %'} type="number" min="1" max="98" disabled={!!selectedDataset?.splits} value={Math.round(visibleSplit[key]*100)} onChange={e=>edit(p=>{p.data[key]=Number(e.target.value)/100})}/><small>%</small></label>)}</div>{!selectedDataset?.splits&&<p className={splitInvalid?'error-text':'fine'} role={splitInvalid?'alert':undefined}>{txt(`Tổng tỷ lệ: ${splitSum}%`,`Split total: ${splitSum}%`)}{splitInvalid?txt(' — cần bằng 100% để lưu và huấn luyện.',' — must equal 100% to save and train.'):''}</p>}<p className="fine">{selectedDataset?.splits?t('Tập dữ liệu sử dụng ranh giới đã nhập. Nhập dataset mới để thay đổi cách chia tập.'):null}</p><NumberField label={selectedDataset?.splits?'Random seed':t("Seed chia dữ liệu")} value={draft.training.seed} min={0} onChange={v=>edit(p=>{p.training.seed=v})}/><label className="check"><input type="checkbox" disabled={draft.task==='regression'} checked={draft.task!=='regression'&&draft.data.stratify} onChange={e=>edit(p=>{p.data.stratify=e.target.checked})}/>{t("Giữ tỷ lệ các lớp (stratified)")}</label><p className="fine">{t("Split có seed cố định. Các bước fit chỉ học từ tập train.")}{draft.data.dataset_id==='cifar10'?t(' CIFAR: tỷ lệ train/val áp dụng trong 50.000 ảnh train; test luôn 10.000 ảnh.'):''}</p></section></div>
      {profile?<><div className="stats"><Stat label={t("SỐ MẪU")} value={profile.rows.toLocaleString()}/><Stat label={t("ĐẶC TRƯNG / LỚP")} value={profile.kind==='tabular'?`${draft.data.features.length||profile.columns.length-1} / ${profile.columns.length-1} features`:`${profile.classes} classes`}/><Stat label={draft.task==='regression'?t('BÀI TOÁN'):t('SỐ LỚP')} value={draft.task==='regression'?t('Hồi quy'):profile.classes||t('Chọn target')}/><Stat label={t("DỮ LIỆU THIẾU")} value={profile.columns?.reduce((a:number,c:Any)=>a+c.missing,0)??'-'}/><Stat label={txt('DÒNG TRÙNG','DUPLICATES')} value={profile.duplicates??0}/></div>{profile.duplicates>0&&<button className="secondary spaced" disabled={workerOffline} onClick={()=>act(()=>api('/datasets/'+draft.data.dataset_id+'/deduplicate',{}))}>{t("Tạo version mới · bỏ dòng trùng")}</button>}{profile.warnings?.map((w:string)=><div className="banner warning" key={t(w)} role="alert"><AlertCircle size={16}/>{t(w)}</div>)}<div className="grid-two"><section className="card"><h3>{draft.task==='regression'?t('Phân phối nhãn mục tiêu'):t('Phân phối lớp')} <span className="muted">{draft.task==='regression'?'Regression':'Class balance'}</span></h3>{draft.task==='regression'?<div><p>Target: {draft.data.target}</p>{profile.summary?.[draft.data.target]?<pre>{JSON.stringify(profile.summary[draft.data.target],null,2)}</pre>:<p className="error-text" role="alert">{txt(`Cột nhãn "${draft.data.target}" không phải cột số liên tục. Hãy chọn cột số cho hồi quy hoặc chuyển sang phân loại.`,`Target column "${draft.data.target}" is not numeric. Select a numeric column for regression or switch to classification.`)}</p>}</div>:<Chart><BarChart data={Object.entries(profile.class_counts||{}).map(([name,count])=>({name,count}))}><CartesianGrid vertical={false} stroke="#e7eae6"/><XAxis dataKey="name" fontSize={11}/><YAxis fontSize={11}/><Tooltip/><Bar dataKey="count" fill="var(--accent)" radius={[5,5,0,0]}/></BarChart></Chart>}</section><section className="card"><h3>{profile.kind==='tabular'?t('Dữ liệu thiếu theo cột'):t('Độ phân giải ảnh')}</h3>{profile.kind==='tabular'?profile.columns.map((c:Any)=><div className="column-stat" key={c.name}><span>{c.name}<small>{c.dtype}</small></span><span className={'pill '+(c.missing?'amber':'mint')}>{c.missing} missing</span></div>):Object.entries(profile.resolutions||{'32×32':60000}).map(([name,n])=><div className="column-stat" key={name}><span>{name}</span><strong>{String(n)}</strong></div>)}</section></div>
      {profile.kind==='tabular'&&<section className="card"><div className="section-head"><h3>{t("Chọn nhãn và đặc trưng")}</h3><span className="fine">Task: {draft.task}</span></div><label>{t("Cột nhãn (target)")}<select aria-label={t("Cột nhãn (target)")} value={draft.data.target} onChange={e=>{const nextTarget=e.target.value;edit(p=>{p.data.target=nextTarget;if(p.data.features.length)p.data.features=p.data.features.filter((x:string)=>x!==nextTarget)});if(system?.engine_ready&&selectedDataset){setProfile(null);api('/datasets/'+draft.data.dataset_id+'/profile',{target:nextTarget}).catch(alertError)}}}>{profile.columns.map((c:Any)=><option key={c.name} value={c.name}>{c.name}</option>)}</select></label><div className="feature-checks">{profile.columns.filter((c:Any)=>c.name!==draft.data.target).map((c:Any)=><label className="check" key={c.name}><input type="checkbox" checked={!draft.data.features.length||draft.data.features.includes(c.name)} onChange={e=>{const allFeatures=profile.columns.filter((v:Any)=>v.name!==draft.data.target).map((v:Any)=>v.name);const chosen=draft.data.features.length?draft.data.features:allFeatures;const next=e.target.checked?[...new Set([...chosen,c.name])]:chosen.filter((x:string)=>x!==c.name);if(!next.length){setError(txt('Cần giữ ít nhất một cột đặc trưng để huấn luyện.','Keep at least one feature column for training.'));return}setError('');edit(p=>{p.data.features=next.length===allFeatures.length?[]:next})}}/>{c.name}</label>)}</div><p className="fine">{t("Danh sách rỗng nghĩa là dùng mọi đặc trưng. Khi đổi target, nhấn Khám phá lại để cập nhật phân phối.")}</p>{draft.task!=='regression'&&<label>{t("Số lớp")}<input type="number" value={draft.classes} min={2} onChange={e=>edit(p=>{p.classes=Number(e.target.value)})}/></label>}</section>}
      {profile.kind==='tabular'&&<div className="grid-two">{Object.entries(profile.histograms||{}).slice(0,4).map(([name,h]:[string,Any])=><section className="card" key={name}><h3>{name}</h3><Chart><BarChart data={h.counts.map((count:number,i:number)=>({name:h.bins[i].toFixed(1),count}))}><XAxis dataKey="name" fontSize={10}/><YAxis fontSize={10}/><Tooltip/><Bar dataKey="count" fill="var(--accent)"/></BarChart></Chart></section>)}</div>}
      {profile.kind==='tabular'&&profile.correlation&&<section className="card"><h3>{t("Tương quan đặc trưng · Correlation")}</h3><p className="fine">{profile.correlation_policy}{t(". Tương quan không chứng minh quan hệ nhân quả.")}</p><div className="table-scroll"><table className="matrix"><thead><tr><th/>{Object.keys(profile.correlation).map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{Object.keys(profile.correlation).map(a=><tr key={a}><th>{a}</th>{Object.keys(profile.correlation).map(b=><td key={b} style={{background:profile.correlation[a][b]===null?'var(--surface-muted)':`rgba(var(--heatmap-rgb),${Math.abs(profile.correlation[a][b])*.65})`}}>{profile.correlation[a][b]?.toFixed(2)??'-'}</td>)}</tr>)}</tbody></table></div></section>}
      {profile.kind==='tabular'&&<section className="card"><h3>{t("Preview · 30 dòng đầu")}</h3><div className="table-scroll"><table><thead><tr>{profile.columns.map((c:Any)=><th key={c.name}>{c.name}</th>)}</tr></thead><tbody>{profile.preview.map((row:Any,i:number)=><tr key={i}>{profile.columns.map((c:Any)=><td key={c.name}>{row[c.name]??<span className="missing">missing</span>}</td>)}</tr>)}</tbody></table></div></section>}
      {profile.kind==='image'&&<section className="card"><h3>{t("Ảnh mẫu")}</h3><div className="image-gallery">{profile.preview.map((name:string)=><figure key={name}><img src={'/api/v1/datasets/'+draft.data.dataset_id+'/image?name='+encodeURIComponent(name)} alt={name}/><figcaption>{name.split('/')[0]}</figcaption></figure>)}</div></section>}
      </>:<section className="empty card"><div className="empty-symbol"><Database size={30}/></div><h3>{t("Nhìn gần hơn vào dữ liệu")}</h3><p>{t("Nhấn “Khám phá dữ liệu” để xem mẫu, phân phối lớp và những điều cần chú ý.")}</p><small>{t("Tác vụ dữ liệu xếp hàng cùng training để bảo vệ bộ nhớ máy.")}</small></section>}
      <section className="card"><div className="section-head"><h3>{t("Preview trước / sau preprocessing")}</h3><button className="secondary" disabled={workerOffline||modalityMismatch||!selectedDataset||!validation?.ok} onClick={()=>act(()=>api('/preview',draft))}>{t("Xem biến đổi")}</button></div><p className="fine">{t("Lấy sample thật. Preprocessing được fit chỉ trên train; preview không sửa config.")}</p>{transformPreview&&(transformPreview.kind==='tabular'?<div className="grid-two"><pre>{JSON.stringify(transformPreview.before,null,2)}</pre><pre>{JSON.stringify({features:transformPreview.features,values:transformPreview.after},null,2)}</pre></div>:<div className="preview-images"><figure><img src={transformPreview.before} alt={t("Ảnh gốc sau resize")}/><figcaption>{t("Trước augmentation")}</figcaption></figure><ArrowRight/><figure><img src={transformPreview.after} alt="Sau train augmentation"/><figcaption>Sau augmentation · train only</figcaption></figure></div>)}</section>
      {draft.backend==='torch'&&<section className="card"><h3>{inputMode==='image'?t("Tiền xử lý ảnh · áp dụng đúng tập"):t("Cấu hình đầu vào Tensor · PyTorch")}</h3><label>{t("Dạng đầu vào dữ liệu")}<select aria-label={t("Dạng đầu vào dữ liệu")} value={inputMode} onChange={e=>{const next=e.target.value;edit(p=>{p.data.input_mode=next;const model=p.graphs.find((g:Any)=>g.kind==='model');const inp=model?.nodes?.find((n:Any)=>n.type==='Input');if(inp){if(next==='image')inp.params.shape=['B',3,p.data.image_size,p.data.image_size];else if(next==='tabular')inp.params.shape=['B',4];else if(next==='sequence_cl')inp.params.shape=['B',1,4];else inp.params.shape=['B',4,1]}const dg=p.graphs.find((g:Any)=>g.kind==='data');if(dg&&next==='image'){dg.nodes=dg.nodes.filter((n:Any)=>['Dataset','Split'].includes(n.type));if(dg.nodes.length===2)dg.edges=[{source:dg.nodes[0].id,target:dg.nodes[1].id,source_port:'out',target_port:'in',order:0}];if(['iris','diabetes'].includes(p.data.dataset_id))p.data.dataset_id='cifar10'}else if(dg&&next!=='image'){if(p.data.dataset_id==='cifar10'||p.data.dataset_id==='diabetes')p.data.dataset_id='iris';if(dg.nodes.length<=2){const stepTypes=['Dataset','Split','Imputer','StandardScaler','OneHotEncoder'];dg.nodes=stepTypes.map((tp,idx)=>({id:'d'+idx,type:tp,version:1,params:{},position:{x:idx*210,y:100}}));dg.edges=stepTypes.slice(0,-1).map((_,idx)=>({source:'d'+idx,target:'d'+(idx+1),source_port:'out',target_port:'in',order:0}))}}})}}><option value="image">{t("Ảnh 2D · [B, 3, H, W]")}</option><option value="tabular">{t("Dữ liệu bảng · [B, F]")}</option><option value="sequence_cl">{t("Chuỗi 1D (Conv1D) · [B, C, L]")}</option><option value="sequence_lf">{t("Chuỗi 1D (RNN / GRU / Transformer) · [B, L, F]")}</option></select></label>{inputMode==='image'?<div className="form-grid"><NumberField label={t("Số lớp ảnh")} value={draft.classes} min={2} onChange={v=>edit(p=>{p.classes=v;const model=p.graphs.find((g:Any)=>g.kind==='model');const head=[...(model?.nodes||[])].reverse().find((n:Any)=>n.type==='Linear');if(head)head.params.out_features=v})}/><NumberField label={t("Kích thước ảnh")} value={draft.data.image_size} min={8} max={256} onChange={v=>edit(p=>{p.data.image_size=v;const model=p.graphs.find((g:Any)=>g.kind==='model');const inp=model?.nodes?.find((n:Any)=>n.type==='Input');if(inp)inp.params.shape=['B',3,v,v]})}/>{['normalize','augment_flip','augment_crop'].map(k=><label className="check" key={k}><input type="checkbox" checked={draft.data[k]} onChange={e=>edit(p=>{p.data[k]=e.target.checked})}/>{({normalize:'Normalize (mean/std = 0.5)',augment_flip:'RandomHorizontalFlip · train only',augment_crop:'RandomCrop · train only'} as Any)[k]}</label>)}</div>:<p className="fine">{t("Dùng DataGraph để cấu hình Imputer / Scaler / OneHotEncoder (chỉ fit trên train). Tensor đầu ra được định hình theo Input shape trong ModelGraph.")}</p>}</section>}
     </>}
    {lab===1&&<><div className="model-summary"><span><span className={'status-dot '+(!validation?.ok?'bad':'')}/>{validation?.ok?t('Graph hợp lệ'):t('Cần kiểm tra graph')}</span><span><Layers3 size={15}/>{validation?.parameters?.toLocaleString()||0} {txt('tham số','parameters')}</span><span>{draft.backend==='torch'?'PyTorch · float32':'scikit-learn · CPU'}</span>{draft.backend==='torch'&&validation?.memory_estimate&&<span title={validation.memory_estimate.note}>~{validation.memory_estimate.layer_outputs_mb.toFixed(1)} MB layer outputs · estimate</span>}<div className="grow"/><button className="icon-btn" onClick={()=>history(true)} aria-label={txt('Hoàn tác','Undo')} disabled={!undo.current.length}><RotateCcw size={16}/></button><button className="icon-btn" onClick={()=>history(false)} aria-label={txt('Làm lại','Redo')} disabled={!redo.current.length}><RotateCw size={16}/></button></div><section className="card">{draft.backend==='torch'?<details className="layer-settings-drawer" open={advanced}><summary>{t("Tham số mô hình")}</summary><ModelSettings key={record.id} draft={draft} edit={edit} registry={registry}/></details>:<ModelSettings key={record.id} draft={draft} edit={edit} registry={registry}/>}</section><GraphEditor key={record.id} draft={draft} edit={edit} registry={registry} validation={validation}/><section className="card"><h3>Model summary</h3><div className="table-scroll"><table><thead><tr><th>Block</th><th>Output shape</th><th>Parameters</th></tr></thead><tbody>{draft.graphs.find((g:Any)=>g.kind==='model').nodes.map((n:Any)=><tr key={n.id}><td>{n.type} <span className="muted">{n.id}</span></td><td>{JSON.stringify(validation?.inferred?.[n.id]?.shape||'estimator')}</td><td>{validation?.parameter_counts?.[n.id]||0}</td></tr>)}</tbody></table></div></section>{advanced&&<CodeView api={api} draft={draft} act={act}/>}{draft.backend==='torch'&&inputMode==='image'&&run?.state==='COMPLETED'&&(!run.manifest?.input_mode||run.manifest.input_mode==='image')&&<section className="card"><div className="section-head"><h3>Feature maps · best checkpoint</h3><button className="secondary" onClick={()=>act(()=>api('/runs/'+run.id+'/feature-maps',{}))}>{t('Xem mẫu validation')}</button></div>{featureMaps&&<><p className="fine">{featureMaps.layer} · {JSON.stringify(featureMaps.shape)} · {featureMaps.note}</p><div className="image-gallery">{featureMaps.images.map((m:Any)=><figure key={m.channel}><img src={m.image} alt={'Channel '+m.channel}/><figcaption>{t("kênh")} {m.channel} · [{m.min.toFixed(2)}, {m.max.toFixed(2)}]</figcaption></figure>)}</div>{featureMaps.diagnostics&&<details><summary>{t('Độ nhạy và gradient của mô hình')}</summary><p>{featureMaps.diagnostics.objective}</p><p>{featureMaps.diagnostics.elapsed_seconds.toFixed(3)} s</p><img src={featureMaps.diagnostics.saliency_image} alt="Input saliency" style={{width:192,imageRendering:'pixelated'}}/><div className="table-scroll"><table><thead><tr><th>Parameter</th><th>Gradient L2</th><th>Weight L2</th></tr></thead><tbody>{featureMaps.diagnostics.gradient_norms.map((g:Any)=><tr key={g.layer}><td>{g.layer}</td><td>{g.gradient_l2.toExponential(3)}</td><td>{g.parameter_l2.toExponential(3)}</td></tr>)}</tbody></table></div></details>}</>}</section>}{draft.backend==='torch'&&<section className="card"><div className="section-head"><h3>{t("Nhìn thấy phép tính")}</h3><button className="secondary" onClick={()=>act(()=>api('/explain',{}))}>{t("Minh họa bằng PyTorch")}</button></div>{explanation&&<><p className="fine">{explanation.note}</p><div className="grid-two"><Chart><LineChart data={explanation.activations}><XAxis dataKey="x" fontSize={10}/><YAxis fontSize={10}/><Tooltip/>{['ReLU','Sigmoid','Tanh'].map((k,i)=><Line key={k} dataKey={k} stroke={['var(--accent)','var(--accent-secondary)','var(--success)'][i]} dot={false}/>)}</LineChart></Chart><div className="toy-tensors">{['input','kernel','convolution','pool'].map(k=><div key={k}><small>{k}</small><table className="matrix"><tbody>{explanation[k].map((row:number[],i:number)=><tr key={i}>{row.map((v,j)=><td key={j}>{v.toFixed(2)}</td>)}</tr>)}</tbody></table></div>)}</div></div></>}</section>}</>}
    {validation&&!validation.ok&&<div className="diagnostics" role="alert"><strong><AlertCircle size={17}/>{t("Cần sửa trước khi huấn luyện")}</strong>{validation.errors.map((e:Any,i:number)=>{const nodeObj=e.node_id?draft.graphs.find((g:Any)=>g.kind===e.graph)?.nodes.find((n:Any)=>n.id===e.node_id):null;return <p key={i}>{e.node_id?<button className="text-btn" onClick={()=>{setLab(1);setTimeout(()=>window.dispatchEvent(new CustomEvent('neuro-focus-node',{detail:{kind:e.graph,id:e.node_id}})),100)}}><code>{nodeObj?`${nodeObj.type} (${e.node_id})`:e.node_id}</code></button>:<code>{e.graph||e.code}</code>} {e.message}</p>})}</div>}
    {lab===2&&<><div className={'training-layout'+(run?' has-run':'')}><TrainingSettings draft={draft} edit={edit} registry={registry} gpus={gpuOptions}/><div className="training-main"><section className="run-status card" role="status"><div><span className={'pill '+(run?.state==='COMPLETED'?'mint':'')}>{run?t(statusNames[run.state]):t('SẴN SÀNG HUẤN LUYỆN')}</span><h2>{run?'Run '+run.id.slice(0,8):t('Chưa có lần huấn luyện')}</h2><p>{run?.manifest?`${run.manifest.effective_device} · ${run.manifest.precision} · seed ${run.manifest.seed}`:t('Chọn cấu hình và nhấn Bắt đầu huấn luyện.')}</p>{run?.spec&&<p className="fine">{[run.spec.project_revision?`v${run.spec.project_revision}`:null,run.spec.project?.backend==='torch'?'PyTorch':run.spec.project?.graphs?.find((g:Any)=>g.kind==='model')?.nodes?.[0]?.type,run.spec.dataset?.name||run.spec.dataset?.id,run.spec.dataset?.split_counts?`${run.spec.dataset.split_counts.train}/${run.spec.dataset.split_counts.validation}/${run.spec.dataset.split_counts.test}`:run.spec.project?.data?`${Math.round(run.spec.project.data.train*100)}/${Math.round(run.spec.project.data.validation*100)}/${Math.round(run.spec.project.data.test*100)}%`:null].filter(Boolean).join(' · ')}</p>}{run?.manifest?.fallback_reason&&<small>{run.manifest.fallback_reason}</small>}</div><span className="run-illustration"><Activity size={55} strokeWidth={1}/></span></section><div className="stats three"><Stat label={runBackend==='torch'?'EPOCH':t('LẦN FIT')} value={metrics.at(-1)?.epoch||'-'}/><Stat label={runTask==='regression'?'VAL RMSE':'VAL ACCURACY'} value={runTask==='regression'?(metrics.at(-1)?.val_rmse?.toFixed(3)||'-'):metrics.at(-1)?.val_accuracy!==undefined?(metrics.at(-1).val_accuracy*100).toFixed(1)+'%':'-'}/><Stat label="SAMPLES / SEC" value={metrics.at(-1)?.samples_per_second?.toFixed(0)||'-'}/><Stat label={t("THỜI GIAN")} value={metrics.at(-1)?.elapsed!==undefined?metrics.at(-1).elapsed.toFixed(1)+' s':'-'}/><Stat label={t("ETA · ƯỚC TÍNH")} value={active&&metrics.at(-1)?.epoch_seconds?((draft.training.epochs-metrics.at(-1).epoch)*metrics.at(-1).epoch_seconds).toFixed(0)+' s':'-'}/><Stat label="RAM / VRAM (MB)" value={metrics.at(-1)?.ram_mb?metrics.at(-1).ram_mb.toFixed(0)+' / '+(metrics.at(-1).vram_mb?.toFixed(0)||'CPU'):'-'}/></div>{runBackend==='torch'&&(run?.spec?.project?.training?.metrics||draft.training.metrics||[]).filter((m:string)=>m!=='accuracy').map((m:string)=><section className="card" key={m}><h3>{m}</h3><Chart><LineChart data={metrics.map((e:Any)=>({...e,value:e.validation?.[m]}))}><XAxis dataKey="epoch"/><YAxis domain={['auto','auto']}/><Tooltip/><Line dataKey="value" stroke="var(--accent-secondary)"/></LineChart></Chart></section>)}{runBackend==='torch'&&<section className="card"><div className="section-head"><h3>Learning curves</h3><div className="legend"><span className="green"/>Train <span className="orange"/>Validation</div></div><Chart tall><LineChart data={metrics}><CartesianGrid strokeDasharray="3 5" vertical={false} stroke="#e6e9e4"/><XAxis dataKey="epoch" fontSize={11}/><YAxis fontSize={11}/><Tooltip/><Line type="monotone" dataKey="train_loss" stroke="var(--accent)" strokeWidth={2} dot={false}/><Line type="monotone" dataKey="val_loss" stroke="var(--accent-secondary)" strokeWidth={2} dot={false}/></LineChart></Chart>{!metrics.length&&<p className="chart-caption">{t("Biểu đồ hiển thị khi có epoch hoàn tất. Không có dữ liệu mô phỏng.")}</p>}</section>}<section className="card"><h3>{runTask==='regression'?'R²':'Accuracy'}</h3><Chart><LineChart data={metrics}><CartesianGrid vertical={false} stroke="#e6e9e4"/><XAxis dataKey="epoch" fontSize={11}/><YAxis domain={runTask==='regression'?['auto','auto']:[0,1]} fontSize={11}/><Tooltip/><Line dataKey={runTask==='regression'?'train_r2':'train_accuracy'} stroke="var(--accent)" strokeWidth={2}/><Line dataKey={runTask==='regression'?'val_r2':'val_accuracy'} stroke="var(--accent-secondary)" strokeWidth={2}/></LineChart></Chart></section>{run&&<section className="card"><div className="row"><button className="secondary" disabled={!active} onClick={()=>act(()=>api('/runs/'+run.id+'/cancel',{}))}><X size={15}/>{t("Hủy")}</button>{runBackend==='torch'&&<button className="secondary" disabled={!active} onClick={()=>act(()=>api('/runs/'+run.id+'/stop',{}))}><Square size={14}/>{t("Dừng sau epoch")}</button>}{!active&&['FAILED','CANCELLED','INTERRUPTED'].includes(run.state)&&<button className="secondary" disabled={busy||dirty||saving||conflict||!system?.engine_ready||!validation?.ok||modalityMismatch||!selectedDataset} onClick={()=>retryRunJob(run)}><RotateCcw size={15}/>{txt('Chạy lại','Retry run')}</button>}{!active&&runBackend==='torch'&&run.state!=='COMPLETED'&&<button className="secondary" onClick={()=>train(run.id)}><Play size={15}/>{t("Tiếp tục checkpoint")}</button>}<a className="secondary" href={'/api/v1/runs/'+run.id+'/metrics.csv'}><Download size={14}/>Metrics CSV</a></div>{!active&&runBackend==='sklearn'&&<p className="fine">{txt('Mô hình scikit-learn huấn luyện trong một bước nên không hỗ trợ dừng/tiếp tục giữa epoch.','scikit-learn models fit in one pass and do not support mid-epoch checkpoint resume.')}</p>}{run.error&&<p className="error-text" role="alert">{t(run.error)}</p>}<details><summary>{t("Nhật ký & cấu hình thực tế")}</summary><pre>{events.map(e=>JSON.stringify(e)).join('\n')}</pre><pre>{JSON.stringify(run.spec,null,2)}</pre></details></section>}</div></div><StudyPanel offline={workerOffline} key={run?.id||'none'} run={run} draft={draft} act={act} edit={edit} api={api}/><RunList jobs={trainJobs} select={selectExperiment}/></>}
    {lab===3&&<>
    <Experiments key={record.id} project={record.id} notes={experimentDrafts} run={run} compare={compare} api={api} select={selectExperiment} copy={copyExperiment} blocked={busy||saving||dirty||conflict}/>
    <div className="row run-picker"><select aria-label={t("Chọn run đánh giá")} value={loadingRun||run?.id||''} aria-busy={!!loadingRun} onChange={e=>selectExperiment(e.target.value)}><option value="">{t("Chọn lần chạy để xem kết quả")}</option>{trainJobs.map(j=><option value={j.id} key={j.id}>{j.id.slice(0,8)}{j.project_revision?` · v${j.project_revision}`:''}{j.model_type?` · ${j.model_type}`:''} · {t(statusNames[j.state])}</option>)}</select>{run?.state==='COMPLETED'&&<button className="secondary" disabled={busy||workerOffline||evaluating} onClick={()=>act(async()=>{
          const job=await api('/runs/'+run.id+'/evaluate-test',{});
          setJobs(current=>[job,...current.filter(j=>j.id!==job.id)])
        })}>{evaluating?txt('Đang đánh giá…','Evaluating…'):t("Đánh giá holdout test")}</button>}{run?.state==='COMPLETED'&&<><a className="secondary" href={'/api/v1/runs/'+run.id+'/metrics.csv'}><Download size={14}/>Metrics CSV</a><button className="secondary" onClick={()=>downloadJson(`evaluation-${run.id.slice(0,8)}.json`,{validation:run.evaluation,test:run.test_evaluation,manifest:run.manifest})}><Download size={14}/>{txt('Tải chỉ số JSON','Download metrics JSON')}</button></>}</div>{run?.evaluation?<><div className="banner notice"><ShieldCheck size={17}/>{t("Kết quả dưới đây thuộc validation. Test được đánh giá riêng, không dùng chọn cấu hình.")}{run.test_history?.length>1?` (${txt(`Holdout test đã chạy ${run.test_history.length} lần`,`Holdout test evaluated ${run.test_history.length} times`)})`:''}</div><Evaluation result={run.evaluation} cell={cell} setCell={setCell} filter={filter} setFilter={setFilter}/>{run.test_evaluation&&<details className="card"><summary>{t("Kết quả holdout test · không dùng để tune")}</summary><Evaluation result={run.test_evaluation} cell={cell} setCell={setCell} filter={filter} setFilter={setFilter}/></details>}{(run.manifest?.backend==='sklearn'||(run.manifest?.input_mode&&run.manifest.input_mode!=='image'))&&run.manifest?.features?.length>0&&<BatchPredict key={`batch-${user?.id||'local'}-${record.id}-${run.id}`} api={api} run={run} offline={workerOffline}/>}<TabularPredict key={run.id} api={api} run={run} offline={workerOffline}/><section className="card"><h3>{t("So sánh lần chạy")}</h3><select aria-label={t("Chọn run để so sánh")} value={loadingComparison||compare?.id||''} aria-busy={!!loadingComparison} onChange={e=>selectComparison(e.target.value)}><option value="">{t("Chọn run để so sánh")}</option>{trainJobs.filter(j=>j.state==='COMPLETED'&&j.id!==run.id).map(j=><option key={j.id} value={j.id}>{j.id.slice(0,8)}{j.project_revision?` · v${j.project_revision}`:''}{j.model_type?` · ${j.model_type}`:''}{j.dataset_name?` · ${j.dataset_name}`:''}</option>)}</select>{compare?.evaluation&&(()=>{const sameTask=(compare.evaluation.task||'classification')===(run.evaluation.task||'classification');const sameData=compare.manifest?.dataset_hash===run.manifest?.dataset_hash;const sameSplit=compare.manifest?.split_hash===run.manifest?.split_hash;const comparable=sameTask&&canCompare(run,compare);const isReg=(run.evaluation.task||'classification')==='regression';return <>{comparable?<p className="fine">{t('Dataset/split trùng nhau.')} (data <code>{String(run.manifest?.dataset_hash||'').slice(0,8)}</code> · split <code>{String(run.manifest?.split_hash||'').slice(0,8)}</code>)</p>:<div className="banner warning spaced" role="alert"><AlertCircle size={16}/><span>{t('Dataset/split khác nhau: không so sánh trực tiếp.')} {[!sameTask&&txt('Khác loại bài toán (phân loại vs hồi quy).','Different task types (classification vs regression).'),!sameData&&txt(`Khác mã băm dữ liệu (${String(run.manifest?.dataset_hash||'').slice(0,8)} ≠ ${String(compare.manifest?.dataset_hash||'').slice(0,8)}).`,`Different dataset hashes (${String(run.manifest?.dataset_hash||'').slice(0,8)} ≠ ${String(compare.manifest?.dataset_hash||'').slice(0,8)}).`),!sameSplit&&txt(`Khác cách chia tập (${String(run.manifest?.split_hash||'').slice(0,8)} ≠ ${String(compare.manifest?.split_hash||'').slice(0,8)}).`,`Different split hashes (${String(run.manifest?.split_hash||'').slice(0,8)} ≠ ${String(compare.manifest?.split_hash||'').slice(0,8)}).`)].filter(Boolean).join(' ')}</span></div>}<div className="table-scroll"><table><thead><tr><th>Run</th><th>{txt('Phiên bản & mô hình','Version & model')}</th><th>{isReg?'RMSE':'Accuracy / RMSE'}</th><th>{isReg?'MAE':'Macro-F1 / R²'}</th>{isReg&&<th>R²</th>}<th>Device</th></tr></thead><tbody>{[run,compare].map(r=>{const rModel=r.spec?.project?.backend==='torch'?'PyTorch':r.spec?.project?.graphs?.find((g:Any)=>g.kind==='model')?.nodes?.[0]?.type||'-';const rRev=r.manifest?.project_revision||r.spec?.project_revision;return <tr key={r.id}><td><code>{r.id.slice(0,8)}</code></td><td>{rRev?`v${rRev} · `:''}{rModel}</td><td>{(r.evaluation.accuracy??r.evaluation.rmse).toFixed(4)}</td><td>{isReg&&r.evaluation.mae!==undefined?r.evaluation.mae.toFixed(4):(r.evaluation.macro_f1??r.evaluation.r2).toFixed(4)}</td>{isReg&&<td>{r.evaluation.r2!==undefined?r.evaluation.r2.toFixed(4):'-'}</td>}<td>{r.manifest.effective_device}</td></tr>})}</tbody></table></div></>})()}</section></>:<Empty title={t("Kết quả bắt đầu từ một lần thử")} text={t("Hoàn tất training rồi chọn run để khám phá confusion matrix và các dự đoán.")}/>}</>}
    {lab===4&&<><section className="export-hero card"><span className="export-icon"><FileCode2 size={40} strokeWidth={1.2}/></span><div><span className="eyebrow">YOUR MODEL. YOUR CODE.</span><h2>{t("Tiếp tục khám phá bằng Python")}</h2><p>{t("Model, training, evaluation, inference và preprocessing đã fit - trong một dự án độc lập.")}</p><div className="row"><select aria-label={t("Run để xuất")} value={loadingRun||run?.id||''} aria-busy={!!loadingRun} onChange={e=>selectExperiment(e.target.value)}><option value="">{t("Chọn run hoàn tất")}</option>{trainJobs.filter(j=>j.state==='COMPLETED').map(j=><option key={j.id} value={j.id}>{j.id.slice(0,8)}{j.project_revision?` · v${j.project_revision}`:''}{j.model_type?` · ${j.model_type}`:''}</option>)}</select><button className="primary" disabled={busy||workerOffline||run?.state!=='COMPLETED'} onClick={()=>act(async()=>{setNotice(t('Đang đóng gói Python project…'));try{const j=await api('/runs/'+run.id+'/export',{});let x;for(let i=0;i<600;i++){x=await api('/runs/'+j.id);if(terminal.includes(x.state))break;await new Promise(r=>setTimeout(r,500))}if(x?.state!=='COMPLETED')throw new Error(x?.error||t('Export chưa hoàn tất; xem lịch sử tác vụ.'));const resp=await fetch(x.result.url,{credentials:'same-origin'});if(!resp.ok)throw new Error(langTxt(`Không tải được gói xuất (HTTP ${resp.status}). Hãy thử xuất lại.`,`Failed to download export archive (HTTP ${resp.status}). Please try again.`));const blob=await resp.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=`NeuroStudio-${run.id.slice(0,8)}.zip`;a.click();URL.revokeObjectURL(url);setNotice(t('Bộ export đã sẵn sàng và đang tải xuống.'))}catch(err){setNotice('');throw err}})}><Download size={16}/>{t("Tải Python project")}</button>{run?.state==='COMPLETED'&&<a className="secondary" href={'/api/v1/runs/'+run.id+'/metrics.csv'}><Download size={14}/>Metrics CSV</a>}</div></div></section><div className="grid-two"><section className="card"><h3>{t("Trong bộ export có gì?")}</h3>{[t('model.py · kiến trúc model'),t('dataset.py · chuẩn bị dữ liệu'),t('train.py · huấn luyện độc lập'),t('evaluate.py · đánh giá holdout'),t('inference.py · dự đoán'),'artifacts/ · weights, fitted state, labels',t('manifest.json · phiên bản và checksums'),'tests/test_inference.py · sample smoke test'].map(x=><div className="export-file" key={x}><FileCode2 size={15}/>{x}</div>)}</section><section className="card"><h3>{t("Chạy bên ngoài Neuro Studio")}</h3><pre>python -m pip install -r requirements.txt{'\n'}python inference.py{'\n'}python inference.py --input sample.json</pre><p className="fine">{t("Inference dùng sample đi kèm. Dataset gốc không được đính kèm; retrain cần nguồn dữ liệu. Chỉ mở pipeline.joblib do bạn tạo hoặc tin cậy.")}</p><button className="secondary" onClick={()=>downloadJson('NeuroStudio-project.json',draft)}><Download size={15}/>{t("Sao lưu project JSON")}</button><button className="secondary spaced" disabled={busy||saving||conflict} onClick={()=>duplicate(record)}><Copy size={15}/>{t("Nhân bản dự án")}</button></section></div><section className="card artifact-guide"><h3>{txt('Phân biệt 4 loại tệp của LAILA','Understanding the 4 LAILA file types')}</h3><div className="table-scroll"><table><thead><tr><th>{txt('Loại tệp','Artifact')}</th><th>{txt('Chứa gì','Contains')}</th><th>{txt('Dùng khi nào','When to use')}</th></tr></thead><tbody><tr><td><strong>Project JSON</strong></td><td>{txt('Cấu hình đồ thị, tham số, tỷ lệ chia (không kèm CSV hay trọng số).','Graph config, parameters, split ratios (excludes raw CSV and weights).')}</td><td>{txt('Chia sẻ hoặc lưu nháp cấu hình; nhập lại ở trang Dự án.','Share or keep a draft config; re-import on My projects.')}</td></tr><tr><td><strong>{txt('Gói Python mô hình (ZIP)','Python model export (ZIP)')}</strong></td><td>{txt('Mã nguồn, pipeline/trọng số đã học, manifest và mẫu thử (không kèm CSV gốc).','Code, fitted pipeline/weights, manifest and tiny sample (no raw CSV).')}</td><td>{txt('Chạy dự đoán, huấn luyện lại hoặc kiểm tra độc lập bằng Python ngoài ứng dụng.','Run standalone inference, evaluation or retraining outside LAILA.')}</td></tr><tr><td><strong>{txt('ZIP bộ cài offline','Offline installer ZIP')}</strong></td><td>{txt('Python, ứng dụng và thư viện đã khóa theo hệ điều hành (không kèm dự án cá nhân).','Bundled Python, app and locked wheels per OS (no personal projects).')}</td><td>{txt('Cài LAILA sang máy không có mạng cùng hệ điều hành (tạo ở Máy & cài đặt).','Install LAILA on an air-gapped machine of the same OS (System & setup).')}</td></tr><tr><td><strong>{txt('Bản sao lưu toàn kho (ZIP)','Workspace backup (ZIP)')}</strong></td><td>{txt('Toàn bộ studio.db, datasets, runs, trọng số và tiến độ học có SHA-256.','Full studio.db, datasets, runs, weights and learning progress with SHA-256.')}</td><td>{txt('Sao lưu trước khi nâng cấp, chuyển máy hoặc khôi phục sang thư mục mới.','Back up before upgrades, migrate machines or restore into a new folder.')}</td></tr></tbody></table></div></section>{run?.manifest&&<section className="card"><div className="section-head"><h3>Run manifest</h3><button className="secondary" onClick={()=>downloadJson('run-manifest.json',run.manifest)}><Download size={14}/>JSON</button></div><pre>{JSON.stringify(run.manifest,null,2)}</pre></section>}</>}
    <div className="bottom-nav"><button className="text-btn" disabled={lab===0} onClick={()=>setLab(lab-1)}><ArrowLeft size={15}/>{t("Quay lại")}</button><span>Neuro Studio · LAILA</span><button className="text-btn" disabled={lab===4} onClick={()=>setLab(lab+1)}>{t("Tiếp theo")}<ArrowRight size={15}/></button></div>
    </div></>}
   {!user&&page==='setup'&&<div className="content"><div className="eyebrow">{t("TÙY CHỈNH ỨNG DỤNG")}</div><h1>{t("Cài đặt")}</h1><p className="subtitle">{t("Kiểm tra khả năng thực tế và chuẩn bị môi trường Python riêng cho training.")}</p><section className="card appearance"><h3>{t("Giao diện")}</h3><p>{t("Áp dụng cho bảng điều khiển, biểu đồ và canvas. Lựa chọn được ghi nhớ trên trình duyệt này.")}</p><div className="theme-options" role="group" aria-label={t("Chế độ giao diện")}>{[['light',t('Sáng')],['dark',t('Tối')],['contrast',t('Tương phản cao')]].map(([value,label])=><button key={value} className={'theme-option '+value+(theme===value?' selected':'')} aria-pressed={theme===value} onClick={()=>setTheme(value)}><span className="theme-preview"/><strong>{label}</strong>{theme===value&&<Check size={16}/>}</button>)}</div></section><OfflineReadiness api={api} lesson={offlineLesson} home={()=>navigate('home')} key={[system.engine_python,system.data_directory,system.setup?.state,datasets.map(d=>d.id).join(',')].join('|')}/><div className="grid-two"><HardwarePanel hardware={hardware} system={system} doctor={doctor} check={()=>act(()=>api('/system/doctor',{}))} install={(profile:string)=>act(()=>api('/system/setup',{profile}))}/><section className="card"><h3>{t("Môi trường huấn luyện")}</h3><div className="row"><button className="secondary" disabled={system.setup?.state==='RUNNING'} onClick={()=>act(()=>api('/system/setup',{profile:'analysis'}))}>{t('Cài công cụ khám phá · UMAP')}</button><button className="secondary" disabled={system.setup?.state==='RUNNING'} onClick={()=>act(()=>api('/system/setup',{profile:'full-auto'}))}>{t('Cài đầy đủ · ML, PyTorch, NLP, UMAP')}</button></div><p>{t("Chọn cách bạn muốn bắt đầu. Ứng dụng tạo môi trường riêng và giữ lại môi trường trước để có thể quay lại.")}</p><div className="setup-choice"><h3>{t("PyTorch cho mô hình ảnh")}</h3><p>{t("Tự chọn CUDA tương thích nếu có GPU NVIDIA, hoặc CPU khi không có GPU.")}</p><button className="primary" disabled={system?.setup?.state==='RUNNING'} onClick={()=>act(()=>api('/system/setup',{profile:'auto'}))}>{t("Cài PyTorch tự động")}</button></div><div className="setup-choice"><h3>{t("Văn bản · BERT & LoRA")}</h3><p>{t("Cài PyTorch phù hợp cùng Transformers và PEFT trong môi trường riêng. Model pretrained chỉ tải khi bạn bắt đầu train.")}</p><button className="secondary" disabled={system?.setup?.state==='RUNNING'} onClick={()=>act(()=>api('/system/setup',{profile:'nlp-auto'}))}>{t("Cài môi trường NLP + GPU / CPU")}</button></div><div className="setup-choice"><h3>{t("ML nhẹ cho CSV & Iris")}</h3><p>{t("Cài scikit-learn, không tải PyTorch. Phù hợp để bắt đầu với dữ liệu bảng.")}</p><button className="secondary" disabled={system?.setup?.state==='RUNNING'} onClick={()=>act(()=>api('/system/setup',{profile:'tabular'}))}>{t("Cài ML nhẹ")}</button></div><p className="fine">{t("Lần đầu cần internet và dung lượng trống. Ứng dụng không tự thay driver NVIDIA.")}</p><details><summary>{t("Cài đặt nâng cao & môi trường trước")}</summary><div className="row"><button className="secondary" disabled={system?.setup?.state==='RUNNING'} onClick={()=>act(()=>api('/system/setup',{profile:'cpu'}))}>{t("Chỉ CPU")}</button><button className="secondary" disabled={system?.setup?.state==='RUNNING'} onClick={()=>act(()=>api('/system/setup',{profile:'cuda'}))}>CUDA 12.8</button><button className="secondary" disabled={system?.setup?.state==='RUNNING'} onClick={()=>act(()=>api('/system/setup',{profile:'cuda-legacy'}))}>{t("CUDA 11.8 · GPU cũ")}</button></div><button className="text-btn" onClick={()=>act(async()=>setEnvironments(await api('/system/environments')))}>{t("Xem môi trường trước")}</button>{environments?.previous?.map((env:Any,i:number)=><div className="column-stat" key={env.python}><span>{env.profile}<small>{env.python}</small></span><button className="secondary" onClick={()=>act(async()=>{await api('/system/environments/activate',{index:i});setDoctor(null);setNotice(t('Đã chuyển môi trường. Nhấn Kiểm tra máy để xác minh lại thiết bị.'));setEnvironments(await api('/system/environments'))})}>{t("Dùng môi trường này")}</button></div>)}</details>{system?.setup?.state&&system.setup.state!=='IDLE'&&<div className="setup-status" role="status"><strong>{({RUNNING:t('Đang cài đặt…'),COMPLETED:t('Cài đặt hoàn tất'),FAILED:t('Cài đặt chưa thành công')} as Any)[system.setup.state]||system.setup.state}</strong><p>{t(system.setup.message)}</p>{system.setup.log?.length>0&&<details><summary>{t("Nhật ký cài đặt")}</summary><pre>{system.setup.log.join('\n')}</pre></details>}</div>}</section></div><section className="card"><h3>{t("Workspace & dữ liệu")}</h3><p>{system?.data_directory}</p><p>{system?.disk_free_gb} {t("GB trống · Telemetry tắt · Một tác vụ nặng tại một thời điểm.")}</p><p className="fine">{t("Chọn thư mục khác bằng launcher --data-dir. Cập nhật source không xóa dữ liệu tại đây.")}</p><button className="secondary" onClick={()=>act(async()=>downloadJson('neurostudio-diagnostics.json',await api('/system/diagnostics')))}><Download size={15}/>{t("Xuất chẩn đoán (không có dataset)")}</button></section><RestoreFile api={api} current={system.data_directory}/><MaintenancePanel api={api} jobs={jobs} onError={alertError}/><section className="card"><h3>{t("Sao lưu và khôi phục workspace")}</h3><p>{t("Backup chứa dataset, model weights và metadata cá nhân; không chứa môi trường Python/cache. Khôi phục luôn tạo thư mục mới, giữ workspace hiện tại.")}</p><button className="primary" disabled={busy||backupJobs.some(j=>!terminal.includes(j.state))} onClick={()=>act(()=>api('/system/backup',{}))}><Download size={15}/>{t("Tạo bản sao lưu đầy đủ")}</button>{backupJobs.filter(j=>j.state!=='COMPLETED').map(j=><div className="column-stat" key={j.id} role={j.state==='FAILED'?'alert':'status'}><span>{new Date(j.created*1000).toLocaleString(document.documentElement.lang==='vi'?'vi-VN':'en-US')} · {t(statusNames[j.state]||j.state)}</span>{j.error&&<span className="error-text">{t(j.error)}</span>}</div>)}{backupJobs.filter(j=>j.state==='COMPLETED').map(j=><div className="column-stat" key={j.id}><div><span>{new Date(j.created*1000).toLocaleString(document.documentElement.lang==='vi'?'vi-VN':'en-US')}{typeof j.bytes==='number'?` · ${(j.bytes/(1024*1024)).toFixed(2)} MB`:''}</span>{j.sha256&&<div className="fine">SHA-256: <code>{j.sha256}</code></div>}</div><div className="row"><a className="secondary" href={'/api/v1/system/backups/'+j.id+'/download'}>{t("Tải ZIP")}</a><button className="secondary" disabled={busy} onClick={()=>act(()=>api('/system/backups/'+j.id+'/restore',{}))}>{t("Khôi phục sang thư mục mới")}</button></div></div>)}</section><details><summary>{t("Hoạt động gần đây")}</summary><RunList jobs={jobs} select={id=>act(async()=>{const r=await api('/runs/'+id);if(r.kind==='doctor')setDoctor(r.result);if(r.kind==='profile')setProfile(r.result);if(r.error)setError(r.error);setNotice(`${t(statusNames[r.state])} · ${t(taskNames[r.kind]||r.kind)}`)})}/></details></div>}
   {page==='learn'&&<LearningStudio onCheck={user?undefined:action=>{setOfflineLesson(action);navigate('setup')}} curriculum={curriculum} progress={progress} path={lessonPath} setPath={updateLessonPath} onProgress={(id,value)=>act(async()=>{const previous=progress[id];setProgress((p:Any)=>({...p,[id]:value}));try{await api('/learning/'+id,value,'PUT')}catch(e){setProgress((p:Any)=>({...p,[id]:previous}));throw e}})} onOpen={action=>{if(action.startsWith('task:')){setTaskPreset(action.slice(5));setPage('tasks')}else if(action.startsWith('workflow:')){setTaskPreset(action==='workflow:autoencoder'?'image_reconstruction':'text_generation');setPage('tasks')}else if(action==='exploration')setPage('exploration');else create(action)}}/>}
   <input ref={folderRef} type="file" multiple {...{webkitdirectory:'',directory:''}} hidden onChange={e=>{const files=Array.from(e.target.files||[]);uploadFolder(files);e.target.value=''}}/><input ref={importRef} type="file" accept=".csv,.zip" hidden onChange={e=>{upload(e.target.files?.[0]);e.target.value=''}}/><input ref={projectImport} type="file" accept=".json" hidden onChange={e=>{const f=e.target.files?.[0];if(f)act(async()=>{
    await save();
    const p=JSON.parse(await f.text());
    const unavailable=p?.data?.dataset_id&&!datasets.some(d=>d.id===p.data.dataset_id)&&p.data.dataset_id!=='cifar10';
    if(unavailable)p.data.dataset_id='unavailable';
    addAndOpen(await api('/projects',p));
    if(unavailable)setNotice(txt('Chọn lại bộ dữ liệu của dự án vừa nhập.','Reconnect the dataset for the imported project.'))
   });e.target.value=''}}/>
  </main>
  {page!=='monitor'&&jobs.some(j=>!terminal.includes(j.state))&&<div className="job-toast"><LoaderCircle className="spin" size={17}/><span>{system?.progress?`${t('Đang tải CIFAR-10')} - ${system.progress.percent}%`:t(`${jobs.filter(j=>!terminal.includes(j.state)).length} tác vụ đang chờ / chạy`)}</span><button className="text-btn" onClick={()=>setPage('monitor')}>{t('Xem')}</button></div>}
 </div></AccountMode.Provider>
}
function Stat({label,value}:{label:string,value:Any}){return <div className="stat"><span>{label}</span><strong>{value}</strong></div>}
function Chart({children,tall=false}:{children:Any,tall?:boolean}){return <div className={'chart '+(tall?'tall':'')}><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div>}
function NumberField({label,value,onChange,min,step=1,max}:{label:string,value:number,onChange:(v:number)=>void,min?:number,max?:number,step?:number}){return <label>{label}<input type="number" value={value} min={min} max={max} step={step} onChange={e=>onChange(Number(e.target.value))}/></label>}
function Empty({title,text}:{title:string,text:string}){return <div className="empty card"><div className="empty-symbol"><FlaskConical size={30}/></div><h2>{title}</h2><p>{text}</p></div>}
function RunList({jobs,select}:{jobs:Any[],select:(id:string)=>void}){return <section className="card"><h3>{t("Lịch sử lần chạy")}</h3>{jobs.length?<div className="table-scroll"><table><thead><tr><th>Run</th><th>{t("Loại")}</th><th>{t("Trạng thái")}</th><th>{t("Thời gian")}</th><th/></tr></thead><tbody>{jobs.map(j=><tr key={j.id}><td><code>{j.id.slice(0,8)}</code>{j.project_revision?<small className="muted"> v{j.project_revision}</small>:null}</td><td>{t(taskNames[j.kind]||j.kind)}{j.model_type||j.dataset_name?<div className="fine">{[j.model_type,j.dataset_name,j.split_summary].filter(Boolean).join(' · ')}</div>:null}</td><td><span className={'pill '+(j.state==='COMPLETED'?'mint':j.state==='FAILED'?'amber':'')}>{t(statusNames[j.state])}</span>{j.error&&<p className="error-text">{t(j.error)}</p>}</td><td>{new Date(j.created*1000).toLocaleString(document.documentElement.lang==='vi'?'vi-VN':'en-US')}</td><td><button className="text-btn" onClick={()=>select(j.id)}>{t("Mở")}<ArrowRight size={13}/></button></td></tr>)}</tbody></table></div>:<p className="fine">{t("Chưa có lần chạy nào.")}</p>}</section>}
function Evaluation({result,cell,setCell,filter,setFilter}:Any){if(result.task==='regression')return <RegressionEvaluation result={result}/>;const scores=classScores(result);const preds=result.predictions.filter((p:Any)=>(filter!=='wrong'||!p.correct)&&(!cell||(p.actual===result.labels[cell[0]]&&p.predicted===result.labels[cell[1]])));const max=Math.max(...result.confusion_matrix.flat(),1);return <><div className="stats three"><Stat label={result.split.toUpperCase()+' ACCURACY'} value={(result.accuracy*100).toFixed(2)+'%'}/><Stat label="MACRO-F1" value={result.macro_f1.toFixed(4)}/><Stat label={t("SỐ MẪU ĐÁNH GIÁ")} value={result.predictions.length}/></div><div className="grid-two"><section className="card"><div className="section-head"><h3>Confusion matrix</h3><button className="text-btn" onClick={()=>setCell(null)}>{t("Bỏ lọc")}</button></div><p className="fine">{t("Hàng = nhãn thật · Cột = dự đoán. Nhấn ô để xem mẫu.")}</p><div className="table-scroll"><table className="matrix"><thead><tr><th>{t("Thật ↓ / Dự đoán →")}</th>{result.labels.map((l:string)=><th key={l}>{l}</th>)}</tr></thead><tbody>{result.confusion_matrix.map((row:number[],i:number)=><tr key={i}><th>{result.labels[i]}</th>{row.map((n,j)=><td key={j}><button style={{background:`rgba(var(--heatmap-rgb),${0.05+0.85*n/max})`,color:n/max>0.5?'white':'var(--text)'}} onClick={()=>setCell([i,j])}>{n}</button></td>)}</tr>)}</tbody></table></div></section><section className="card"><h3>Per-class report</h3><div className="table-scroll"><table><thead><tr><th>Class</th><th>Precision</th><th>Recall</th><th>F1</th></tr></thead><tbody>{result.labels.map((l:string,i:number)=><tr key={l}><td>{l}</td><td>{scores[i].precision.toFixed(3)}</td><td>{scores[i].recall.toFixed(3)}</td><td>{scores[i]['f1-score'].toFixed(3)}</td></tr>)}</tbody></table></div><p className="fine">{t("Zero division = 0. Macro-F1 lấy trung bình đều mỗi lớp.")}</p></section></div>{result.curves?.length>0&&<div className="grid-two"><section className="card"><h3>ROC · one-vs-rest</h3><Chart><LineChart><CartesianGrid stroke="#e8ede3"/><XAxis dataKey="fpr" type="number" domain={[0,1]} fontSize={10}/><YAxis domain={[0,1]} fontSize={10}/><Tooltip/>{result.curves.map((c:Any,i:number)=><Line key={c.label} data={c.fpr.map((fpr:number,j:number)=>({fpr,tpr:c.tpr[j]}))} dataKey="tpr" name={c.label+' · AUC '+c.auc.toFixed(3)} stroke={['var(--accent)','var(--accent-secondary)','var(--success)'][i%3]} dot={false}/>)}</LineChart></Chart><p className="fine">{t("Trục x: false positive rate · y: true positive rate. Chỉ hiện khi có scores và cả hai nhãn nhị phân.")}</p></section><section className="card"><h3>Precision-Recall · one-vs-rest</h3><Chart><LineChart><CartesianGrid stroke="#e8ede3"/><XAxis dataKey="recall" type="number" domain={[0,1]} fontSize={10}/><YAxis domain={[0,1]} fontSize={10}/><Tooltip/>{result.curves.map((c:Any,i:number)=><Line key={c.label} data={c.recall.map((recall:number,j:number)=>({recall,precision:c.precision[j]}))} dataKey="precision" name={c.label} stroke={['var(--accent)','var(--accent-secondary)','var(--success)'][i%3]} dot={false}/>)}</LineChart></Chart><p className="fine">{t("Mỗi lớp được so với các lớp còn lại. Không suy ROC từ hard labels.")}</p></section></div>}<section className="card"><div className="section-head"><h3>Prediction explorer</h3><select aria-label={t("Lọc dự đoán")} value={filter} onChange={e=>setFilter(e.target.value)}><option value="">{t("Tất cả dự đoán")}</option><option value="wrong">{t("Chỉ dự đoán sai")}</option></select></div><p className="fine">{t("Hiển thị tối đa 100 kết quả phù hợp. Confidence chưa được calibration.")}</p><div className="table-scroll"><table><thead><tr><th>Sample ID</th><th>{t("Nhãn thật")}</th><th>{t("Dự đoán")}</th><th>Confidence</th><th>{t("Kết quả")}</th></tr></thead><tbody>{preds.slice(0,100).map((p:Any)=><tr key={p.index}><td>{p.index}</td><td>{p.actual}</td><td>{p.predicted}</td><td>{(p.confidence*100).toFixed(1)}%</td><td>{p.correct?<span className="success-text">{t("Đúng")}</span>:<span className="error-text">{t("Nhầm")}</span>}</td></tr>)}</tbody></table></div></section></>}
function CodeView({draft,act,api}:Any){const [code,setCode]=useState('');return <section className="card"><div className="section-head"><h3><FileCode2 size={16}/>{t("Python · cấu hình đã phân giải")}</h3><button className="secondary" onClick={()=>act(async()=>setCode((await api('/graphs/code',draft)).code))}>{t('Xem code')}</button></div>{code?<pre>{code}</pre>:<p className="fine">{t("Xem cấu hình ánh xạ sang Python; code thực thi đầy đủ nằm trong bộ export sau training.")}</p>}</section>}
