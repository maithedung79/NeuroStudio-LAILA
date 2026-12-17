import React, { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { StudioApi } from './auth/bootstrap/session';
import {
  BUILTIN_EXPLORATION_COLUMNS,
  coerceTabularOnlyProjection,
  extractDatasetColumnsFromRun,
  formatExplorationMetricValue,
  groupPointsByCluster,
  toggleFeatureSelection,
  type ExplorationConfig,
  type ExplorationMethod,
  type ExplorationProjection,
} from './explorationHelpers';
import { getLanguage, t } from './i18n';
import { statusNames, terminal } from './jobLabels';
import type { DatasetDescriptor, ExplorationResult, RunSummary } from './types';
import { useRunHistory } from './useRunHistory';
import { useStudioRun, type StudioRunBase } from './useStudioRun';

type ColumnProfile = { columns?: { name: string }[] };
type ProfileRun = StudioRunBase & {
  spec?: { dataset?: { id: string } };
  result?: ColumnProfile & { dataset?: { id: string }; profile?: ColumnProfile };
};

const colors = ['#365edc', '#7956cf', '#187347', '#b45309', '#be185d', '#0f766e'];
const shapes: Array<'circle' | 'diamond' | 'triangle' | 'square' | 'star' | 'wye'> = [
  'circle',
  'diamond',
  'triangle',
  'square',
  'star',
  'wye',
];

const metricLabels: Record<string, [string, string]> = {
  samples: ['Số mẫu', 'Samples'],
  clusters: ['Số cụm', 'Clusters'],
  noise_samples: ['Điểm nhiễu', 'Noise points'],
  features: ['Đặc trưng sau mã hóa', 'Encoded features'],
  silhouette: ['Silhouette', 'Silhouette'],
  davies_bouldin: ['Davies-Bouldin', 'Davies-Bouldin'],
  inertia: ['Inertia', 'Inertia'],
};

type Props = {
  api: StudioApi;
  datasets: DatasetDescriptor[];
  jobs: RunSummary[];
  onError: (e: unknown) => void;
  initial?: { id: string; target: string };
  onSetup?: () => void;
  tabularOnly?: boolean;
  offline?: boolean;
};

type ExplorationRun = StudioRunBase & { result?: ExplorationResult | null; export_ready?: boolean };
type ExplorationExportRun = StudioRunBase & { result?: Record<string, unknown> | null };
type NumericConfigKey =
  | 'clusters'
  | 'eps'
  | 'min_samples'
  | 'neighbors'
  | 'perplexity'
  | 'sample_limit'
  | 'seed';

export function ExplorationStudio({ api, datasets, jobs, onError, onSetup, initial, tabularOnly = false, offline = false }: Props) {
  const en = getLanguage() === 'en';
  const txt = (vi: string, english: string) => (en ? english : vi);

  const [config, setConfig] = useState<ExplorationConfig>({
    dataset_id: initial?.id ?? 'iris',
    target: initial?.target ?? 'target',
    features: null,
    method: 'kmeans',
    projection: 'pca',
    clusters: 3,
    eps: 0.5,
    min_samples: 5,
    neighbors: 15,
    perplexity: 30,
    sample_limit: 1000,
    seed: 42,
  });
  const { run, select, current, id: selected } = useStudioRun<ExplorationRun>(api, onError);
  const { run: requestedExport, select: selectExport } = useStudioRun<ExplorationExportRun>(api, onError);
  const history = useRunHistory({ api, kinds: ['exploration'], liveJobs: jobs });
  const [busy, setBusy] = useState(false);
  const { run: profile, select: selectProfile, current: currentProfile, id: profileId } =
    useStudioRun<ProfileRun>(api, onError);
  const [requestingProfile, setRequestingProfile] = useState(false);
  const [featuresText, setFeaturesText] = useState('');

  const update = <K extends keyof ExplorationConfig>(k: K, v: ExplorationConfig[K]) =>
    setConfig((c) => ({ ...c, [k]: v }));
  useEffect(() => {
    const safeProjection = coerceTabularOnlyProjection(config.projection, tabularOnly);
    if (safeProjection !== config.projection) {
      setConfig((c) => ({ ...c, projection: safeProjection }));
    }
  }, [tabularOnly, config.projection]);
  function selectRun(id: string, initialRun: ExplorationRun | null = null) {
    select(id, initialRun);
    selectExport('');
    setBusy(false);
  }

  const act = async (fn: () => Promise<void>) => {
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      if (current()) onError(e);
    } finally {
      if (current()) setBusy(false);
    }
  };

  // Read a matching profile once. The jobs array changes on every poll.
  const builtin = BUILTIN_EXPLORATION_COLUMNS[config.dataset_id];
  const savedProfileId = !builtin && jobs.find(
    (j) => (j.kind === 'import' || j.kind === 'profile') &&
      j.state === 'COMPLETED' && j.dataset_id === config.dataset_id,
  )?.id;
  useEffect(() => {
    if (!profileId && savedProfileId && !requestingProfile) {
      selectProfile(savedProfileId, { id: savedProfileId, state: 'LOADING' });
    }
  }, [profileId, savedProfileId, requestingProfile]);
  const columns = builtin ?? extractDatasetColumnsFromRun(profile, config.dataset_id) ?? [];
  const loadingColumns = requestingProfile || !!(profile && !terminal.includes(profile.state));

  const active = run && !terminal.includes(run.state);
  const result = run?.result;
  const exportJob = requestedExport?.parent_id === selected
    ? requestedExport
    : jobs.find((j) => j.kind === 'exploration_export' && j.parent_id === selected);
  const clusterGroups = groupPointsByCluster(result?.points ?? []);

  const errText = String(run?.error || '');
  const fieldInvalid = (code: string) => errText.includes(code);

  const availableFeatures = columns.filter((col) => col !== config.target);
  const manual = featuresText.split(',').map((s) => s.trim()).filter(Boolean);
  const features = config.features ?? manual.filter((col) => col !== config.target);
  const emptySelection = !features.length && (
    config.features !== null || manual.length > 0 || (columns.length > 0 && !availableFeatures.length)
  );

  function toggleFeature(col: string, checked: boolean) {
    update('features', toggleFeatureSelection(col, checked, config.features, availableFeatures));
  }

  async function loadColumns() {
    if (offline || !config.dataset_id || loadingColumns) return;
    setRequestingProfile(true);
    try {
      const job = await api<ProfileRun>('/datasets/' + config.dataset_id + '/profile', {
        target: config.target, library: true,
      });
      if (!currentProfile()) return;
      setRequestingProfile(false);
      selectProfile(job.id, job);
    } catch (error) {
      if (!currentProfile()) return;
      setRequestingProfile(false);
      onError(error);
    }
  }

  const number = (
    k: NumericConfigKey,
    label: string,
    min: number,
    max: number,
    step: number | 'any' = 1,
    invalid = false,
  ) => (
    <label>
      {t(label)}
      <input
        aria-label={t(label)}
        aria-invalid={invalid || undefined}
        type="number"
        required
        value={config[k]}
        min={min}
        max={max}
        step={step}
        onChange={(e) => update(k, e.target.value === '' ? '' : Number(e.target.value))}
      />
    </label>
  );

  return (
    <div className="content">
      <h1>{t('Khám phá dữ liệu')}</h1>
      <p className="subtitle">
        {t('Tìm nhóm tương đồng và quan sát dữ liệu trong hai chiều. Đây không phải độ chính xác phân loại.')}
      </p>
      <div className="task-layout">
        <form
          className="card task-config"
          onSubmit={(e) => {
            e.preventDefault();
            if (offline || emptySelection || loadingColumns) return;
            act(async () => {
              const j = await api<ExplorationRun>('/exploration', { ...config, features });
              if (current()) selectRun(j.id, j);
            });
          }}
        >
          <h2>{t('Cấu hình khám phá')}</h2>
          <label>
            Dataset
            <select
              value={config.dataset_id}
              onChange={(e) => {
                selectProfile('');
                setRequestingProfile(false);
                update('dataset_id', e.target.value);
                update('features', null);
                setFeaturesText('');
              }}
            >
              {datasets
                .filter((d) => ['iris', 'diabetes', 'csv'].includes(d.kind))
                .map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
            </select>
          </label>
          <label>
            {t('Cột nhãn cần loại bỏ')}
            <input value={config.target} onChange={(e) => {
              const target = e.target.value;
              setConfig((c) => ({
                ...c, target, features: c.features?.filter((col: string) => col !== target) ?? null,
              }));
            }} />
          </label>

          <div className="spaced">
            <div className="section-head">
              <strong>{txt('Chọn đặc trưng', 'Select features')}</strong>
              {!BUILTIN_EXPLORATION_COLUMNS[config.dataset_id] && (
                <button type="button" className="text-btn" disabled={busy || offline || loadingColumns} onClick={loadColumns}>
                  {txt('Đọc danh sách cột', 'Load columns')}
                </button>
              )}
            </div>
            {!loadingColumns && emptySelection && <p role="alert">
              {txt('Chọn ít nhất một đặc trưng khác cột nhãn.', 'Select at least one feature other than the target.')}
            </p>}
            {loadingColumns ? (
              <p role="status">{txt('Đang đọc danh sách cột…', 'Loading columns…')}</p>
            ) : availableFeatures.length > 0 && !featuresText ? (
              <div className="feature-checks" role="group" aria-label={txt('Đặc trưng khám phá', 'Exploration features')}>
                {availableFeatures.map((col) => (
                  <label className="check" key={col}>
                    <input
                      type="checkbox"
                      checked={!config.features || config.features.includes(col)}
                      onChange={(e) => toggleFeature(col, e.target.checked)}
                    />
                    {col}
                  </label>
                ))}
              </div>
            ) : (
              <label>
                {txt('Cột đặc trưng (cách bằng dấu phẩy, để trống = dùng tất cả)', 'Feature columns (comma-separated, empty = all)')}
                <input
                  aria-invalid={fieldInvalid('EXPLORATION_FEATURES') || undefined}
                  value={featuresText}
                  onChange={(e) => {
                    update('features', null);
                    setFeaturesText(e.target.value);
                  }}
                  placeholder="x, y"
                />
              </label>
            )}
          </div>

          <label>
            {t('Thuật toán')}
            <select
              value={config.method}
              onChange={(e) => update('method', e.target.value as ExplorationMethod)}
            >
              <option value="kmeans">KMeans</option>
              <option value="dbscan">DBSCAN</option>
              <option value="agglomerative">Agglomerative</option>
            </select>
          </label>
          {config.method === 'dbscan' ? (
            <>
              {number('eps', t('Bán kính lân cận'), 0.001, 100, 'any')}
              {number('min_samples', t('Số mẫu tối thiểu'), 2, 100)}
            </>
          ) : (
            number('clusters', t('Số cụm'), 2, 30, 1, fieldInvalid('CLUSTERS'))
          )}
          <label>
            {t('Phép chiếu')}
            <select
              value={config.projection}
              onChange={(e) => update('projection', e.target.value as ExplorationProjection)}
            >
              <option value="pca">PCA</option>
              <option value="tsne">t-SNE</option>
              <option value="umap" disabled={tabularOnly}>
                {tabularOnly ? txt('UMAP (chỉ hỗ trợ bản cục bộ)', 'UMAP (local engine only)') : 'UMAP'}
              </option>
            </select>
          </label>
          {tabularOnly && (
            <p className="fine">
              {txt(
                'Worker Docker CPU cơ bản chỉ hỗ trợ PCA và t-SNE (không kèm gói UMAP).',
                'The base Docker CPU worker supports PCA and t-SNE (UMAP is excluded).',
              )}
            </p>
          )}
          {config.projection === 'tsne' &&
            number('perplexity', 'Perplexity', 2, 100, 1, fieldInvalid('PERPLEXITY'))}
          {config.projection === 'umap' && (
            <>
              {number('neighbors', t('Số láng giềng'), 2, 100, 1, fieldInvalid('NEIGHBORS'))}
              <p className="fine">{t('UMAP cần gói umap-learn trong môi trường training.')}</p>
            </>
          )}
          {number('sample_limit', t('Giới hạn số mẫu'), 10, 5000)}
          {number('seed', 'Random seed', 0, 2147483647)}
          <button className="primary spaced" disabled={busy || offline || !!active || emptySelection || loadingColumns}>
            {t('Bắt đầu khám phá')}
          </button>
        </form>

        <div className="task-results">
          <section className="card">
            <h2>{t('Bản đồ dữ liệu')}</h2>
            {!run ? (
              <p>{t('Chọn dữ liệu và bắt đầu để xem các cụm.')}</p>
            ) : (
              <p role="status">{t(statusNames[run.state] || run.state)}</p>
            )}
            {run?.error && (
              <div className="banner error" role="alert">
                <span>{t(run.error)}</span>
                {fieldInvalid('UMAP_REQUIRED') && (
                  <div className="row">
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => update('projection', 'pca')}
                    >
                      {txt('Chuyển sang PCA', 'Switch to PCA')}
                    </button>
                    {onSetup && (
                      <button type="button" className="secondary" onClick={onSetup}>
                        {txt('Cài UMAP', 'Install UMAP')}
                      </button>
                    )}
                  </div>
                )}
              </div>
            )}
            {active && (
              <button
                className="secondary"
                onClick={() => act(() => api('/runs/' + run.id + '/cancel', {}))}
              >
                {t('Hủy')}
              </button>
            )}
            {result && (
              <>
                <div style={{ height: 380 }}>
                  <ResponsiveContainer>
                    <ScatterChart margin={{ top: 12, right: 20, bottom: 20, left: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis type="number" dataKey="x" name="x" />
                      <YAxis type="number" dataKey="y" name="y" />
                      <Tooltip cursor={{ strokeDasharray: '3 3' }} />
                      <Legend />
                      {clusterGroups.map(({ cluster: c, points: groupPoints }, index: number) => {
                        const label =
                          c === -1
                            ? txt(`Nhiễu (${groupPoints.length})`, `Noise (${groupPoints.length})`)
                            : txt(
                                `Cụm ${c} (${groupPoints.length})`,
                                `Cluster ${c} (${groupPoints.length})`,
                              );
                        return (
                          <Scatter
                            key={c}
                            name={label}
                            data={groupPoints}
                            fill={c < 0 ? '#6b7280' : colors[index % colors.length]}
                            shape={c < 0 ? 'cross' : shapes[index % shapes.length]}
                          />
                        );
                      })}
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>

                {result.cluster_counts && (
                  <div className="row spaced" aria-label={txt('Số điểm theo cụm', 'Points per cluster')}>
                    {Object.entries(result.cluster_counts).map(([cid, count]) => (
                      <span className="pill" key={cid}>
                        {cid === '-1' ? txt('Nhiễu (-1)', 'Noise (-1)') : `${txt('Cụm', 'Cluster')} ${cid}`}: {String(count)}
                      </span>
                    ))}
                  </div>
                )}

                <div className="two-fields spaced">
                  {Object.entries(result.metrics).map(([k, v]) => {
                    const pair = metricLabels[k];
                    const name = pair ? txt(pair[0], pair[1]) : k;
                    return (
                      <p key={k}>
                        <strong>{name}</strong>: {formatExplorationMetricValue(v)}
                      </p>
                    );
                  })}
                </div>
                <p className="fine">
                  {result.note}{' '}
                  {result.supports_new_samples &&
                    txt(
                      `Hỗ trợ mẫu mới: phân cụm=${result.supports_new_samples.clustering ? 'KMeans (Có)' : 'Không'}, chiếu=${result.supports_new_samples.projection ? result.projection.toUpperCase() + ' (Có)' : 't-SNE (Không)'}.`,
                      `Out-of-sample support: cluster=${result.supports_new_samples.clustering ? 'KMeans (Yes)' : 'No'}, projection=${result.supports_new_samples.projection ? result.projection.toUpperCase() + ' (Yes)' : 't-SNE (No)'}.`,
                    )}
                </p>
                <div className="row spaced">
                  <button
                    className="secondary"
                    disabled={busy || offline || (!!exportJob && !terminal.includes(exportJob.state))}
                    onClick={() =>
                      act(async () => {
                        const job = await api<StudioRunBase>('/exploration/' + run.id + '/export', {});
                        if (!current()) return;
                        if (job.parent_id !== run.id) throw Error('RUN_ID_MISMATCH');
                        selectExport(job.id, job);
                      })
                    }
                  >
                    {t('Xuất Python độc lập')}
                  </button>
                  {(exportJob?.state === 'COMPLETED' || run?.export_ready) && (
                    <a
                      className="primary"
                      href={'/api/v1/runs/' + run.id + '/download'}
                      download={`NeuroStudio-exploration-${run.id.slice(0, 8)}.zip`}
                    >
                      {t('Tải ZIP')}
                    </a>
                  )}
                </div>
                {exportJob?.error && <p role="alert">{exportJob.error}</p>}
              </>
            )}
          </section>

          <section className="card">
            <div className="section-head">
              <h2>{t('Lần chạy đã lưu')}</h2>
              {history.total > 0 && (
                <span className="fine">
                  {history.items.length} / {history.total}
                </span>
              )}
            </div>
            {history.error && (
              <div className="banner error" role="alert">
                <span>{history.error}</span>
                <button type="button" className="secondary" onClick={() => void history.refresh()}>
                  {txt('Thử lại', 'Retry')}
                </button>
              </div>
            )}
            {history.loading && history.items.length === 0 ? (
              <p className="fine" role="status">
                {txt('Đang tải lịch sử lần chạy…', 'Loading run history…')}
              </p>
            ) : history.items.length === 0 ? (
              <p className="fine">{t('Chưa có lần chạy nào.')}</p>
            ) : (
              <>
                {history.items.map((j) => (
                  <button
                    key={j.id}
                    className="task-run"
                    onClick={() => selectRun(j.id)}
                  >
                    <span>
                      <code>{j.id.slice(0, 8)}</code>
                      {j.method || j.projection || j.dataset_name
                        ? ` · ${[j.method, j.projection?.toUpperCase(), j.dataset_name].filter(Boolean).join(' · ')}`
                        : ''}
                    </span>
                    <strong>{t(statusNames[j.state] || j.state)}</strong>
                  </button>
                ))}
                {history.hasMore && (
                  <button
                    type="button"
                    className="secondary spaced"
                    disabled={history.loadingMore}
                    onClick={() => void history.loadMore()}
                  >
                    {history.loadingMore
                      ? txt('Đang tải thêm…', 'Loading more…')
                      : txt('Tải thêm lịch sử', 'Load more history')}
                  </button>
                )}
              </>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
