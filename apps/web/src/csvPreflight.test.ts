import type { Project } from './types/project.js';
import { csvCheckKey } from './csvPreflight.js';
const testModule = 'node:test' as string;
const assertModule = 'node:assert/strict' as string;
const { test } = await import(testModule);
const { default: assert } = await import(assertModule);
test('CSV confirmation follows source and data settings, while model duration can change', () => {
  const project = {task:'classification', classes:2, data:{dataset_id:'csv',target:'answer',features:['x'],train:.7,validation:.15,test:.15},training:{seed:42,epochs:10}} as Project;
  const dataset = {id:'csv',kind:'csv' as const,name:'sample',hash:'original'};
  const key = csvCheckKey(project,dataset,'workspace','project');
  assert.equal(csvCheckKey({...project,training:{...project.training,epochs:20}},dataset,'workspace','project'),key);
  assert.notEqual(csvCheckKey(project,{...dataset,hash:'changed'},'workspace','project'),key);
  assert.notEqual(csvCheckKey(project,dataset,'other','project'),key);
  assert.notEqual(csvCheckKey(project,dataset,'workspace','other'),key);
  assert.notEqual(csvCheckKey({...project,data:{...project.data,target:'x'}},dataset,'workspace','project'),key);
  assert.notEqual(csvCheckKey({...project,training:{...project.training,seed:1}},dataset,'workspace','project'),key);
});
