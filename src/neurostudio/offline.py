"""Create a same-platform offline application with managed Python and hashed wheels."""
from pathlib import Path
import hashlib,json,os,platform,re,shutil,subprocess,sys,tempfile,zipfile
from .build_info import get_build_info
from .util import atomic_json,file_hash


def local_requirements(text):
    from urllib.parse import unquote,urlparse
    def replace(match):
        name,url=match.group(1),match.group(2);version=unquote(Path(urlparse(url).path).name).split('-')[1]
        return name+'=='+version
    return re.sub(r'([A-Za-z0-9_-]+) @ (https://[^\s;]+)',replace,text)


def build_offline(destination,profile='tabular',control=lambda:None,emit=lambda *args:None):
    if profile not in ['tabular','analysis','cpu']:raise ValueError('OFFLINE_PROFILE: Choose tabular, analysis or cpu.')
    if platform.machine().lower() not in ['x86_64','amd64']:raise ValueError('OFFLINE_PLATFORM: x86-64 required.')
    requested = Path(destination).absolute()
    if requested.is_symlink() or requested.is_junction() or (
        requested.exists() and (not requested.is_dir() or any(requested.iterdir()))
    ):
        raise ValueError("OFFLINE_DESTINATION: Hãy chọn tên mới hoặc thư mục trống.")
    target = requested.with_suffix(".zip")
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"OFFLINE_EXISTS: {target.name}")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(f"OFFLINE_PERMISSION: Không thể tạo thư mục {target.parent}.") from exc
    package=Path(__file__).parent
    uv=Path(os.environ.get('NEUROSTUDIO_UV') or shutil.which('uv') or '')
    if not uv.is_file():raise ValueError('OFFLINE_UV: uv executable is unavailable.')
    # The requested path belongs to the caller. Only the private staging tree
    # can be removed on failure, cancellation or a concurrent publication.
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".laila-offline-") as staging:
        dest = Path(staging) / "bundle"
        dest.mkdir()
        pending = Path(staging) / "bundle.zip"
        wheels=dest/'wheels';wheels.mkdir(exist_ok=True);tools=dest/'tools';tools.mkdir(exist_ok=True);shutil.copy2(uv,tools/('uv.exe' if os.name=='nt' else 'uv'))
        base_locks=[package/'core-runtime.lock',package/'engine-base.lock']
        if profile=='cpu':base_locks.append(package/'torch-cpu.lock')
        locks=[*base_locks,*([package/'engine-analysis.lock'] if profile=='analysis' else [])]
        requirements='\n'.join(local_requirements(p.read_text(encoding='utf-8')) for p in locks);(dest/'requirements.lock').write_text(requirements, encoding='utf-8')
        def command(args):
            control();emit('log',dict(message='Preparing offline dependency files. This may take several minutes.'))
            subprocess.run(args,check=True);control()
        download=[str(uv),'run','--no-project','--python','3.12','--with','pip==25.1.1','python','-m','pip','download','--only-binary=:all:','--require-hashes','--dest',str(wheels)]
        for lock in base_locks:download+=['-r',str(lock)]
        command(download)
        if profile=='analysis':
            command([str(uv),'run','--no-project','--python','3.12','--with','pip==25.1.1','python','-m','pip','download','--no-deps','--only-binary=:all:','--require-hashes','--dest',str(wheels),'-r',str(package/'engine-analysis.lock')])
        # Recent uv versions also publish interpreter links in the user's PATH.
        # The pinned 0.7 launcher predates both this behaviour and --no-bin.
        install = [str(uv), "python", "install"]
        help_text = subprocess.check_output([*install, "--help"], text=True, errors="replace")
        if "--no-bin" in help_text:
            install.append("--no-bin")
        command([*install, "3.12", "--install-dir", str(tools / "python")])
        app=dest/'app'/'neurostudio';shutil.copytree(package,app,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        (dest/'offline_bootstrap.py').write_text('''from pathlib import Path
import hashlib,json,os,platform,shutil,subprocess,sys,tempfile
root=Path(__file__).resolve().parent
manifest=json.loads((root/'OFFLINE_MANIFEST.json').read_text(encoding='utf-8'))
if manifest['platform']!=sys.platform:raise SystemExit(f"OFFLINE_PLATFORM: Gói offline này dành cho {manifest['platform']}, không khớp hệ điều hành hiện tại ({sys.platform}).")
bundle_arch=(manifest.get('architecture') or '').lower()
host_arch=platform.machine().lower()
if bundle_arch and (bundle_arch in {'x86_64','amd64'})!=(host_arch in {'x86_64','amd64'}):
    raise SystemExit(f"OFFLINE_PLATFORM: Gói offline này dành cho kiến trúc {manifest.get('architecture')}, không khớp máy hiện tại ({platform.machine()}).")
def check_hash(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024**2),b''):digest.update(block)
    return digest.hexdigest()
for name,expected in manifest['files'].items():
    path=root/name
    if not path.is_file():raise SystemExit('OFFLINE_MISSING_FILE: Thiếu tệp trong bộ cài giải nén: '+name+'. Hãy giải nén lại toàn bộ ZIP.')
    if check_hash(path)!=expected:raise SystemExit('OFFLINE_CHECKSUM: Tệp không khớp SHA-256: '+name+'. Kiểm tra SHA-256 của ZIP và giải nén lại.')
uv=root/'tools'/('uv.exe' if os.name=='nt' else 'uv')
python=root/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
marker=root/'.venv'/'offline-ready'
identity=check_hash(root/'OFFLINE_MANIFEST.json')
if marker.exists() and (not python.exists() or marker.read_text(encoding='utf-8')!=identity):
    raise SystemExit('OFFLINE_UPGRADE: Giải nén gói mới vào thư mục trống. Khi nâng cấp, mở kho sao chép riêng; giữ cặp ứng dụng cũ và kho cũ để quay lui.')
if not python.exists() or not marker.exists():
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".laila-write-") as probe:
            probe.write(b"ok")
    except OSError as exc:
        raise SystemExit(f"OFFLINE_PERMISSION: Không có quyền ghi vào {root}. Hãy giải nén ZIP sang thư mục người dùng có quyền ghi rồi thử lại. ({exc})")
    if shutil.disk_usage(root).free<512*1024**2:
        raise SystemExit('DISK_FULL: Cần tối thiểu 512 MB trống để khởi tạo môi trường offline. Hãy giải phóng dung lượng đĩa rồi thử lại.')
env=dict(os.environ);env.update(UV_OFFLINE='1',UV_PYTHON_DOWNLOADS='never',UV_NO_INDEX='1',UV_FIND_LINKS=str(root/'wheels'))
if not python.exists():subprocess.run([str(uv),'venv',str(root/'.venv'),'--python',sys.executable],env=env,check=True)
if not marker.exists():
    install_cmd=[str(uv),'pip','install','--python',str(python),'--no-index','--find-links',str(root/'wheels'),'-r',str(root/'requirements.lock'),'--require-hashes']
    if manifest.get('profile')=='analysis':install_cmd.append('--no-deps')
    subprocess.run(install_cmd,env=env,check=True)
    marker.write_text(identity,encoding='utf-8')
env['PYTHONPATH']=str(root/'app');env['NEUROSTUDIO_ENGINE_PYTHON']=str(python);env['NEUROSTUDIO_UV']=str(uv)
maintenance=sys.argv[1:2]==['--maintenance']
module='neurostudio.maintenance' if maintenance else 'neurostudio.launcher'
arguments=sys.argv[2:] if maintenance else sys.argv[1:]
command=[str(python),*(['-B'] if maintenance else []),'-m',module,*arguments]
raise SystemExit(subprocess.call(command,env=env))
''', encoding='utf-8')
        (dest/'Start Offline.sh').write_text('''#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
chmod +x "$root/tools/uv"
python="$(find "$root/tools/python" -type f -name python3.12 -print -quit)"
if [[ -z "$python" ]]; then echo "Bundled Python is missing"; exit 1; fi
chmod +x "$python"
exec "$python" "$root/offline_bootstrap.py" "$@"
''', encoding='utf-8', newline='\n')
        (dest/'Start Offline.ps1').write_text('''$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Get-ChildItem -LiteralPath (Join-Path $root 'tools\\python') -Filter python.exe -Recurse | Select-Object -First 1
if (!$python) { throw 'Bundled Python is missing' }
& $python.FullName (Join-Path $root 'offline_bootstrap.py') @args
exit $LASTEXITCODE
''', encoding='utf-8', newline='\r\n')
        (dest/'Start Offline.cmd').write_text('@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start Offline.ps1" %*\r\n', encoding='utf-8', newline='')
        (dest / "Start Local.sh").write_text(
            '#!/usr/bin/env bash\nset -euo pipefail\n'
            'exec bash "$(dirname -- "${BASH_SOURCE[0]}")/Start Offline.sh" --local "$@"\n',
            encoding="utf-8",
            newline="\n",
        )
        (dest / "Start Local.cmd").write_text(
            '@echo off\r\nset PYTHONUTF8=1\r\n"%~dp0Start Offline.cmd" --local %*\r\n',
            encoding="utf-8",
            newline="",
        )
        (dest/'README.txt').write_text('Neuro Studio offline bundle\nBuilt for '+sys.platform+' '+platform.machine()+', profile '+profile+'.\nPersonal workspace without sign-in: bash "Start Local.sh" (Linux) or open "Start Local.cmd" (Windows).\nAccounts: bash "Start Offline.sh" (Linux) or open "Start Offline.cmd" (Windows).\nPython, application, uv and selected dependency wheels are included. No Node or online package index is needed.\nModel weights and datasets are excluded: download/import them before going offline. GPU profiles and pretrained-model caches are not included in this bundle.\nFor upgrades keep the old app with the old workspace; open a restored COPY with the new app.\n\n'+(package/'static'/'upgrade-guide.txt').read_text(encoding='utf-8'), encoding='utf-8')
        build=get_build_info()
        files={p.relative_to(dest).as_posix():file_hash(p) for p in dest.rglob('*') if p.is_file() and p.name!='OFFLINE_MANIFEST.json' and p.suffix!='.pyc' and '__pycache__' not in p.parts}
        atomic_json(dest/'OFFLINE_MANIFEST.json',dict(platform=sys.platform,architecture=platform.machine(),profile=profile,build=build,files=files))
        with zipfile.ZipFile(pending,'w',zipfile.ZIP_DEFLATED) as z:
            for p in dest.rglob('*'):
                control()
                if p.is_file() and p.suffix!='.pyc' and '__pycache__' not in p.parts:z.write(p,p.relative_to(dest).as_posix())
        pending.chmod(0o600)
        digest = file_hash(pending)
        size = pending.stat().st_size
        control()
        # Windows rename is exclusive, POSIX rename would replace the winner.
        # Never expose a partially copied archive on filesystems without links.
        try:
            if os.name == "nt":
                pending.rename(target)
            else:
                os.link(pending, target)
        except FileExistsError as exc:
            raise FileExistsError(f"OFFLINE_EXISTS: {target.name}") from exc
        return dict(path=str(target), sha256=digest, bytes=size, platform=sys.platform,
                    architecture=platform.machine(), profile=profile, build=build)
