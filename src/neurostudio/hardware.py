"""Read accelerator inventory without importing the ML runtime."""
import csv
import io
from pathlib import Path
import platform
import subprocess
import sys
import json
from .setup import recommend_profile


def hardware_inventory():
    try:
        result=subprocess.run(['nvidia-smi','--query-gpu=index,name,memory.total,driver_version,compute_cap','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=5)
        gpus=[]
        for row in csv.reader(io.StringIO(result.stdout)):
            if len(row)!=5:continue
            index,name,memory,driver,capability=[part.strip() for part in row]
            gpus.append(dict(index=int(index),name=name,memory_mb=int(memory),driver=driver,capability=capability,backend='cuda'))
        profile=recommend_profile('\n'.join(f"{g['capability']},{g['driver']}" for g in gpus))
        if gpus:
            return dict(gpus=gpus,recommended_profile=profile,error=None)
    except (OSError,subprocess.SubprocessError,ValueError):
        pass
    if sys.platform=='darwin' and platform.machine().lower() in {'arm64','aarch64'}:
        return dict(gpus=[dict(index=0,name='Apple Silicon GPU',backend='mps')],recommended_profile='mps',error=None)
    gpus=[]
    if sys.platform=='linux':
        for directory in sorted(Path('/sys/class/drm').glob('card[0-9]*/device')):
            try:
                vendor=(directory/'vendor').read_text().strip().lower()
                backend={'0x1002':'rocm','0x8086':'xpu'}.get(vendor)
                if not backend:continue
                name=(directory/'product_name').read_text().strip() if (directory/'product_name').is_file() else 'AMD GPU' if backend=='rocm' else 'Intel GPU'
                memory=int((directory/'mem_info_vram_total').read_text())//1024**2 if (directory/'mem_info_vram_total').is_file() else None
                gpus.append(dict(index=sum(item['backend']==backend for item in gpus),name=name,backend=backend,memory_mb=memory))
            except (OSError,ValueError):continue
    elif sys.platform=='win32':
        try:
            result=subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command','Get-CimInstance Win32_VideoController | Select-Object Name,PNPDeviceID,AdapterRAM | ConvertTo-Json -Compress'],capture_output=True,text=True,check=True,timeout=5)
            entries=json.loads(result.stdout)
            for item in entries if isinstance(entries,list) else [entries]:
                vendor=str(item.get('PNPDeviceID','')).upper()
                backend='rocm' if 'VEN_1002' in vendor else 'xpu' if 'VEN_8086' in vendor else None
                if backend:gpus.append(dict(index=sum(g['backend']==backend for g in gpus),name=item.get('Name') or backend,backend=backend))
        except (OSError,ValueError,TypeError,subprocess.SubprocessError):pass
    supported=('rocm','xpu') if sys.platform=='linux' else ('xpu',)
    preferred=next((name for name in supported if any(g['backend']==name for g in gpus)),'cpu')
    error=None
    if preferred=='cpu' and sys.platform!='linux' and any(g['backend']=='rocm' for g in gpus):
        error='AMD ROCm profile requires Linux. This system can use CPU.'
    return dict(gpus=gpus,recommended_profile=preferred,error=error)


def system_resources(*, include_gpu=True):
    import psutil
    memory=psutil.virtual_memory();gpus=[];error=None
    if include_gpu:
        try:
            result=subprocess.run(['nvidia-smi','--query-gpu=index,name,utilization.gpu,memory.used,memory.total','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=3)
            for row in csv.reader(io.StringIO(result.stdout)):
                if len(row)==5:
                    index,name,utilization,used,total=[v.strip() for v in row]
                    gpus.append(dict(index=int(index),name=name,utilization_percent=float(utilization),memory_used_mb=float(used),memory_total_mb=float(total)))
        except (OSError,ValueError,subprocess.SubprocessError) as e:error=str(e)
    return dict(cpu_percent=psutil.cpu_percent(interval=0.1),ram=dict(used_gb=round(memory.used/1024**3,2),total_gb=round(memory.total/1024**3,2),percent=memory.percent),gpus=gpus,gpu_error=error,scope='Whole machine; not attributed exclusively to Neuro Studio.')
