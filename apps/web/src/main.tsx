import React, { lazy, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import './theme.css';
import { SessionGate } from './auth/bootstrap/SessionGate';
import { t } from './i18n';

const Workspace = lazy(() => import('./Workspace'));
let saved: string | null = null;
try { saved = localStorage.getItem('neurostudio-theme'); } catch { /* storage blocked */ }
document.documentElement.dataset.theme = saved === 'dark' || saved === 'contrast' ? saved : 'light';

createRoot(document.getElementById('root')!).render(
  <SessionGate>
    {(props) => (
      <Suspense
        fallback={
          <div className="loading" role="status">
            {t('Đang mở không gian làm việc…')}
          </div>
        }
      >
        <Workspace {...props} />
      </Suspense>
    )}
  </SessionGate>,
);
