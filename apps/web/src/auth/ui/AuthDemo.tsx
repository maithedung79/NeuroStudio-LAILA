import { useMemo, useState } from 'react';
import { GitBranch } from 'lucide-react';
import { AuthPanel } from './AuthPanel';
import type { AuthMode, Locale } from './contracts';
import { AUTH_COPY } from './copy';
import { createMockAuthClient, scenarios, type Scenario } from './mockClient';

const themes = ['light', 'dark', 'contrast'] as const;

export function AuthDemo() {
  const [locale, setLocale] = useState<Locale>('vi');
  const [theme, setTheme] = useState('light');
  const [scenario, setScenario] = useState<Scenario>('success');
  const [mode, setMode] = useState<AuthMode>('login');
  const client = useMemo(() => createMockAuthClient(scenario), [scenario]);
  const demo = AUTH_COPY[locale].demo;

  function selectScenario(next: Scenario) {
    if (next === 'invalid') setMode('login');
    if (next === 'conflict') setMode('register');
    setScenario(next);
  }

  return (
    <main className="auth-demo" lang={locale} data-theme={theme}>
      <div className="auth-demo-layout">
        <div className="auth-demo-controls">
          <div className="auth-demo-brand">
            <GitBranch aria-hidden="true" size={22} />
            <span>Neuro Studio</span>
          </div>
          <h1>{demo.heading}</h1>
          <p>{demo.hint}</p>
          <label>{demo.language}
            <select value={locale} onChange={event => setLocale(event.target.value as Locale)}>
              <option value="vi" lang="vi">Tiếng Việt</option>
              <option value="en" lang="en">English</option>
            </select>
          </label>
          <label>{demo.theme}
            <select value={theme} onChange={event => setTheme(event.target.value)}>
              {themes.map(item => <option key={item} value={item}>{demo[item]}</option>)}
            </select>
          </label>
          <label>{demo.scenario}
            <select value={scenario} onChange={event => selectScenario(event.target.value as Scenario)}>
              {scenarios.map(item => <option key={item} value={item}>{demo[item]}</option>)}
            </select>
          </label>
        </div>
        <AuthPanel key={scenario} client={client} locale={locale}
          initialMode={mode} onModeChange={setMode} />
      </div>
    </main>
  );
}
