import React from 'react';
import type { MutableRefObject, RefObject } from 'react';
import { BookOpen, Cpu, FolderOpen, Upload } from 'lucide-react';
import type { AuthUser } from '../auth/client/types';
import type { StudioApi } from '../auth/bootstrap/session';
import { DatasetLibrary } from '../DatasetLibrary';
import { DemoGallery } from '../DemoGallery';
import { t } from '../i18n';
import { ProjectLibrary } from '../projects/ProjectLibrary';
import { SplitImport } from '../SplitImport';
import type {
  DatasetDescriptor,
  DatasetProfile,
  Project,
  RunSummary,
  SavedProjectRecord,
  SystemStatus,
  TaskKind,
} from '../types';
import type { Act, Api } from './contracts';

export interface TrashedProjectItem {
  id: string;
  name: string;
  deleted: number;
}

export interface HomeWorkspaceProps {
  user: AuthUser | null;
  api: Api;
  studioApi: StudioApi;
  act: Act;
  txt: (vi: string, en: string) => string;
  projects: SavedProjectRecord[];
  trashed: TrashedProjectItem[];
  datasets: DatasetDescriptor[];
  jobs: RunSummary[];
  system: SystemStatus | null;
  page: string;
  busy: boolean;
  dirty: boolean;
  saving: boolean;
  conflict: boolean;
  importing: boolean;
  tabularOnly: boolean;
  torchEnabled?: boolean;
  workerOffline: boolean;
  templatesReady: boolean;
  draftRef: MutableRefObject<Project | null>;
  pageRef: MutableRefObject<string>;
  importRef: RefObject<HTMLInputElement | null>;
  folderRef: RefObject<HTMLInputElement | null>;
  projectImportRef: RefObject<HTMLInputElement | null>;
  navigate: (next: string) => void;
  setExplorationStart: (next: { id: string; target: string }) => void;
  buildImportedProject: (
    image: boolean,
    task: TaskKind,
    data: DatasetDescriptor,
    preview?: DatasetProfile | null,
    preferredTarget?: string,
  ) => Project;
  addAndOpen: (entry: SavedProjectRecord) => void;
  setProjects: React.Dispatch<React.SetStateAction<SavedProjectRecord[]>>;
  setProfile: React.Dispatch<React.SetStateAction<DatasetProfile | null>>;
  select: (id: string, targetLab?: number, targetRunId?: string) => Promise<unknown> | void;
  confirmDelete: (project: SavedProjectRecord) => void;
  restoreProject: (id: string) => Promise<void>;
  duplicate: (entry: SavedProjectRecord) => Promise<unknown>;
  showHistory: (entry: SavedProjectRecord) => Promise<unknown>;
  create: (name: string) => Promise<void>;
  uploadSplits: (data: FormData, image: boolean, task: string) => Promise<void>;
}

export function HomeWorkspace({
  user,
  api,
  studioApi,
  act,
  txt,
  projects,
  trashed,
  datasets,
  jobs,
  system,
  page,
  busy,
  dirty,
  saving,
  conflict,
  importing,
  tabularOnly,
  torchEnabled,
  workerOffline,
  draftRef,
  pageRef,
  importRef,
  folderRef,
  projectImportRef,
  navigate,
  setExplorationStart,
  buildImportedProject,
  addAndOpen,
  setProjects,
  setProfile,
  select,
  confirmDelete,
  restoreProject,
  duplicate,
  showHistory,
  create,
  uploadSplits,
  templatesReady,
}: HomeWorkspaceProps) {
  return (
    <>
      <div className="content home">
        <div className="eyebrow">NEURO STUDIO</div>
        <h1>{txt('Dự án học máy của bạn', 'Your machine learning projects')}</h1>
        <p className="subtitle">
          {projects.length
            ? txt('Tiếp tục một dự án hoặc bắt đầu từ mẫu mới.', 'Continue a project or start with a new template.')
            : txt('Chọn dự án mẫu đầu tiên hoặc nhập dữ liệu của bạn.', 'Choose your first template or import your own data.')}
        </p>
        {!projects.length && (
          <section className="card onboarding-guide" aria-label={txt('Hướng dẫn bắt đầu nhanh', 'Quick start guide')}>
            <div className="section-head">
              <h2>{txt('Bắt đầu nhanh trong 3 bước', 'Quick start in 3 steps')}</h2>
              <button className="text-btn" onClick={() => navigate('guide')}>
                <BookOpen size={15} />
                {txt('Xem hướng dẫn chi tiết', 'Open user guide')}
              </button>
            </div>
            <ol>
              <li>
                {txt(
                  'Chọn mẫu Iris (phân loại), Diabetes (hồi quy) hoặc nhập tệp CSV của bạn ở bên dưới.',
                  'Pick Iris (classification), Diabetes (regression), or import your own CSV below.',
                )}
              </li>
              <li>
                {txt(
                  'Kiểm tra cột nhãn, đặc trưng, cách chia tập và cấu hình mô hình trong Studio.',
                  'Inspect target, features, split ratios and model blocks in Studio.',
                )}
              </li>
              <li>
                {txt(
                  'Huấn luyện, so sánh nhiều cấu hình trên validation, dự đoán mẫu mới và xuất dự án Python độc lập.',
                  'Train, compare configurations on validation, predict new samples and export standalone Python.',
                )}
              </li>
            </ol>
          </section>
        )}
        {user && !workerOffline && system && !system.engine_ready && (
          <div className="banner warning">
            <Cpu size={18} />
            <span>
              {txt(
                'Bạn có thể tạo dự án ngay. Cần cài thêm thư viện trước khi huấn luyện.',
                'You can create projects now. Training needs an engine installed on the server.',
              )}
            </span>
            <button className="secondary" onClick={() => navigate('setup')}>
              {txt('Xem môi trường', 'View environment')}
            </button>
          </div>
        )}
        <DatasetLibrary
          api={studioApi}
          datasets={datasets}
          projects={projects}
          jobs={jobs}
          disabled={busy || dirty || saving || conflict}
          accountMode={!!user}
          tabularOnly={tabularOnly}
          offline={workerOffline}
          explore={(id, target) => {
            setExplorationStart({ id, target });
            navigate('exploration');
          }}
          create={(data, preview, target, task) =>
            act(async () => {
              const leaving = draftRef.current;
              const desc = data as DatasetDescriptor;
              const prof = preview as DatasetProfile;
              await api('/datasets/' + desc.id + '/verify');
              if (leaving !== draftRef.current || pageRef.current !== 'home') return;
              const config = buildImportedProject(false, task === 'regression' ? 'regression' : 'classification', desc, prof, target);
              config.name = Array.from(String(desc.name)).slice(0, 120).join('');
              const saved = await api<SavedProjectRecord>('/projects', config);
              if (leaving !== draftRef.current || pageRef.current !== 'home') {
                setProjects((prev) => [saved, ...prev]);
                return;
              }
              addAndOpen(saved);
              setProfile(prof);
            })
          }
        />
        <ProjectLibrary
          projects={projects}
          trash={trashed}
          busy={busy}
          select={select}
          remove={(entry) => confirmDelete(entry as SavedProjectRecord)}
          restore={restoreProject}
          duplicate={(entry) => duplicate(entry as SavedProjectRecord)}
          history={(entry) => showHistory(entry as SavedProjectRecord)}
          importProject={() => projectImportRef.current?.click()}
        />
        <DemoGallery tabularOnly={tabularOnly} torchEnabled={torchEnabled} onCreate={create} busy={busy || !templatesReady} />
        <section className="card custom-import">
          <div>
            <h2>{t('Dùng dữ liệu của bạn')}</h2>
            <p>
              {tabularOnly
                ? txt('Tải tệp CSV lên không gian làm việc của bạn.', 'Upload a CSV file to your workspace.')
                : user
                  ? txt('Tải CSV hoặc bộ ảnh lên máy chủ vào không gian làm việc của tài khoản.', 'Upload a CSV or image dataset to your workspace on the server.')
                  : t('Tạo dự án từ CSV hoặc bộ ảnh. Dữ liệu được nhập vào workspace và chỉ xử lý trên máy này.')}
            </p>
          </div>
          <div className="row">
            <button
              className="primary"
              disabled={busy || importing || workerOffline}
              onClick={() => {
                if (importRef.current) {
                  importRef.current.accept = '.csv';
                  importRef.current.click();
                }
              }}
            >
              <Upload size={16} />
              {t('Nhập CSV')}
            </button>
            {!tabularOnly && (
              <>
                <button
                  className="secondary"
                  disabled={busy || importing}
                  onClick={() => {
                    if (importRef.current) {
                      importRef.current.accept = '.zip';
                      importRef.current.click();
                    }
                  }}
                >
                  {t('Nhập ZIP ảnh')}
                </button>
                <button className="secondary" disabled={busy || importing} onClick={() => folderRef.current?.click()}>
                  <FolderOpen size={16} />
                  {t('Chọn thư mục ảnh')}
                </button>
              </>
            )}
          </div>
        </section>
      </div>
      {page === 'home' && (
        <div className="content">
          <SplitImport offline={workerOffline} disabled={busy || importing} tabularOnly={tabularOnly} onSubmit={uploadSplits} />
        </div>
      )}
    </>
  );
}
