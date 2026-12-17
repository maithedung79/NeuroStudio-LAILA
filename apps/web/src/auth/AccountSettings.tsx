import { useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Archive, Check, Download, KeyRound, LogOut, ShieldCheck, Upload, UserRound } from 'lucide-react';
import type { AuthMe, AuthUser } from './client/types';
import { WorkspaceError } from './bootstrap/session';
import type { WorkspaceSession } from './bootstrap/session';
import { getLanguage } from '../i18n';
import { downloadAccountDiagnostics } from '../PrivacyPolicy';
import { PasswordField } from './PasswordField';
import { SessionControls } from './SessionControls';
import { StoragePanel } from './StoragePanel';
import './account.css';

type Props = WorkspaceSession & {
  user: AuthUser;
  save: () => Promise<unknown>;
  reload: () => Promise<void>;
  onOpenPrivacy?: () => void;
};

export function initials(user: AuthUser) {
  const words = user.display_name.trim().split(/\s+/);
  const first = Array.from(words[0])[0];
  const last = words.length > 1 ? Array.from(words[words.length - 1])[0] : '';
  return (first + last).toLocaleUpperCase();
}

export function AccountSettings({ user, api, save, logout, updateProfile, passwordChanged, sessionEnded, reload, onOpenPrivacy }: Props) {
  const en = getLanguage() === 'en';
  const [pending, setPending] = useState(false);
  const [status, setStatus] = useState<{ section: string; message: string; error?: boolean } | null>(null);
  const [invalid, setInvalid] = useState<{ key: string; message: string } | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [importVersion, setImportVersion] = useState(0);
  const picker = useRef<HTMLInputElement>(null);
  const lock = useRef(false);

  function feedback(section: string) {
    return (
      status?.section === section && (
        <div
          role={status.error ? 'alert' : 'status'}
          className={status.error ? 'auth-banner-error' : 'auth-banner-status'}
        >
          {status.message}
        </div>
      )
    );
  }

  async function run(section: string, task: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setPending(true);
    setStatus(null);
    setInvalid(null);
    try {
      await task();
    } catch (error) {
      const archiveError = error instanceof WorkspaceError && error.message.startsWith('ACCOUNT_ARCHIVE');
      const message = error instanceof WorkspaceError && error.code === 'STORAGE_LIMIT'
        ? en ? 'Storage limit reached. Free up space in your account.' : error.message
        : error instanceof WorkspaceError && error.code === 'AUTH_RATE_LIMITED'
        ? en ? 'Too many requests. Please try again in a minute.' : error.message
        : archiveError
        ? en
          ? 'Choose a valid account ZIP exported by Neuro Studio.'
          : 'Chọn đúng tệp ZIP đã tải từ mục Tài khoản của Neuro Studio.'
        : error instanceof WorkspaceError
          ? error.message
          : en
            ? 'Check the connection and try again.'
            : 'Kiểm tra kết nối rồi thử lại.';
      setStatus({ section, message, error: true });
    } finally {
      setPending(false);
      lock.current = false;
    }
  }

  function changeName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const field = event.currentTarget.elements.namedItem('display_name') as HTMLInputElement;
    const name = field.value.trim();
    void run('profile', async () => {
      if (!name || Array.from(name).length > 80) {
        setInvalid({ key: 'display_name', message: en ? 'Use 1–80 characters.' : 'Hãy nhập từ 1 đến 80 ký tự.' });
        return field.focus();
      }
      const me = await api<AuthMe>('/auth/me', { display_name: name }, 'PATCH');
      updateProfile(me);
      field.value = me.user.display_name;
      setStatus({ section: 'profile', message: en ? 'Display name saved.' : 'Đã lưu tên hiển thị.' });
    });
  }

  function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const current = String(data.get('current_password'));
    const next = String(data.get('new_password'));
    function fail(key: string, message: string) {
      setInvalid({ key, message });
      (form.elements.namedItem(key) as HTMLInputElement).focus();
    }
    void run('password', async () => {
      if (!current.trim())
        return fail('current_password', en ? 'Enter your current password.' : 'Nhập mật khẩu hiện tại.');
      const length = Array.from(next).length;
      if (!next.trim() || length < 8 || length > 128)
        return fail('new_password', en ? 'Use 8–128 characters.' : 'Mật khẩu phải có từ 8 đến 128 ký tự.');
      if (current === next)
        return fail('new_password', en ? 'Choose a different password.' : 'Chọn mật khẩu khác mật khẩu hiện tại.');
      if (next !== data.get('confirmation'))
        return fail('confirmation', en ? 'Passwords do not match.' : 'Mật khẩu xác nhận chưa khớp.');
      await save();
      try {
        await api('/auth/password', { current_password: current, new_password: next });
        form.reset();
        passwordChanged();
      } catch (error) {
        if (error instanceof WorkspaceError && error.code === 'INCORRECT_PASSWORD') {
          return fail('current_password', en ? 'Incorrect current password.' : 'Mật khẩu hiện tại không đúng.');
        }
        throw error;
      }
    });
  }

  async function download() {
    await save();
    const blob = await api<Blob>('/account/export');
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'NeuroStudio-projects.zip';
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
  }

  async function importFile() {
    if (!file) return;
    await save();
    const form = new FormData();
    form.append('file', file);
    const { created, reconnect } = await api<{ created: number; reconnect?: boolean }>('/account/import', form);
    setFile(null);
    setImportVersion(version => version + 1);
    await reload();
    const notice = en ? 'Imported projects' : 'Số dự án đã nhập';
    const warning = reconnect
      ? en
        ? 'Select the missing datasets in Data Lab.'
        : 'Hãy chọn lại bộ dữ liệu còn thiếu trong mục Dữ liệu.'
      : '';
    setStatus({ section: 'data', message: notice + ' · ' + created + '. ' + warning });
  }

  async function downloadDiagnostics() {
    await downloadAccountDiagnostics(api);
    setStatus({
      section: 'diagnostics',
      message: en ? 'Anonymous diagnostics JSON downloaded.' : 'Đã tải tệp JSON chẩn đoán ẩn danh.',
    });
  }

  return (
    <div className="content account-settings">
      <div className="account-heading">
        <div>
          <div className="eyebrow">NEURO STUDIO</div>
          <h1>{en ? 'My account' : 'Tài khoản của tôi'}</h1>
        </div>
        <button
          className="secondary"
          disabled={pending}
          onClick={() =>
            run('logout', async () => {
              await save();
              await logout();
            })
          }
        >
          <LogOut size={16} />
          {en ? 'Sign out' : 'Đăng xuất'}
        </button>
      </div>
      {feedback('logout')}
      <div className="account-grid">
        <div>
          <section className="card">
            <h2>
              <UserRound size={19} />
              {en ? 'Profile' : 'Thông tin cá nhân'}
            </h2>
            <div className="identity">
              <span className="avatar">{initials(user)}</span>
              <div>
                <strong>@{user.username}</strong>
                <small>{user.email}</small>
              </div>
            </div>
            <form key={user.display_name} onSubmit={changeName} noValidate>
              <div className="auth-field">
                <label htmlFor="display_name">{en ? 'Display name' : 'Tên hiển thị'}</label>
                <input
                  id="display_name"
                  name="display_name"
                  required
                  autoComplete="name"
                  defaultValue={user.display_name}
                  aria-invalid={invalid?.key === 'display_name'}
                  aria-describedby={invalid?.key === 'display_name' ? 'name-error' : undefined}
                  onInput={() => {
                    setInvalid(null);
                    setStatus(null);
                  }}
                />
                {invalid?.key === 'display_name' && (
                  <span id="name-error" role="alert" className="auth-field-error">
                    {invalid.message}
                  </span>
                )}
              </div>
              {feedback('profile')}
              <button className="primary" disabled={pending}>
                <Check size={16} />
                {en ? 'Save name' : 'Lưu tên'}
              </button>
            </form>
          </section>
          <section className="card">
            <h2>
              <Archive size={19} />
              {en ? 'Personal data' : 'Dữ liệu cá nhân'}
            </h2>
            <p>
              {en
                ? 'Download the latest JSON configurations of active projects and your lesson progress. Datasets, models, run history, earlier versions and trash stay on the server.'
                : 'Tải cấu hình JSON mới nhất của các dự án đang dùng và tiến độ học. Tệp không chứa bộ dữ liệu, mô hình, lượt chạy, phiên bản cũ hay thùng rác.'}
            </p>
            <div className="row">
              <button type="button" className="secondary" disabled={pending} onClick={() => run('data', download)}>
                <Download size={16} />
                {en ? 'Download ZIP' : 'Tải tệp ZIP'}
              </button>
              <button
                type="button"
                className="secondary"
                disabled={pending}
                onClick={() => picker.current?.click()}
              >
                <Upload size={16} />
                {en ? 'Import ZIP' : 'Nhập tệp ZIP'}
              </button>
              <input
                type="file"
                accept=".zip"
                hidden
                ref={picker}
                onChange={(event) => {
                  setFile(event.target.files?.[0] ?? null);
                  setStatus(null);
                  event.target.value = '';
                }}
              />
            </div>
            {file && (
              <div className="import-confirm">
                <strong>{file.name}</strong>
                <p>
                  {en
                    ? 'Import as new projects and keep completed lessons. You may need to reconnect your datasets.'
                    : 'Mỗi cấu hình sẽ tạo một dự án mới. Các bài học đã hoàn thành được giữ nguyên. Bạn có thể cần chọn lại dữ liệu.'}
                </p>
                <div className="row">
                  <button className="primary" disabled={pending} onClick={() => run('data', importFile)}>
                    {en ? 'Confirm import' : 'Xác nhận nhập'}
                  </button>
                  <button className="text-btn" disabled={pending} onClick={() => setFile(null)}>
                    {en ? 'Cancel' : 'Hủy'}
                  </button>
                </div>
              </div>
            )}
            {feedback('data')}
          </section>
          <SessionControls user={user} api={api} save={save} sessionEnded={sessionEnded} disabled={pending}/>
        </div>
        <div>
        <section className="card">
          <h2>
            <KeyRound size={19} />
            {en ? 'Change password' : 'Đổi mật khẩu'}
          </h2>
          <p>
            {en
              ? 'Use 8–128 characters. Changing your password signs you out on all devices.'
              : 'Mật khẩu cần từ 8 đến 128 ký tự. Sau khi đổi, bạn sẽ đăng xuất trên mọi thiết bị.'}
          </p>
          <form
            onSubmit={changePassword}
            noValidate
            onInput={() => {
              setInvalid(null);
              setStatus(null);
            }}
          >
            {[
              ['current_password', en ? 'Current password' : 'Mật khẩu hiện tại'],
              ['new_password', en ? 'New password' : 'Mật khẩu mới'],
              ['confirmation', en ? 'Confirm new password' : 'Xác nhận mật khẩu mới'],
            ].map(([key, label]) => (
              <PasswordField
                key={key}
                name={key}
                label={label}
                error={invalid?.key === key ? invalid.message : undefined}
              />
            ))}
            {feedback('password')}
            <button className="primary" disabled={pending}>
              {en ? 'Change password' : 'Đổi mật khẩu'}
            </button>
          </form>
        </section>
        <StoragePanel key={importVersion} api={api} reload={reload} disabled={pending}/>
        <section className="card privacy-diagnostics">
          <h2>
            <ShieldCheck size={19} />
            {en ? 'Privacy & anonymous diagnostics' : 'Quyền riêng tư & chẩn đoán ẩn danh'}
          </h2>
          <p>
            {en
              ? 'Review how account data is stored and erased, or download a redacted JSON summary for support (no server paths, emails, tokens, raw data, or other accounts).'
              : 'Xem chính sách lưu/xóa dữ liệu tài khoản hoặc tải JSON chẩn đoán ẩn danh gửi bộ phận kỹ thuật (ẩn đường dẫn, email, khóa phiên, dữ liệu gốc và tài khoản khác).'}
          </p>
          <div className="row">
            <button
              type="button"
              className="secondary"
              disabled={pending}
              onClick={() => run('diagnostics', downloadDiagnostics)}
            >
              <Download size={16} />
              {en ? 'Download anonymous diagnostics JSON' : 'Tải JSON chẩn đoán ẩn danh'}
            </button>
            {onOpenPrivacy && (
              <button
                type="button"
                className="secondary"
                disabled={pending}
                onClick={onOpenPrivacy}
              >
                {en ? 'Privacy & data policy' : 'Quyền riêng tư & Chính sách dữ liệu'}
              </button>
            )}
          </div>
          {feedback('diagnostics')}
        </section>
        </div>
      </div>
    </div>
  );
}
