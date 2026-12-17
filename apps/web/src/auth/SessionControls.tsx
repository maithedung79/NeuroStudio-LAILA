import { useRef, useState, type FormEvent } from 'react';
import { BadgeCheck, Mail, MonitorSmartphone, ShieldCheck, UserRoundX } from 'lucide-react';
import { getLanguage } from '../i18n';
import type { AuthUser } from './client/types';
import { PasswordField } from './PasswordField';
import { WorkspaceError, type WorkspaceSession } from './bootstrap/session';

type Action = 'change-email' | 'sign-out-all' | 'close-account';
type Props = Pick<WorkspaceSession, 'api' | 'sessionEnded'> & {
  user: AuthUser;
  disabled: boolean;
  save: () => Promise<unknown>;
};

export function SessionControls({ api, sessionEnded, user, disabled, save }: Props) {
  const [action, setAction] = useState<Action | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const ref = useRef<HTMLDialogElement>(null);
  const lock = useRef(false);
  const txt = (vi: string, en: string) => getLanguage() === 'en' ? en : vi;
  const controls = {
    'change-email': {
      title: txt('Đổi email', 'Change email'),
      detail: txt('Email hiện tại vẫn có hiệu lực đến khi bạn mở liên kết gửi đến địa chỉ mới và xác nhận trong 15 phút.',
        'Your current email stays active until you confirm the link sent to your new address within 15 minutes.'),
      button: txt('Gửi liên kết xác nhận', 'Send confirmation link'),
    },
    'sign-out-all': {
      title: txt('Kết thúc mọi phiên', 'End all sessions'),
      detail: txt('Bạn sẽ cần đăng nhập lại trên tất cả thiết bị, kể cả thiết bị này.',
        'You will need to sign in again on every device, including this one.'),
      button: txt('Kết thúc mọi phiên', 'End all sessions'),
    },
    'close-account': {
      title: txt('Đóng tài khoản', 'Close account'),
      detail: txt('Xóa vĩnh viễn tài khoản, dự án, lịch sử, tệp, mô hình và tiến độ học. Tải dữ liệu cần giữ trước khi xác nhận. Thao tác này không thể hoàn tác.',
        'Permanently delete your account, projects, history, files, models and learning progress. Download what you need first. This cannot be undone.'),
      button: txt('Xóa vĩnh viễn tài khoản', 'Permanently delete account'),
    },
  };
  function open(next: Action) {
    setError('');
    setNotice('');
    setAction(next);
    ref.current?.showModal();
    requestAnimationFrame(() => ref.current?.querySelector<HTMLInputElement>('input')?.focus());
  }
  async function confirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (lock.current || !action || disabled) return;
    lock.current = true;
    setPending(true);
    setError('');
    const data = new FormData(event.currentTarget);
    const command: Record<string,string> = { password: String(data.get('account_current')) };
    try {
      if (action === 'change-email') command.email = String(data.get('next_email')).trim();
      if (action === 'close-account') {
        command.username = String(data.get('close_username')).trim();
        if (command.username !== user.username) {
          setError(txt('Tên đăng nhập chưa khớp.', 'The username does not match.'));
          return;
        }
      }
      if (action === 'sign-out-all') await save();
      const result = await api<{ pending_files?: boolean }>('/auth/' + action, command);
      ref.current?.close();
      if (action === 'close-account') sessionEnded(result.pending_files ? 'pendingFiles' : 'closed');
      else if (action === 'sign-out-all') sessionEnded('everywhere');
      else setNotice(txt('Hãy mở thư vừa gửi tới ', 'Check your inbox at ') + command.email);
    } catch (err) {
      const messages: Record<string, string> = {
        INCORRECT_PASSWORD: txt('Mật khẩu hiện tại không đúng.', 'Incorrect password.'),
        EMAIL_UNAVAILABLE: txt('Địa chỉ không khả dụng hoặc chưa gửi được thư.', 'Address unavailable or delivery failed.'),
        EMAIL_WAIT: txt('Chờ một phút trước khi gửi lại.', 'Wait a minute before retrying.'),
        AUTH_RATE_LIMITED: txt('Quá nhiều yêu cầu. Hãy thử lại sau một phút.', 'Too many requests. Try again in a minute.'),
        USERNAME_MISMATCH: txt('Tên đăng nhập chưa khớp.', 'The username does not match.'),
        VALIDATION_ERROR: txt('Kiểm tra lại thông tin đã nhập.', 'Check your details and try again.'),
        STORAGE_LIMIT: txt('Hết dung lượng lưu bản nháp. Hãy dọn dữ liệu trước.', 'Free storage to save your draft first.'),
      };
      setError((err instanceof WorkspaceError && (err.message.startsWith('ACCOUNT_BUSY')
        ? txt('Chờ hoặc hủy hết tác vụ trước khi đóng tài khoản.', 'Wait for or cancel all jobs before closing this account.')
        : messages[err.code])) || txt('Chưa thể thực hiện. Kiểm tra kết nối rồi thử lại.', 'Check your connection and try again.'));
    } finally {
      setPending(false);
      lock.current = false;
    }
  }
  return <section className="card session-controls">
    <h2><ShieldCheck size={19}/>{txt('Quyền truy cập', 'Account access')}</h2>
    {user.email_verified && <div className="verified-email"><BadgeCheck size={17}/>{txt('Email đã xác minh', 'Verified email')}</div>}
    <div className="row">
      {user.email_verified && <button type="button" className="secondary" disabled={disabled} onClick={() => open('change-email')}>
        <Mail size={16}/>{controls['change-email'].title}
      </button>}
      <button type="button" className="secondary" disabled={disabled} onClick={() => open('sign-out-all')}>
        <MonitorSmartphone size={16}/>{controls['sign-out-all'].title}
      </button>
    </div>
    {notice && <p role="status" className="auth-banner-status">{notice}</p>}
    <button type="button" className="text-btn close-account" disabled={disabled} onClick={() => open('close-account')}>
      <UserRoundX size={16}/>{controls['close-account'].title}
    </button>
    <dialog ref={ref} aria-labelledby="action-title" onClose={() => setAction(null)} onCancel={e => {if (pending) e.preventDefault();}}>
      {action && <>
        <h2 id="action-title">{controls[action].title}</h2>
        <p>{controls[action].detail}</p>
        <form onSubmit={confirm} onInput={() => setError('')}>
          {action === 'change-email' && <div className="auth-field">
            <label htmlFor="next_email">{txt('Email mới', 'New email')}</label>
            <input name="next_email" id="next_email" type="email" autoComplete="email" required maxLength={254}/>
          </div>}
          {action === 'close-account' && <div className="auth-field">
            <label htmlFor="close_username">{txt('Nhập tên đăng nhập ', 'Type your username ')}<b>{user.username}</b></label>
            <input name="close_username" id="close_username" autoComplete="off" required maxLength={32}/>
          </div>}
          <PasswordField name="account_current" label={txt('Mật khẩu hiện tại', 'Current password')}/>
          {error && <div className="auth-banner-error" role="alert">{error}</div>}
          <div className="row">
            <button type="button" disabled={pending} className="secondary" onClick={() => ref.current?.close()}>{txt('Hủy', 'Cancel')}</button>
            <button type="submit" disabled={pending} className={'primary' + (action === 'close-account' ? ' destructive' : '')}>{controls[action].button}</button>
          </div>
        </form>
      </>}
    </dialog>
  </section>;
}
