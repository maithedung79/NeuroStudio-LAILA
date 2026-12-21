const testModule='node:test' as string;
const assertModule='node:assert/strict' as string;
const {test}=await import(testModule);
const {default:assert}=await import(assertModule);
import {acceleratorLabel,trainingDeviceOptions} from './deviceOptions.js';

test('native choices expose each supported backend and preserve unavailable drafts',()=>{
  const options=trainingDeviceOptions([0,1],'cuda:4');
  for(const device of ['auto','cpu','cuda:0','cuda:1','rocm:0','xpu:0','mps'])assert(options.some(x=>x.value===device&&!x.disabled));
  assert(options.find(x=>x.value==='cuda:4')?.disabled);
  assert.equal(acceleratorLabel('rocm'),'AMD ROCm');
});
test('isolated GPU choices are limited to assigned ordinal zero',()=>{
  for(const backend of ['cuda','rocm','xpu']) {
    const options=trainingDeviceOptions([0,1,2],'mps','torch-gpu',backend);
    assert.deepEqual(options.filter(x=>!x.disabled).map(x=>x.value),['auto',backend+':0']);
    assert(options.find(x=>x.value==='mps')?.disabled);
  }
  assert.deepEqual(trainingDeviceOptions([],'auto','torch-cpu').map(x=>x.value),['auto','cpu']);
});
