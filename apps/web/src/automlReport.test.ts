import {isAutomlReport} from './automlReport.js';
const testModule='node:test' as string;
const assertModule='node:assert/strict' as string;
const {test}=await import(testModule);
const {default:assert}=await import(assertModule);
function report(){
  const candidate={candidate_id:'a'.repeat(16),family:'DecisionTree',parameters:{max_depth:3}};
  const trial={...candidate,state:'COMPLETED',mean:1,std:0,elapsed_seconds:1,folds:[1,2].map(fold=>({fold,score:1,train_count:40,validation_count:20,train_hash:'b'.repeat(64),validation_hash:'c'.repeat(64)}))};
  return {schema_version:1,plan:{schema_version:1,source_run:'d'.repeat(32),plan_hash:'e'.repeat(64),seed:42,dataset_hash:'f'.repeat(64),split_hash:'1'.repeat(64),metric:'accuracy_mean',folds:2,budget_seconds:30,candidates:[candidate]},
    candidates:[trial],best:{...trial},reason:'COMPLETED',elapsed_seconds:2,completed_folds:2,versions:{numpy:'2.2.6',pandas:'2.2.3','scikit-learn':'1.6.1'}};
}
test('completed and interrupted AutoML reports remain readable; extra private fields are not required',()=>{
  assert.equal(isAutomlReport(report()),true);
  const partial=report();partial.reason='INTERRUPTED';
  assert.equal(isAutomlReport(partial),true);
  assert.equal(isAutomlReport({...report(),secret_note:'not part of export'}),true);
});
test('unknown or malformed reports never reach rendering, ranking or export',()=>{
  const good=report();
  for(const broken of [null,{}, {...good,schema_version:99}, {...good,plan:null}, {...good,candidates:null}, {...good,versions:null},
    {...good,elapsed_seconds:NaN}, {...good,candidates:[{...good.candidates[0],elapsed_seconds:null}]},
    {...good,candidates:[{...good.candidates[0],folds:[]}]}, {...good,best:{...good.best,candidate_id:'9'.repeat(16)}},
    {...good,candidates:[{...good.candidates[0],folds:[good.candidates[0].folds[0],good.candidates[0].folds[0]]}]}]){
    assert.equal(isAutomlReport(broken),false);
  }
});
