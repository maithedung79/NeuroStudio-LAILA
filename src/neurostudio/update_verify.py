"""Read-only verification of an offline release using a pre-existing trust file."""
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import platform
import re
import stat
import sys
import unicodedata
import zipfile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .build_info import get_build_info

MAX_METADATA = 65536
MAX_EXPANDED = 32 * 1024**3


class UpdateError(ValueError):
    pass


class Release(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    schema_version: Literal[1]
    product: Literal['NeuroStudio-LAILA']
    version: str = Field(min_length=1,max_length=80,pattern=r'^[a-zA-Z0-9.+-]+$')
    build_id: str = Field(min_length=1,max_length=120,pattern=r'^[a-zA-Z0-9.+-]+$')
    content_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    git_sha: str | None = Field(default=None,pattern=r'^[a-f0-9]{7,40}$')
    release_sequence: int = Field(ge=1)
    platform: Literal['linux','win32']
    architecture: Literal['x86_64','AMD64','amd64']
    profile: Literal['tabular','analysis','cpu']
    bytes: int = Field(gt=0,le=64*1024**3)
    sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    key_id: str = Field(min_length=1,max_length=80,pattern=r'^[a-zA-Z0-9_.-]+$')


class Trust(BaseModel):
    model_config = ConfigDict(extra='forbid',strict=True)
    schema_version: Literal[1]
    keys: dict[str,str] = Field(max_length=100)
    revoked: list[str] = Field(default_factory=list,max_length=100)
    minimum_sequence: int = Field(default=0,ge=0)


def unique_object(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise UpdateError('UPDATE_DUPLICATE_KEY')
        result[key] = value
    return result


def read_metadata(path):
    path = Path(path)
    if path.is_symlink() or path.is_junction():
        raise UpdateError('UPDATE_METADATA_LINK')
    with path.open('rb') as stream:
        raw = stream.read(MAX_METADATA+1)
    if len(raw)>MAX_METADATA:
        raise UpdateError('UPDATE_METADATA_SIZE')
    return raw


def parse_json(raw):
    return json.loads(raw,object_pairs_hook=unique_object)


def stream_hash(stream):
    hasher = hashlib.sha256()
    for block in iter(lambda: stream.read(1024**2),b''):
        hasher.update(block)
    return hasher.hexdigest()


def safe_members(archive, *, case_sensitive=None):
    if case_sensitive is None:
        case_sensitive = os.name != "nt"
    members = archive.infolist()
    if not members or len(members)>100000 or sum(item.file_size for item in members)>MAX_EXPANDED:
        raise UpdateError('UPDATE_EXPANDED_LIMIT')
    seen = set()
    allowed = {'OFFLINE_MANIFEST.json','requirements.lock','offline_bootstrap.py','README.txt','Start Local.sh','Start Local.cmd','Start Offline.sh','Start Offline.cmd','Start Offline.ps1'}
    allowed.update({'Start LAILA Client.sh', 'Start LAILA Client.cmd', 'Start LAILA Client.ps1'})
    for item in members:
        name = item.filename
        parts = PurePosixPath(name).parts
        normal = unicodedata.normalize('NFC',name)
        if not case_sensitive:
            normal = normal.casefold()
        if (not parts or name.startswith('/') or '\\' in name or len(name)>1024 or any(ord(char)<32 for char in name)
            or any(part in {'','..','.'} or ':' in part or part.endswith((' ','.')) or PureWindowsPath(part).is_reserved() for part in name.split('/'))
            or normal in seen or item.is_dir() or stat.S_ISLNK(item.external_attr>>16)
            or stat.S_IFMT(item.external_attr>>16) not in {0,stat.S_IFREG}
            or item.flag_bits&1 or item.compress_type not in {zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED}
            or item.file_size>8*1024**3 or item.file_size/max(1,item.compress_size)>1000):
            raise UpdateError('UPDATE_ARCHIVE_ENTRY')
        if name not in allowed and parts[0] not in {'app','tools','wheels'}:
            raise UpdateError('UPDATE_ARCHIVE_SCOPE')
        seen.add(normal)
    return members


def verify_update(bundle, release_file, signature_file, trust_file, *, profile, current_sequence, host_platform=None, host_arch=None):
    """Verify signature, platform, sequence and all ZIP members without executing code."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    raw = read_metadata(release_file)
    release = Release.model_validate(parse_json(raw))
    trust = Trust.model_validate(parse_json(read_metadata(trust_file)))
    if release.key_id in trust.revoked:
        raise UpdateError('UPDATE_KEY_REVOKED')
    if release.key_id not in trust.keys:
        raise UpdateError('UPDATE_KEY_UNKNOWN')
    try:
        public = base64.b64decode(trust.keys[release.key_id],validate=True)
        signature = read_metadata(signature_file)
        if len(public)!=32 or len(signature)!=64:
            raise ValueError()
        Ed25519PublicKey.from_public_bytes(public).verify(signature,raw)
    except (ValueError,InvalidSignature) as exc:
        raise UpdateError('UPDATE_SIGNATURE') from exc
    host_platform = host_platform or sys.platform
    host_arch = host_arch or platform.machine()
    if release.platform!=host_platform or host_arch.lower() not in {'amd64','x86_64'}:
        raise UpdateError('UPDATE_PLATFORM')
    if release.profile!=profile:
        raise UpdateError('UPDATE_PROFILE')
    if type(current_sequence) is not int or current_sequence<0:
        raise UpdateError('UPDATE_SEQUENCE')
    current = get_build_info()
    if (release.release_sequence<=current_sequence and release.build_id!=current['build_id']) or release.release_sequence<trust.minimum_sequence:
        raise UpdateError('UPDATE_OLD_RELEASE')
    path = Path(bundle)
    if path.is_symlink() or path.is_junction():
        raise UpdateError('UPDATE_ARCHIVE_LINK')
    with path.open('rb') as stream:
        if os.fstat(stream.fileno()).st_size!=release.bytes:
            raise UpdateError('UPDATE_SIZE')
        if stream_hash(stream)!=release.sha256:
            raise UpdateError('UPDATE_CHECKSUM')
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            members = safe_members(archive, case_sensitive=release.platform!='win32')
            info = archive.getinfo('OFFLINE_MANIFEST.json')
            if info.file_size>16*1024**2:
                raise UpdateError('UPDATE_INNER_MANIFEST')
            inner = parse_json(archive.read(info))
            build = inner.get('build') or {}
            if (inner.get('platform')!=release.platform or inner.get('architecture','').lower() not in {'x86_64','amd64'} or inner.get('profile')!=release.profile
                or any(build.get(key)!=getattr(release,key) for key in ['version','build_id','content_sha256','git_sha'])):
                raise UpdateError('UPDATE_INNER_IDENTITY')
            files = inner.get('files')
            if not isinstance(files,dict) or set(files)!={item.filename for item in members if item.filename!='OFFLINE_MANIFEST.json'}:
                raise UpdateError('UPDATE_INNER_FILES')
            if any(not isinstance(value,str) or not re.fullmatch('[a-f0-9]{64}',value) for value in files.values()):
                raise UpdateError('UPDATE_INNER_FILES')
            identity = hashlib.sha256()
            prefix = 'app/neurostudio/'
            for name in sorted(files):
                if not name.startswith(prefix):
                    continue
                relative = name[len(prefix):]
                if relative == '_build_meta.json' or '__pycache__' in relative.split('/') or relative.endswith('.pyc'):
                    continue
                if Path(relative).suffix in {'.py','.lock','.json'} or relative.startswith('static/'):
                    identity.update(relative.encode('utf-8') + b'\0' + files[name].encode('ascii') + b'\n')
            if identity.hexdigest() != release.content_sha256 or release.build_id != release.version+'+'+release.content_sha256[:12]:
                raise UpdateError('UPDATE_BUILD_IDENTITY')
            for name,expected in files.items():
                if not isinstance(expected,str) or not re.fullmatch('[a-f0-9]{64}',expected):
                    raise UpdateError('UPDATE_INNER_FILES')
                with archive.open(name) as member:
                    if stream_hash(member)!=expected:
                        raise UpdateError('UPDATE_INNER_CHECKSUM')
        stream.seek(0)
        if stream_hash(stream)!=release.sha256:
            raise UpdateError('UPDATE_CHANGED_DURING_VERIFY')
    current = get_build_info()
    return dict(schema_version=1,status='already_installed' if release.build_id==current['build_id'] else 'verified',
                code='UPDATE_ALREADY_INSTALLED' if release.build_id==current['build_id'] else 'UPDATE_VERIFIED',
                current_build_id=current['build_id'],target_build_id=release.build_id,profile=release.profile,
                sha256=release.sha256,bytes=release.bytes,release_sequence=release.release_sequence)
