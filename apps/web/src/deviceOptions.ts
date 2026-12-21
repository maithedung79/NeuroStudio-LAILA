export type DeviceOption = {value:string; label:string; disabled?:boolean};
export function acceleratorLabel(backend?:string):string {
  return ({cuda:'NVIDIA CUDA',rocm:'AMD ROCm',xpu:'Intel XPU',mps:'Apple Metal (MPS)',cpu:'CPU'} as Record<string,string>)[backend||'cpu'] || 'GPU';
}
export function trainingDeviceOptions(gpus:number[], current:string, profile?:string|null, backend?:string):DeviceOption[] {
  const choices:DeviceOption[]=[{value:'auto',label:'Auto'}];
  if(profile==='torch-gpu') {
    const prefix=backend==='rocm'?'rocm':backend==='xpu'?'xpu':'cuda';
    choices.push({value:prefix+':0',label:acceleratorLabel(backend)+' 0'});
  } else {
    choices.push({value:'cpu',label:'CPU'});
    if(profile!=='torch-cpu') {
      for(const index of gpus.length?gpus:[0]) choices.push({value:'cuda:'+index,label:'NVIDIA CUDA '+index});
      choices.push({value:'rocm:0',label:'AMD ROCm 0'},{value:'xpu:0',label:'Intel XPU 0'},{value:'mps',label:'Apple Metal (MPS)'});
    }
  }
  // Preserve a saved draft from another machine until the user chooses a device.
  if(!choices.some(item=>item.value===current))choices.push({value:current,label:current,disabled:true});
  return choices;
}
