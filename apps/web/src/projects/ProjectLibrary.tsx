import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import {
  ArrowRight,
  Check,
  Copy,
  Download,
  FolderOpen,
  History,
  Layers3,
  Leaf,
  RotateCcw,
  Search,
  Trash2,
  Upload,
  X,
  ChartNoAxesCombined,
} from 'lucide-react';
import { getLanguage } from '../i18n';
import type { StudioApi } from '../auth/bootstrap/session';
import { WorkspaceError } from '../auth/bootstrap/session';
import './projects.css';

type Project = {
  name: string;
  backend: string;
  task: string;
  data: { dataset_id: string; train: number; validation: number; test: number };
  graphs: { kind: string; nodes: { type: string }[] }[];
};
export type SavedProject = { id: string; revision: number; project: Project; updated: number };
type Version = { name: string; revision: number; created: number };
type Trash = { name: string; id: string; deleted: number };

function date(value: number) {
  return new Date(value * 1000).toLocaleString(getLanguage() === 'vi' ? 'vi-VN' : 'en-GB', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function searchKey(text: string) {
  return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/g, 'd').trim();
}

export function Dialog({
  title,
  close,
  children,
  locked = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  locked?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const element = dialog.current!;
    element.showModal();
    return () => {
      element.close();
      if (previous && previous.isConnected) previous.focus();
    };
  }, []);
  return (
    <dialog
      className="library-dialog"
      ref={dialog}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        if (!locked) close();
      }}
      onClick={(event) => {
        if (!locked && event.target === dialog.current) close();
      }}
    >
      <section>
        <div className="dialog-title">
          <h2>{title}</h2>
          <button
            className="icon-btn"
            disabled={locked}
            onClick={close}
            aria-label={getLanguage() === 'en' ? 'Close' : 'Đóng'}
          >
            <X size={18} />
          </button>
        </div>
        {children}
      </section>
    </dialog>
  );
}

export function RenameProject({
  initialName,
  close,
  apply,
}: {
  initialName: string;
  close: () => void;
  apply: (name: string) => void;
}) {
  const en = getLanguage() === 'en';
  const [name, setName] = useState(initialName);
  const input = useRef<HTMLInputElement>(null);
  const next = name.trim();
  const length = Array.from(next).length;
  const error =
    length < 1
      ? en
        ? 'Enter a project name.'
        : 'Hãy nhập tên dự án.'
      : length > 120
        ? en
          ? 'Use up to 120 characters.'
          : 'Tên dự án dài tối đa 120 ký tự.'
        : '';
  useEffect(() => {
    input.current?.focus();
    input.current?.select();
  }, []);
  return (
    <Dialog title={en ? 'Rename project' : 'Đổi tên dự án'} close={close}>
      <form
        className="project-name-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (!error) apply(next);
        }}
      >
        <label htmlFor="project-name">{en ? 'Project name' : 'Tên dự án'}</label>
        <input
          id="project-name"
          ref={input}
          required
          value={name}
          onChange={(event) => setName(event.target.value)}
          aria-invalid={!!error}
          aria-describedby="name-info"
        />
        <div id="name-info">
          <span role="alert">{error}</span>
          <span>{length} / 120</span>
        </div>
        <div className="dialog-buttons">
          <button className="secondary" type="button" onClick={close}>
            {en ? 'Cancel' : 'Hủy'}
          </button>
          <button type="submit" className="primary" disabled={!!error || next === initialName}>
            <Check size={16} />
            {en ? 'Rename' : 'Đổi tên'}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function TrashProject({
  name,
  busy,
  error,
  remove,
  close,
}: {
  name: string;
  busy: boolean;
  error: string;
  remove: () => void;
  close: () => void;
}) {
  const en = getLanguage() === 'en';
  return (
    <Dialog title={en ? 'Move project to trash?' : 'Chuyển dự án vào thùng rác?'} locked={busy} close={close}>
      <strong className="dialog-project">{name}</strong>
      <p>
        {en
          ? 'You can restore the project with its runs and data. Wait for queued or running jobs to finish first.'
          : 'Bạn có thể khôi phục dự án cùng dữ liệu và lịch sử chạy. Nếu còn tác vụ đang chạy hoặc chờ, hãy đợi tác vụ kết thúc.'}
      </p>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      <div className="dialog-buttons">
        <button className="secondary" disabled={busy} onClick={close}>
          {en ? 'Keep project' : 'Giữ dự án'}
        </button>
        <button className="primary destructive" disabled={busy} onClick={remove}>
          <Trash2 size={15} />
          {en ? 'Move to trash' : 'Chuyển vào thùng rác'}
        </button>
      </div>
    </Dialog>
  );
}

export function ProjectLibrary({
  projects,
  trash,
  busy,
  select,
  remove,
  duplicate,
  history,
  restore,
  importProject,
}: {
  projects: SavedProject[];
  trash: Trash[];
  busy: boolean;
  select: (id: string) => void;
  remove: (entry: SavedProject) => void;
  duplicate: (entry: SavedProject) => void;
  history: (entry: SavedProject) => void;
  restore: (id: string) => Promise<void>;
  importProject: () => void;
}) {
  const [query, setQuery] = useState('');
  const [count, setCount] = useState(5);
  const [showTrash, setShowTrash] = useState(false);
  const en = getLanguage() === 'en';
  const matches = projects.filter((p) => searchKey(p.project.name).includes(searchKey(query)));
  const title = en ? 'Recent projects' : 'Dự án gần đây';
  const importLabel = en ? 'Import JSON' : 'Nhập JSON';
  const trashLabel = en ? 'Trash' : 'Thùng rác';
  const searchLabel = en ? 'Search by project name' : 'Tìm theo tên dự án';
  return (
    <section className="project-library" aria-label={title}>
      <div className="library-tools">
        {projects.length > 0 && <h2>{title}</h2>}
        <div className="library-buttons">
          <button className="secondary" disabled={busy} onClick={importProject}>
            <Upload size={15} />
            {importLabel}
          </button>
          <button className="secondary" disabled={busy} onClick={() => setShowTrash(true)}>
            <Trash2 size={15} />
            {trashLabel} <span>{trash.length}</span>
          </button>
        </div>
      </div>
      {projects.length > 0 && (
        <div className="library-list">
          <div className="project-search">
            <Search size={17} />
            <input
              type="search"
              aria-label={searchLabel}
              placeholder={searchLabel}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setCount(5);
              }}
            />
            <small aria-live="polite">
              {matches.length} / {projects.length}
            </small>
          </div>
          {matches.slice(0, count).map((entry) => {
            const p = entry.project;
            const torch = p.backend === 'torch';
            const regression = p.task === 'regression';
            const Icon = torch ? Layers3 : regression ? ChartNoAxesCombined : Leaf;
            return (
              <div className="library-row" key={entry.id}>
                <button className="open-project" disabled={busy} onClick={() => select(entry.id)}>
                  <span className={'project-type ' + (torch ? 'images' : regression ? 'regression' : '')}>
                    <Icon size={19} />
                  </span>
                  <span className="library-name">
                    <strong>{p.name}</strong>
                    <small>
                      {torch ? 'PyTorch' : 'scikit-learn'} ·{' '}
                      {regression ? (en ? 'Regression' : 'Hồi quy') : en ? 'Classification' : 'Phân loại'} · v
                      {entry.revision}
                    </small>
                  </span>
                  <span className="library-time">{date(entry.updated)}</span>
                  <ArrowRight size={16} />
                </button>
                <div className="library-actions">
                  <button
                    className="icon-btn"
                    title={en ? 'Duplicate' : 'Nhân bản'}
                    disabled={busy}
                    onClick={() => duplicate(entry)}
                    aria-label={(en ? 'Duplicate ' : 'Nhân bản ') + p.name}
                  >
                    <Copy size={17} />
                    <span>{en ? 'Duplicate' : 'Nhân bản'}</span>
                  </button>
                  <button
                    className="icon-btn"
                    title={en ? 'Version history' : 'Lịch sử phiên bản'}
                    disabled={busy}
                    onClick={() => history(entry)}
                    aria-label={(en ? 'Version history ' : 'Lịch sử phiên bản ') + p.name}
                  >
                    <History size={18} />
                    <span>{en ? 'History' : 'Lịch sử'}</span>
                  </button>
                  <button
                    className="icon-btn danger"
                    title={en ? 'Delete' : 'Xóa'}
                    disabled={busy}
                    onClick={() => remove(entry)}
                    aria-label={(en ? 'Delete project ' : 'Xóa dự án ') + p.name}
                  >
                    <Trash2 size={17} />
                    <span>{en ? 'Delete' : 'Xóa'}</span>
                  </button>
                </div>
              </div>
            );
          })}
          {matches.length === 0 && (
            <div className="library-empty" role="status">
              <FolderOpen size={23} />
              <p>{en ? 'No projects match your search.' : 'Không tìm thấy dự án phù hợp.'}</p>
              <button className="text-btn" onClick={() => setQuery('')}>
                {en ? 'Clear search' : 'Xóa tìm kiếm'}
              </button>
            </div>
          )}
          {matches.length > count && (
            <button className="text-btn show-more" onClick={() => setCount(count + 10)}>
              {en ? 'Show more projects' : 'Xem thêm dự án'}
            </button>
          )}
        </div>
      )}
      {showTrash && (
        <Dialog title={trashLabel} close={() => setShowTrash(false)}>
          {trash.length ? (
            trash.map((entry) => (
              <div key={entry.id} className="trashed-project">
                <div>
                  <strong>{entry.name}</strong>
                  <small>{date(entry.deleted)}</small>
                </div>
                <button
                  className="secondary"
                  disabled={busy}
                  onClick={() => {
                    setShowTrash(false);
                    setQuery('');
                    void restore(entry.id);
                  }}
                >
                  <RotateCcw size={15} />
                  {en ? 'Restore' : 'Khôi phục'}
                </button>
              </div>
            ))
          ) : (
            <p>{en ? 'Trash is empty.' : 'Thùng rác đang trống.'}</p>
          )}
        </Dialog>
      )}
    </section>
  );
}

export function VersionHistory({
  source,
  api,
  close,
  restored,
  download,
  datasets = [],
}: {
  source: SavedProject;
  api: StudioApi;
  close: () => void;
  restored: (project: SavedProject) => void;
  download: (name: string, project: Project) => void;
  datasets?: { id: string; name: string }[];
}) {
  const en = getLanguage() === 'en';
  const path = '/projects/' + source.id + '/versions';
  const [entries, setEntries] = useState<Version[]>([]);
  const [selected, setSelected] = useState<SavedProject | null>(null);
  const [pending, setPending] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const latest = entries[0]?.revision;
  const request = useRef(0);
  const errorText = en ? 'Could not load this version. Try again.' : 'Không tải được phiên bản. Hãy thử lại.';

  useEffect(() => {
    const ticket = ++request.current;
    setError('');
    setSelected(null);
    setEntries([]);
    api<Version[]>(path)
      .then((versions: Version[]) => {
        if (ticket !== request.current) return;
        setEntries(versions);
        if (!versions.length) setError(errorText);
        else if (!refresh && versions[0].revision !== source.revision) setConflict(true);
        else void preview(versions[0]);
      })
      .catch(() => {
        if (ticket === request.current) setError(errorText);
      });
    return () => {
      request.current++;
    };
  }, [path, refresh]);

  async function preview(version: Version) {
    const ticket = ++request.current;
    setError('');
    setSelected(null);
    try {
      const result = await api<SavedProject>(path + '/' + version.revision);
      if (ticket === request.current) setSelected(result);
    } catch {
      if (ticket === request.current) setError(errorText);
    }
  }

  async function restore() {
    if (!selected || selected.revision === latest || pending || conflict) return;
    setPending(true);
    setError('');
    try {
      const result = await api<SavedProject>(path + '/' + selected.revision + '/restore', { revision: latest });
      restored(result);
    } catch (error) {
      if (error instanceof WorkspaceError && error.status === 409) setConflict(true);
      else setError(en ? 'Unable to restore this version.' : 'Không thể khôi phục phiên bản này.');
    } finally {
      setPending(false);
    }
  }

  const model = selected?.project.graphs.find((graph) => graph.kind === 'model');
  return (
    <Dialog title={en ? 'Version history' : 'Lịch sử phiên bản'} close={close} locked={pending}>
      <strong className="dialog-project">{source.project.name}</strong>
      {conflict || error ? (
        <div className="version-conflict">
          <p role="alert">
            {error ||
              (en
                ? 'This project has changed in another tab. Reload the history before restoring.'
                : 'Dự án đã thay đổi ở tab khác. Hãy tải lại lịch sử trước khi khôi phục.')}
          </p>
          <button
            className="secondary"
            onClick={() => {
              setConflict(false);
              setRefresh((value) => value + 1);
            }}
          >
            {en ? 'Reload history' : 'Tải lại lịch sử'}
          </button>
        </div>
      ) : (
        <>
          <div className="version-list">
            {entries.map((row) => (
              <button
                key={row.revision}
                onClick={() => preview(row)}
                aria-pressed={selected?.revision === row.revision}
                disabled={pending}
              >
                <span>v{row.revision}</span>
                <span>
                  <strong>{row.name}</strong>
                  <small>{date(row.created)}</small>
                </span>
                {latest === row.revision && <small>{en ? 'Current' : 'Hiện tại'}</small>}
                {selected?.revision === row.revision && <Check size={16} />}
              </button>
            ))}
          </div>
          {selected ? (
            <div className="version-info">
              <div>
                <strong>{selected.project.backend === 'torch' ? 'PyTorch' : model?.nodes[0]?.type}</strong>
                <small>
                  {datasets.find((d) => d.id === selected.project.data.dataset_id)?.name ||
                    selected.project.data.dataset_id}{' '}
                  · {selected.project.graphs.reduce((n, graph) => n + graph.nodes.length, 0)}{' '}
                  {en ? 'blocks' : 'khối'}
                </small>
              </div>
              <button
                className="text-btn"
                onClick={() => download('NeuroStudio-v' + selected.revision + '.json', selected.project)}
              >
                <Download size={15} />
                JSON
              </button>
            </div>
          ) : (
            <p role="status">{en ? 'Loading…' : 'Đang tải…'}</p>
          )}
          <p className="fine">
            {en
              ? 'Restoring creates a new version and keeps all previous revisions.'
              : 'Khôi phục sẽ tạo một phiên bản mới. Mọi phiên bản trước đó được giữ nguyên.'}
          </p>
          <div className="dialog-buttons">
            <button className="secondary" disabled={pending} onClick={close}>
              {en ? 'Cancel' : 'Hủy'}
            </button>
            <button
              className="primary"
              onClick={restore}
              disabled={pending || !selected || selected.revision === latest}
            >
              <RotateCcw size={15} />
              {en ? 'Restore version' : 'Khôi phục phiên bản'}
            </button>
          </div>
        </>
      )}
    </Dialog>
  );
}
