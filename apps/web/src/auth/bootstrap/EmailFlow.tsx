import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ArrowLeft, ArrowRight, CheckCircle2, Mail, MailCheck } from 'lucide-react';
import { PasswordField } from '../PasswordField';
import { emailRequest, WorkspaceError, type BrowserSession, type EmailLink } from './session';

type Mode = 'forgot' | 'pending' | 'correct' | EmailLink['purpose'];

export function EmailFlow({ session, start, link, en, done, back }: {
  session: BrowserSession;
  start: Mode;
  link: EmailLink | null;
  en: boolean;
  done: (reason: 'verified' | 'password' | 'logout') => void;
  back: () => void;
}) {
  const [mode, setMode] = useState<Mode>(start);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState('');
  const lock = useRef<AbortController | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
    return () => { lock.current?.abort(); lock.current = null; };
  }, [mode]);
  const txt = (vi: string, english: string) => en ? english : vi;
  const actions = {
    forgot: ['forgot-password', txt('Quên mật khẩu?', 'Forgot password?'), txt('Gửi liên kết', 'Send link'),
      txt('Nhập email tài khoản. Liên kết đặt lại mật khẩu có hiệu lực 15 phút.', 'Enter your account email. The reset link is valid for 15 minutes.')],
    pending: ['resend-verification', txt('Xác minh email', 'Verify your email'), txt('Gửi lại email', 'Resend email'),
      txt('Mở liên kết trong hộp thư để vào không gian làm việc. Nếu chưa có thư, hãy kiểm tra thư rác hoặc yêu cầu gửi lại.', 'Open the link in your inbox to access your workspace. Check spam or request a new link if needed.')],
    correct: ['change-email', txt('Sửa địa chỉ email', 'Correct your email'), txt('Gửi email xác nhận', 'Send confirmation'),
      txt('Xác nhận địa chỉ mới trong vòng 15 phút để thay thế email hiện tại.', 'Confirm the new address within 15 minutes to replace your current email.')],
    verify: ['verify-email', txt('Xác nhận tài khoản', 'Confirm your account'), txt('Xác minh email', 'Verify email'),
      txt('Nhập mật khẩu bạn đã chọn khi đăng ký LAILA để xác minh email.', 'Enter the password you used to register for LAILA to verify your email.')],
    change: ['confirm-email', txt('Xác nhận email mới', 'Confirm new email'), txt('Xác nhận thay đổi', 'Confirm change'),
      txt('Sau khi xác nhận, bạn sẽ dùng địa chỉ email mới để đăng nhập và khôi phục tài khoản.', 'Once confirmed, your new email will be used for sign-in and account recovery.')],
    reset: ['reset-password', txt('Đặt lại mật khẩu', 'Reset password'), txt('Lưu mật khẩu mới', 'Save new password'),
      txt('Chọn mật khẩu mới từ 8 đến 128 ký tự. Mọi thiết bị sẽ được đăng xuất.', 'Choose a new password of 8–128 characters. All devices will be signed out.')],
  };
  const [action, title, submit, description] = actions[mode];
  const messages: Record<string, string> = {
    LINK_INVALID: txt('Liên kết không hợp lệ hoặc đã hết hạn. Hãy yêu cầu liên kết mới.', 'Invalid or expired link. Request a new one.'),
    INCORRECT_PASSWORD: txt('Mật khẩu không đúng.', 'Incorrect password.'),
    PASSWORD_UNCHANGED: txt('Hãy chọn mật khẩu khác mật khẩu hiện tại.', 'Choose a different password.'),
    EMAIL_WAIT: txt('Vui lòng đợi một phút rồi thử lại.', 'Please wait one minute before trying again.'),
    EMAIL_UNAVAILABLE: txt('Chưa gửi được thư. Hãy kiểm tra địa chỉ và thử lại.', 'Could not send email. Check the address and try again.'),
    VALIDATION_ERROR: txt('Kiểm tra lại thông tin đã nhập.', 'Check your details and try again.'),
    AUTH_RATE_LIMITED: txt('Quá nhiều yêu cầu. Vui lòng thử lại sau một phút.', 'Too many requests. Try again in one minute.'),
  };
  function select(next: Mode) {
    setMode(next);
    setSent(false);
    setError('');
  }

  async function perform(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (lock.current) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const password = String(data.get(mode === 'reset' ? 'recovery_new' : 'recovery_current') || '');
    const email = String(data.get('recovery_email') || '').trim();
    if (mode === 'reset') {
      if (!password.trim() || Array.from(password).length < 8 || Array.from(password).length > 128) {
        setError(txt('Mật khẩu cần từ 8 đến 128 ký tự.', 'Use 8–128 characters.'));
        return form.querySelector<HTMLInputElement>('#recovery_new')?.focus();
      }
      if (password !== data.get('recovery_repeat')) {
        setError(txt('Mật khẩu xác nhận chưa khớp.', 'Passwords do not match.'));
        return form.querySelector<HTMLInputElement>('#recovery_repeat')?.focus();
      }
    }
    const controller = new AbortController();
    lock.current = controller;
    setBusy(true);
    setSent(false);
    setError('');
    try {
      await emailRequest(session, fetch, action, {
        ...(email && {email}), ...(password && {password}),
        ...(link && mode === link.purpose && {token: link.token}),
      }, controller.signal);
      if (controller.signal.aborted) return;
      form.reset();
      if (mode === 'forgot' || mode === 'pending' || mode === 'correct') setSent(true);
      else done(mode === 'reset' ? 'password' : 'verified');
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof WorkspaceError && (err.status === 401 || err.code === 'CSRF_REJECTED' || err.code === 'ALREADY_VERIFIED')) {
        back();
      } else {
        setError((err instanceof WorkspaceError && messages[err.code]) ||
          txt('Kiểm tra kết nối và thử lại.', 'Check your connection and try again.'));
      }
    } finally {
      if (lock.current === controller) {
        setBusy(false);
        lock.current = null;
      }
    }
  }

  const pending = mode === 'pending';
  return (
    <section className="auth-panel email-flow">
      <form className="auth-form" onSubmit={perform} aria-busy={busy} onInput={() => setError('')}>
        <div className="auth-header">
          <span className="mail-emblem">{sent ? <CheckCircle2/> : <MailCheck/>}</span>
          <h2 className="auth-title" ref={heading} tabIndex={-1}>{title}</h2>
          {pending && <strong>{session.current?.user.email}</strong>}
          <p className="auth-subtitle">{description}</p>
        </div>
        {sent && <div role="status" className="auth-banner-status">
          {mode === 'forgot'
            ? txt('Nếu email đủ điều kiện khôi phục, bạn sẽ nhận được liên kết trong hộp thư.', 'If the address is eligible, a reset link will arrive in your inbox.')
            : txt('Đã gửi liên kết. Hãy mở thư mới nhất để tiếp tục.', 'Link sent. Open the most recent message to continue.')}
        </div>}
        {error && <div role="alert" className="auth-banner-error">{error}</div>}
        {(!sent || pending) && <>
          {(mode === 'forgot' || mode === 'correct') && <div className="auth-field">
            <label className="auth-label" htmlFor="recovery_email">Email</label>
            <div className="auth-control"><Mail size={17}/>
              <input className="auth-input" name="recovery_email" id="recovery_email" required type="email" placeholder="name@example.org" autoComplete="email" maxLength={254}/>
            </div>
          </div>}
          {(mode === 'verify' || mode === 'correct') && <PasswordField name="recovery_current" label={txt('Mật khẩu hiện tại', 'Current password')}/>}
          {mode === 'reset' && <>
            <PasswordField name="recovery_new" label={txt('Mật khẩu mới', 'New password')}/>
            <PasswordField name="recovery_repeat" label={txt('Xác nhận mật khẩu mới', 'Confirm new password')}/>
          </>}
          <button type="submit" disabled={busy} className="auth-submit">{busy ? txt('Đang xử lý…', 'Working…') : submit}<ArrowRight size={17}/></button>
        </>}
        {pending && <button type="button" disabled={busy} className="secondary" onClick={() => select('correct')}>
          {txt('Sửa địa chỉ email', 'Correct your email')}
        </button>}
        {mode === 'reset' && error && <button type="button" className="text-btn" onClick={() => select('forgot')}>{txt('Yêu cầu liên kết mới', 'Request a new link')}</button>}
        <button type="button" className="text-btn" disabled={busy} onClick={async () => {
          if (mode === 'correct') return select('pending');
          if (!pending) return back();
          setBusy(true);
          try { await session.client.logout(); done('logout'); }
          catch { setBusy(false); back(); }
        }}>
          <ArrowLeft size={16}/>{pending ? txt('Đăng xuất', 'Sign out') : txt('Quay lại', 'Go back')}
        </button>
      </form>
    </section>
  );
}
