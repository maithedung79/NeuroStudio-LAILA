import { classMinorityRatio, helpSuggestions, type HelpFacts, type HelpId } from './contextHelp.js';
const testModule='node:test' as string;
const assertModule='node:assert/strict' as string;
const {test}=await import(testModule);
const {default:assert}=await import(assertModule);
test('large continuous targets never compute class imbalance or overflow arguments', () => {
  const counts = Object.fromEntries(Array.from({length: 180000}, (_, index) => [String(index), 1]));
  assert.equal(classMinorityRatio('regression', counts), undefined);
  assert.equal(classMinorityRatio('classification', counts), 1);
  assert.equal(classMinorityRatio('classification', {common: 100, rare: 5}), .05);
});
const cases:Array<[HelpId,HelpFacts,HelpFacts]>=[
  ['target',{screen:'data',targetMissing:1},{screen:'data',targetMissing:0,targetExists:true}],
  ['features',{screen:'data',featureCount:0},{screen:'data',featureCount:1}],
  ['missing-inputs',{screen:'data',missingInputs:2},{screen:'data',missingInputs:0}],
  ['duplicates',{screen:'data',duplicates:1},{screen:'data',duplicates:0}],
  ['imbalance',{screen:'data',task:'classification',minorityRatio:.1},{screen:'data',task:'regression',minorityRatio:.1}],
  ['waiting',{screen:'training',active:true,hasMetric:false},{screen:'training',active:true,hasMetric:true}],
  ['comparison',{screen:'evaluation',comparisonReason:'SPLIT_MISMATCH'},{screen:'evaluation'}],
  ['backup',{screen:'setup'},{screen:'other'}],
];
for(const [id,yes,no] of cases)test(id+' uses facts with positive, negative and missing inputs',()=>{
  assert.ok(helpSuggestions(yes).includes(id));
  assert.ok(!helpSuggestions(no).includes(id));
  assert.ok(!helpSuggestions({screen:'other'}).includes(id));
});
test('missing feature values do not become missing targets and blockers remain first',()=>{
  assert.deepEqual(helpSuggestions({screen:'data',missingInputs:2,targetMissing:0,targetExists:true}),['missing-inputs']);
  assert.deepEqual(helpSuggestions({screen:'data',targetMissing:1,featureCount:0,duplicates:2,missingInputs:3}),['target','features','duplicates','missing-inputs']);
  assert.deepEqual(helpSuggestions({screen:'data',loading:true,targetMissing:10,featureCount:0}),[]);
});
