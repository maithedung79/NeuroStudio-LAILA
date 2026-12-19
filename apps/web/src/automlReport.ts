type Scalar = string | number | boolean | null;
type Candidate = {candidate_id:string; family:string; parameters:Record<string,Scalar>};
type Fold = {fold:number; score:number; train_count:number; validation_count:number; train_hash:string; validation_hash:string};
export type AutomlTrial = Candidate & {state:string; mean:number|null; std:number|null; folds:Fold[]; elapsed_seconds:number};
export interface AutomlReport {
  schema_version:1;
  plan:{schema_version:1; source_run:string; plan_hash:string; seed:number; dataset_hash:string; split_hash:string;
    metric:string; folds:number; budget_seconds:number; candidates:Candidate[]};
  candidates:AutomlTrial[]; best:AutomlTrial|null; reason:string; elapsed_seconds:number;
  completed_folds:number; versions:Record<string,string>;
}
const object = (value:unknown): value is Record<string,unknown> => !!value && typeof value==='object' && !Array.isArray(value);
const finite = (value:unknown): value is number => typeof value==='number' && Number.isFinite(value);
const nonnegative = (value:unknown): value is number => finite(value) && value>=0;
const integer = (value:unknown): value is number => nonnegative(value) && Number.isInteger(value);
const hash = (value:unknown) => typeof value==='string' && /^[a-f0-9]{64}$/.test(value);
const candidate = (value:unknown): value is Candidate & Record<string,unknown> => object(value)
  && typeof value.candidate_id==='string' && /^[a-f0-9]{16}$/.test(value.candidate_id)
  && typeof value.family==='string' && object(value.parameters)
  && Object.values(value.parameters).every(item=>item===null||typeof item==='string'||typeof item==='boolean'||finite(item));

/** Disk contents and reports from another build must be checked before render/export. */
export function isAutomlReport(value:unknown): value is AutomlReport {
  if(!object(value)||value.schema_version!==1||!object(value.plan))return false;
  const plan=value.plan;
  if(plan.schema_version!==1||typeof plan.source_run!=='string'||!/^[a-f0-9]{32}$/.test(plan.source_run)
    ||!hash(plan.plan_hash)||!hash(plan.dataset_hash)||!hash(plan.split_hash)||!integer(plan.seed)
    ||!integer(plan.folds)||plan.folds<2||plan.folds>5||!nonnegative(plan.budget_seconds)
    ||typeof plan.metric!=='string'||!Array.isArray(plan.candidates)||!plan.candidates.every(candidate))return false;
  if(!Array.isArray(value.candidates)||!nonnegative(value.elapsed_seconds)||!integer(value.completed_folds)
    ||typeof value.reason!=='string'||!object(value.versions)
    ||!['numpy','pandas','scikit-learn'].every(key=>typeof (value.versions as Record<string,unknown>)[key]==='string'))return false;
  const count=plan.folds;
  function trial(item:unknown): item is AutomlTrial {
    if(!candidate(item)||!nonnegative(item.elapsed_seconds)||typeof item.state!=='string'
      ||!['RUNNING','PARTIAL','FAILED','COMPLETED'].includes(item.state)||!Array.isArray(item.folds)
      ||!(item.mean===null||finite(item.mean))||!(item.std===null||nonnegative(item.std)))return false;
    const seen=new Set<number>();
    for(const fold of item.folds){
      if(!object(fold)||!integer(fold.fold)||fold.fold<1||fold.fold>count||seen.has(fold.fold)
        ||!finite(fold.score)||!integer(fold.train_count)||fold.train_count<1||!integer(fold.validation_count)||fold.validation_count<1
        ||!hash(fold.train_hash)||!hash(fold.validation_hash))return false;
      seen.add(fold.fold);
    }
    return item.state!=='COMPLETED'||(seen.size===count&&finite(item.mean)&&nonnegative(item.std));
  }
  if(!value.candidates.every(trial)||new Set(value.candidates.map(item=>item.candidate_id)).size!==value.candidates.length)return false;
  if(value.best!==null){
    if(!trial(value.best)||value.best.state!=='COMPLETED')return false;
    const best=value.best;
    if(!value.candidates.some(item=>item.candidate_id===best.candidate_id&&item.state==='COMPLETED'&&item.mean===best.mean))return false;
  }
  return true;
}
