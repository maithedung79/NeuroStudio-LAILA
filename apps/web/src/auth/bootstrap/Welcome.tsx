import { useState, type ReactNode } from 'react';
import { ArrowLeft, ArrowRight, GitBranch, Globe2, LoaderCircle, LockKeyhole, RefreshCw, WifiOff } from 'lucide-react';
import { AuthPanel } from '../ui/AuthPanel';
import type { AuthClient, AuthSession } from '../client/types';
import { AppearanceSwitch } from '../../AppearanceSwitch';
import type { Announcement, Preferences } from './SessionGate';
import { StudioArt } from './StudioArt';
import './welcome.css';

type Props = Preferences & {
  client?: AuthClient;
  message: Announcement;
  panel?: ReactNode;
  onForgot?: () => void;
  offline: boolean;
  retry: () => void;
  onAuthenticated: (session: AuthSession) => Promise<void>;
};

const lessons = {
  vi: [
    ['Khám phá dữ liệu', 'Từ 150 mẫu hoa Iris, tìm hiểu những đặc trưng giúp máy tính phân biệt ba loài hoa.'],
    ['Xây dựng mô hình', 'Kéo thả các khối, nối từng lớp và quan sát dữ liệu đi qua mạng nơ-ron.'],
    ['Đọc kết quả', 'So sánh các lần huấn luyện, thử dự đoán và xuất mô hình cùng mã nguồn Python.'],
  ],
  en: [
    [
      'Explore the data',
      'Start with 150 Iris samples and discover which measurements distinguish three flower species.',
    ],
    [
      'Build a model',
      'Connect blocks in the visual editor and trace how data moves through each layer of a neural network.',
    ],
    [
      'Understand the results',
      'Compare training runs, try predictions and export your model with its Python source code.',
    ],
  ],
};

export function Welcome({
  language,
  setLanguage,
  theme,
  setTheme,
  client,
  offline,
  retry,
  onAuthenticated,
  message,
  panel,
  onForgot,
}: Props) {
  const [index, setIndex] = useState(0);
  const [registration, setRegistration] = useState(false);
  const [fallback, setFallback] = useState(false);
  const [heading, text] = lessons[language][index];
  const en = language === 'en';
  const notices = {
    password: en
      ? 'Password changed. Sign in with your new password.'
      : 'Đã đổi mật khẩu. Hãy đăng nhập bằng mật khẩu mới.',
    expired: en ? 'Your session has expired. Sign in again.' : 'Phiên đã hết hạn. Hãy đăng nhập lại.',
    logout: en ? 'You have signed out.' : 'Bạn đã đăng xuất.',
    verified: en ? 'Email verified. Sign in to continue.' : 'Đã xác minh email. Đăng nhập để tiếp tục.',
    closed: en ? 'Your account has been closed.' : 'Đã đóng tài khoản của bạn.',
    pendingFiles: en ? 'Account closed. Some files await removal on the server.' : 'Đã đóng tài khoản. Một số tệp đang chờ máy chủ xóa.',
    everywhere: en ? 'You have signed out on all devices.' : 'Đã đăng xuất trên mọi thiết bị.',
  };
  return (
    <main className="welcome">
      <section className={'welcome-cover' + (index === 0 && !fallback ? ' iris-cover' : '')} aria-label={en ? 'About Neuro Studio' : 'Giới thiệu Neuro Studio'}>
        <div className="studio-mark">
          <span>
            <GitBranch size={26} />
          </span>
          <div>
            Neuro <b>Studio</b>
            <small>BY LAILA</small>
          </div>
        </div>
        {index === 0 && !fallback ? (
          <div className="iris-art" aria-hidden="true">
            <img src="/iris.webp" alt="" onError={() => setFallback(true)}/>
          </div>
        ) : <StudioArt index={index} />}
        <div className="welcome-caption">
          <div aria-live="polite">
            <h1>{heading}</h1>
            <p>{text}</p>
          </div>
          <div className="welcome-pager">
            <div className="welcome-indicators">
              {lessons[language].map(([title], i) => (
                <button
                  key={i}
                  type="button"
                  aria-label={title}
                  aria-pressed={i === index}
                  onClick={() => setIndex(i)}
                />
              ))}
            </div>
            <button
              type="button"
              aria-label={en ? 'Previous example' : 'Ví dụ trước'}
              onClick={() => setIndex((index + 2) % 3)}
            >
              <ArrowLeft size={18} />
            </button>
            <button
              type="button"
              aria-label={en ? 'Next example' : 'Ví dụ tiếp theo'}
              onClick={() => setIndex((index + 1) % 3)}
            >
              <ArrowRight size={18} />
            </button>
          </div>
        </div>
      </section>
      <div className="welcome-side">
        <div className="welcome-options">
          <button
            type="button"
            className="locale-switch"
            onClick={() => setLanguage(en ? 'vi' : 'en')}
            aria-label={en ? 'Đổi sang tiếng Việt' : 'Switch to English'}
          >
            <Globe2 size={16} /> {en ? 'English' : 'Tiếng Việt'}
          </button>
          <AppearanceSwitch value={theme} onChange={setTheme} />
        </div>
        <div className="welcome-center">
          {offline ? (
            <section role="alert" className="welcome-state">
              <WifiOff size={28} />
              <h2>{en ? 'Unable to connect' : 'Chưa thể kết nối'}</h2>
              <p>
                {en
                  ? 'Check your connection and make sure Neuro Studio is running.'
                  : 'Kiểm tra kết nối mạng và đảm bảo Neuro Studio đang chạy.'}
              </p>
              <button type="button" className="primary" onClick={retry}>
                <RefreshCw size={16} />
                {en ? 'Try again' : 'Thử lại'}
              </button>
            </section>
          ) : panel ? panel : client ? (
            <>
              {message && (
                <p className="welcome-notice" role="status">
                  {notices[message]}
                </p>
              )}
              <AuthPanel client={client} locale={language} onAuthenticated={onAuthenticated}
                onModeChange={mode => setRegistration(mode === 'register')} />
              {onForgot && !registration && <button type="button" className="text-btn forgot-link" onClick={onForgot}>
                {en ? 'Forgot password?' : 'Quên mật khẩu?'}
              </button>}
              <div className="workspace-privacy"><LockKeyhole size={14}/>
                {en ? 'Each account has its own private workspace.' : 'Mỗi tài khoản có không gian làm việc riêng.'}
              </div>
            </>
          ) : (
            <div className="welcome-state" role="status">
              <LoaderCircle className="spin" size={28} />
              <p>{en ? 'Opening Neuro Studio…' : 'Đang mở Neuro Studio…'}</p>
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
