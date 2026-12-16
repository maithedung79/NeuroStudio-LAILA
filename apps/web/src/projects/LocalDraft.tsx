import { useEffect, useRef, useState } from 'react';
import { Copy, Download, Save } from 'lucide-react';
import { getLanguage } from '../i18n';
import { WorkspaceError } from '../auth/bootstrap/session';
import type { StudioApi } from '../auth/bootstrap/session';
import { Dialog } from './ProjectLibrary';
import type { SavedProject } from './ProjectLibrary';

type Project = SavedProject['project'];
type Draft = { id: string; revision: number; project: Project; edited: number };

const partitions = ['train', 'validation', 'test'] as const;

export function validSplit(data: Project['data']) {
  return partitions.every(key => data[key] > 0 && data[key] < 1) &&
    Math.abs(data.train + data.validation + data.test - 1) <= 1e-6;
}

function key(folder: string) {
  // Independent tabs can edit the same project. Do not share a single localStorage slot.
  return 'laila:personal-draft:v1:' + folder;
}

function clear(folder: string) {
  try {
    sessionStorage.removeItem(key(folder));
  } catch {
    // Browsers may disable storage. Saving to SQLite remains available.
  }
}

export function useLocalDraft(
  folder: string | undefined, record: SavedProject | null, project: Project | null, dirty: boolean,
) {
  const tracked = useRef<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  useEffect(() => {
    if (!folder) return;
    if (!dirty || !record || !project) {
      // Never remove a previous draft while the initial recovery dialog is mounting.
      if (tracked.current === folder) clear(folder);
      tracked.current = null;
      setUnavailable(false);
      return;
    }
    const item: Draft = { id: record.id, revision: record.revision, project, edited: Date.now() };
    try {
      sessionStorage.setItem(key(folder), JSON.stringify(item));
      tracked.current = folder;
      setUnavailable(false);
    } catch {
      // A stale partial edit must not masquerade as the most recent version.
      clear(folder);
      setUnavailable(true);
    }
  }, [folder, record, project, dirty]);
  return unavailable;
}

function read(folder: string, projects: SavedProject[]): Draft | null {
  try {
    const raw = sessionStorage.getItem(key(folder));
    if (!raw) return null;
    const item: Draft = JSON.parse(raw);
    if (typeof item.id !== 'string' || !Number.isSafeInteger(item.revision) || item.revision < 1 ||
        !Number.isFinite(item.edited) || typeof item.project?.name !== 'string' ||
        !item.project.data || !Array.isArray(item.project.graphs)) return null;
    const current = projects.find(p => p.id === item.id);
    if (JSON.stringify(current?.project) === JSON.stringify(item.project)) {
      clear(folder);
      return null;
    }
    return item;
  } catch {
    return null;
  }
}

export function LocalDraftRecovery({ folder, projects, api, copyName, open, download }: {
  folder: string;
  projects: SavedProject[];
  api: StudioApi;
  copyName: (name: string) => string;
  open: (entry: SavedProject) => void;
  download: (name: string, project: Project) => void;
}) {
  const [item, setItem] = useState(() => read(folder, projects));
  const [repairSplit] = useState(() => item && !validSplit(item.project.data));
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!item) return null;
  const en = getLanguage() === 'en';
  const current = projects.find(p => p.id === item.id);
  const changed = conflict || current?.revision !== item.revision;
  const invalid = !validSplit(item.project.data);
  const discard = () => {
    if (!busy && window.confirm(en ? 'Discard this unsaved draft?' : 'Bỏ bản nháp chưa lưu này?')) {
      clear(folder);
      setItem(null);
    }
  };
  const recover = async (copy: boolean) => {
    if (busy || invalid || (changed && !copy)) return;
    setBusy(true);
    setFailed(false);
    try {
      const entry = copy
        ? await api('/projects', { ...item.project, name: copyName(item.project.name) })
        : await api('/projects/' + item.id, { revision: item.revision, project: item.project }, 'PUT');
      clear(folder);
      setItem(null);
      open(entry);
    } catch (error) {
      if (!copy && error instanceof WorkspaceError && [404, 409].includes(error.status)) setConflict(true);
      else setFailed(true);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog title={en ? 'Recover unsaved work' : 'Khôi phục bản nháp'} close={discard} locked={busy}>
      <strong className="dialog-project">{item.project.name} · v{item.revision}</strong>
      <p>{en ? 'Last edited in this tab' : 'Lần sửa cuối trong tab này'} · {new Date(item.edited).toLocaleString(en ? 'en-GB' : 'vi-VN')}</p>
      {changed && <p role="status">{en
        ? 'The original changed or was moved to trash. Save a copy to keep both versions.'
        : 'Bản gốc đã thay đổi hoặc đã vào thùng rác. Hãy lưu bản sao để giữ cả hai.'}</p>}
      {repairSplit && <>
        <p role="status">{en
          ? 'Set positive split percentages totalling 100% before saving.'
          : 'Chỉnh từng tỷ lệ chia lớn hơn 0% và tổng bằng 100% trước khi lưu.'}</p>
        <div className="form-grid">{partitions.map(key => <label key={key}>{key} %
          <input type="number" min={1} max={98} disabled={busy}
            value={Math.round(item.project.data[key] * 100)}
            onChange={event => {
              const data = { ...item.project.data, [key]: Number(event.target.value) / 100 };
              setItem({ ...item, project: { ...item.project, data } });
            }} />
        </label>)}</div>
      </>}
      {failed && <p role="alert">{en ? 'Could not save. Retry or download the JSON.' : 'Chưa lưu được. Thử lại hoặc tải tệp JSON.'}</p>}
      <div className="dialog-buttons">
        <button className="text-btn" disabled={busy} onClick={discard}>{en ? 'Discard' : 'Bỏ bản nháp'}</button>
        <button className="secondary" onClick={() => download('LAILA-draft.json', item.project)}>
          <Download size={16}/>{en ? 'Download JSON' : 'Tải JSON'}
        </button>
        <button className={changed ? 'primary' : 'secondary'} disabled={busy || invalid} onClick={() => void recover(true)}>
          <Copy size={16}/>{en ? 'Save a copy' : 'Lưu thành bản sao'}
        </button>
        {!changed && <button className="primary" disabled={busy || invalid} onClick={() => void recover(false)}>
          <Save size={16}/>{en ? 'Save to project' : 'Lưu vào dự án'}
        </button>}
      </div>
    </Dialog>
  );
}
