import { useEffect, useRef } from 'react';
import {acceleratorLabel} from './deviceOptions';
import {
  Activity,
  BookOpen,
  BookOpenCheck,
  ChevronRight,
  CircleHelp,
  Cpu,
  Database,
  FolderOpen,
  GitBranch,
  Globe2,
  Layers3,
  Menu,
  Settings2,
  ShieldCheck,
  UserRound,
  X,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { AuthUser } from './auth/client/types';
import type { Preferences } from './auth/bootstrap/SessionGate';
import { initials } from './auth/AccountSettings';
import { AppearanceSwitch } from './AppearanceSwitch';
import { getLanguage } from './i18n';

type NavProps = {
  user: AuthUser | null;
  labs: { name: string; en: string; icon: LucideIcon }[];
  page: string;
  lab: number;
  navigate: (page: string) => void;
  setLab: (index: number) => void;
  count: number;
  disabled: boolean;
};

function Navigation({ user, labs, page, lab, navigate, setLab, count, disabled }: NavProps) {
  const en = getLanguage() === 'en';
  function link(id: string, Icon: LucideIcon, label: string) {
    return (
      <button
        className={'nav ' + (page === id ? 'chosen' : '')}
        aria-current={page === id ? 'page' : undefined}
        onClick={() => navigate(id)}
      >
        <Icon size={18} />
        {label}
        {id === 'home' && <span className="count">{count}</span>}
      </button>
    );
  }
  return (
    <nav className="sidebar" aria-label={en ? 'Workspace' : 'Không gian làm việc'}>
      <button className="brand" onClick={() => navigate('home')}>
        <span className="brand-icon">
          <GitBranch size={25} />
        </span>
        <span>
          Neuro<span className="brand-light"> Studio</span>
          <small>BY LAILA</small>
        </span>
      </button>
      <div className="workspace-label">
        {en ? 'WORKSPACE' : 'KHÔNG GIAN'}
        <span>{user ? (en ? 'Private' : 'Cá nhân') : 'Local'}</span>
      </div>
      {link('home', FolderOpen, en ? 'My projects' : 'Dự án của tôi')}
      <div className="nav-heading">{en ? 'VISUAL STUDIO' : 'PHÒNG THÍ NGHIỆM'}</div>
      {labs.map((entry, i) => (
        <button
          key={entry.en}
          disabled={disabled}
          aria-current={page === 'studio' && lab === i ? 'page' : undefined}
          className={'nav ' + (page === 'studio' && lab === i ? 'chosen' : '')}
          onClick={() => {
            setLab(i);
            navigate('studio');
          }}
        >
          <entry.icon size={18} />
          <span>{en ? entry.en : entry.name}</span>
          <span className="step">0{i + 1}</span>
        </button>
      ))}
      {link('tasks', Layers3, en ? 'Task Studio' : 'Bài toán chuyên sâu')}
      {link('exploration', Database, en ? 'Explore data' : 'Khám phá dữ liệu')}
      <div className="nav-heading">{en ? 'EXPLORE' : 'KHÁM PHÁ'}</div>
      {link('learn', BookOpenCheck, en ? 'Learn with LAILA' : 'Học cùng LAILA')}
      {link('monitor', Activity, en ? 'Task manager' : 'Quản lý tác vụ')}
      {link(
        'setup',
        user ? Cpu : Settings2,
        user ? (en ? 'Environment' : 'Môi trường') : en ? 'System & setup' : 'Máy & cài đặt',
      )}
      {link('guide', BookOpen, en ? 'User guide' : 'Hướng dẫn')}
      {link('privacy', ShieldCheck, en ? 'Privacy & data' : 'Quyền riêng tư')}
      {link('about', CircleHelp, en ? 'About LAILA' : 'Về LAILA')}
      <div className="sidebar-bottom">
        {user ? (
          <button
            className={'nav nav-user ' + (page === 'account' ? 'chosen' : '')}
            onClick={() => navigate('account')}
          >
            <UserRound size={17} />
            <span>{user.display_name}</span>
            <ChevronRight size={15} />
          </button>
        ) : (
          <div className="local-card">
            <ShieldCheck size={15} /> {en ? 'Local workspace' : 'Không gian cục bộ'}
          </div>
        )}
      </div>
    </nav>
  );
}

export function WorkspaceNav(props: NavProps) {
  return (
    <div className="desktop-nav">
      <Navigation {...props} />
    </div>
  );
}

export function WorkspaceHeader({
  prefs,
  nav,
  name,
  device,
}: {
  prefs: Preferences;
  nav: NavProps;
  name?: string;
  device: string;
}) {
  const { user, page, navigate } = nav;
  const { language, setLanguage, theme, setTheme } = prefs;
  const en = language === 'en';
  const drawer = useRef<HTMLDialogElement>(null);
  const menu = useRef<HTMLButtonElement>(null);
  const labels: Record<string, string> = {
    studio: name ?? 'Studio',
    setup: user ? (en ? 'Environment' : 'Môi trường') : (en ? 'Local setup' : 'Cài đặt cục bộ'),
    tasks: 'Task Studio',
    learn: en ? 'Learn with LAILA' : 'Học cùng LAILA',
    guide: en ? 'User guide' : 'Hướng dẫn',
    privacy: en ? 'Privacy & data policy' : 'Quyền riêng tư & dữ liệu',
    account: en ? 'My account' : 'Tài khoản của tôi',
    about: en ? 'About LAILA' : 'Về LAILA',
    monitor: en ? 'Task manager' : 'Quản lý tác vụ',
    exploration: en ? 'Explore data' : 'Khám phá dữ liệu',
    home: en ? 'Projects' : 'Dự án',
  };
  useEffect(() => {
    function closeWide() {
      if (window.innerWidth > 900) drawer.current?.close();
    }
    window.addEventListener('resize', closeWide);
    return () => window.removeEventListener('resize', closeWide);
  }, []);
  return (
    <header className="topbar">
      <button
        ref={menu}
        className="icon-btn open-drawer"
        aria-haspopup="dialog"
        aria-label={en ? 'Open navigation' : 'Mở menu'}
        onClick={() => drawer.current?.showModal()}
      >
        <Menu size={22} />
      </button>
      <dialog
        ref={drawer}
        className="nav-drawer"
        aria-label={en ? 'Navigation' : 'Điều hướng'}
        onClick={(e) => {
          if (e.target === drawer.current) drawer.current.close();
        }}
        onClose={() => menu.current?.focus()}
      >
        <button
          className="icon-btn close-drawer"
          aria-label={en ? 'Close navigation' : 'Đóng menu'}
          onClick={() => drawer.current?.close()}
        >
          <X size={20} />
        </button>
        <Navigation
          {...nav}
          navigate={(next) => {
            drawer.current?.close();
            navigate(next);
          }}
        />
      </dialog>
      <div className="breadcrumb">
        <button onClick={() => navigate('home')}>{en ? 'Workspace' : 'Không gian làm việc'}</button>
        <ChevronRight size={13} />
        <span>{labels[page]}</span>
      </div>
      <div className="top-actions">
        <button
          className="language-toggle"
          aria-label={en ? 'Đổi sang tiếng Việt' : 'Switch to English'}
          onClick={() => setLanguage(en ? 'vi' : 'en')}
        >
          <Globe2 size={15} />
          <span>{en ? 'English' : 'Tiếng Việt'}</span>
          <b>{en ? 'EN' : 'VI'}</b>
        </button>
        <AppearanceSwitch value={theme} onChange={setTheme} />
        <button className="hardware" onClick={() => navigate('setup')}>
          <Cpu size={14} />
          {device}
        </button>
        {user ? (
          <button
            className="avatar"
            aria-label={labels.account}
            title={user.display_name}
            onClick={() => navigate('account')}
          >
            {initials(user)}
          </button>
        ) : (
          <button className="icon-btn" aria-label={labels.guide} onClick={() => navigate('guide')}>
            <CircleHelp size={18} />
          </button>
        )}
      </div>
    </header>
  );
}

export function Environment({
  system,
}: {
  system: { worker_mode?: string; engine_ready: boolean; engine_torch: boolean; engine_nlp: boolean; torch_version?: string; accelerator_backend?:string; gpu_memory_limit_mib?:number|null; gpu_fallback_reason?:string|null };
}) {
  const en = getLanguage() === 'en';
  const isolated = system.worker_mode === 'docker-cpu'||system.worker_mode==='docker-gpu';
  return (
    <div className="content environment-page">
      <div className="eyebrow">NEURO STUDIO</div>
      <h1>{en ? 'Training environment' : 'Môi trường huấn luyện'}</h1>
      <p className="subtitle">
        {isolated
          ? (en ? 'Each tabular job runs in a separate container without network access.' : 'Mỗi tác vụ dữ liệu bảng chạy trong một container riêng và không kết nối mạng.')
          : en
          ? 'The server runs your projects with the tools below.'
          : 'Máy chủ dùng các công cụ dưới đây để chạy dự án của bạn.'}
      </p>
      <section className="card">
        {isolated&&<p className="worker-accelerator">{acceleratorLabel(system.accelerator_backend)}{system.gpu_memory_limit_mib?` · ${system.gpu_memory_limit_mib} MiB`:''}</p>}
        {system.gpu_fallback_reason&&<p role="status">{en?'No compatible GPU passed the runtime check. This worker is using CPU.':'Chưa có GPU tương thích vượt qua kiểm tra runtime. Worker đang dùng CPU.'}</p>}
        {[
          ['scikit-learn · Iris, Diabetes, CSV', system.engine_ready],
          ['PyTorch ' + (system.torch_version || ''), system.engine_torch],
          ['Transformers · PEFT', system.engine_nlp],
        ].map(([label, enabled], index) => (
          <div className="column-stat" key={String(label)}>
            <strong>{label}</strong>
            <span className={'pill ' + (enabled ? 'mint' : '')}>
              {enabled ? (en ? 'Ready' : 'Sẵn sàng') : isolated
                ? (index === 0 ? (en ? 'Offline' : 'Tạm dừng') : (en ? 'Unavailable' : 'Không hỗ trợ'))
                : en ? 'Not installed' : 'Chưa cài đặt'}
            </span>
          </div>
        ))}
        <p>
          {isolated
            ? (en ? 'This server supports built-in models for tabular data. Contact the operator if the worker stays offline.'
                  : 'Máy chủ hỗ trợ mô hình có sẵn cho dữ liệu bảng. Nếu worker dừng lâu, hãy báo cho người quản lý.')
            : en
            ? 'To install an engine on your own computer, stop the server, start Neuro Studio with --local and open System & setup. On a shared server, contact the operator.'
            : 'Nếu dùng máy cá nhân, hãy dừng máy chủ, chạy Neuro Studio với --local rồi vào Máy & cài đặt để cài thêm công cụ. Nếu dùng máy chủ chung, hãy liên hệ người quản lý.'}
        </p>
      </section>
    </div>
  );
}
