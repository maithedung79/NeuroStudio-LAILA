import React from 'react';
import type { Dispatch, RefObject, SetStateAction } from 'react';
import { t } from '../i18n';
import { DatasetReconnect } from '../DatasetReconnect';
import type { StudioApi } from '../auth/bootstrap/session';
import { CartesianGrid, XAxis, YAxis, Tooltip, BarChart, Bar } from 'recharts';
import { ArrowRight, Database, Download, FolderOpen, Search, ShieldCheck, Upload, AlertCircle } from 'lucide-react';
import { Stat, Chart, NumberField } from './components';
import type {
  DatasetDescriptor,
  DatasetPreviewRow,
  DatasetProfile,
  InputMode,
  Project,
  SystemStatus,
  TaskKind,
  TransformPreview,
  ValidationResult,
} from '../types';
import type { Act, Api } from './contracts';

type SplitRatioKey = 'train' | 'validation' | 'test';
type ImageToggleKey = 'normalize' | 'augment_flip' | 'augment_crop';

export interface DataLabProps {
  api: Api;
  studioApi: StudioApi;
  act: Act;
  txt: (vi: string, en: string) => string;
  draft: Project;
  datasets: DatasetDescriptor[];
  selectedDataset: DatasetDescriptor | undefined;
  tabularProject: boolean;
  inputMode: InputMode;
  modalityMismatch: boolean;
  compatibleDataset: (d: DatasetDescriptor) => boolean;
  chooseDataset: (id: string) => void;
  inspectDataset: () => Promise<void>;
  visibleSplit: Record<SplitRatioKey, number>;
  splitInvalid: boolean;
  splitSum: number;
  profile: DatasetProfile | null;
  setProfile: Dispatch<SetStateAction<DatasetProfile | null>>;
  transformPreview: TransformPreview | null;
  validation: ValidationResult | null;
  system: SystemStatus | null;
  busy: boolean;
  importing: boolean;
  workerOffline: boolean;
  importRef: RefObject<HTMLInputElement | null>;
  folderRef: RefObject<HTMLInputElement | null>;
  uploadForReconnect: (file?: File) => void;
  reconnectCandidateId: string | null;
  onReconnectCandidateConsumed: () => void;
  edit: (fn: (project: Project) => void) => void;
  setError: Dispatch<SetStateAction<string>>;
  setNotice: Dispatch<SetStateAction<string>>;
  alertError: (error: unknown) => void;
}

const IMAGE_TOGGLE_LABELS: Record<ImageToggleKey, string> = {
  normalize: 'Normalize (mean/std = 0.5)',
  augment_flip: 'RandomHorizontalFlip · train only',
  augment_crop: 'RandomCrop · train only',
};

export function DataLab({
  api,
  studioApi,
  act,
  txt,
  draft,
  datasets,
  selectedDataset,
  tabularProject,
  inputMode,
  modalityMismatch,
  compatibleDataset,
  chooseDataset,
  inspectDataset,
  visibleSplit,
  splitInvalid,
  splitSum,
  profile,
  setProfile,
  transformPreview,
  validation,
  system,
  busy,
  importing,
  workerOffline,
  importRef,
  folderRef,
  uploadForReconnect,
  reconnectCandidateId,
  onReconnectCandidateConsumed,
  edit,
  setError,
  setNotice,
  alertError,
}: DataLabProps) {
  const columns = profile?.columns ?? [];
  const tabularPreviewRows = (profile?.kind === 'tabular' && Array.isArray(profile.preview)
    ? profile.preview
    : []) as DatasetPreviewRow[];
  const imagePreviewNames = (profile?.kind === 'image' && Array.isArray(profile.preview)
    ? profile.preview
    : []) as string[];

  return (
    <>
      {tabularProject && !selectedDataset && (
        <DatasetReconnect
          api={studioApi}
          draft={draft}
          datasets={datasets}
          disabled={busy || importing}
          offline={workerOffline}
          candidateDatasetId={reconnectCandidateId}
          onCandidateConsumed={onReconnectCandidateConsumed}
          onUploadCsvFile={uploadForReconnect}
          onAttach={(data, preview, target, features) => {
            const desc = data as DatasetDescriptor;
            const prof = preview as DatasetProfile;
            edit((p) => {
              p.data.dataset_id = desc.id;
              p.data.target = target;
              p.data.features = features;
              if (p.task !== 'regression' && prof?.classes && prof.classes > 1) {
                p.classes = prof.classes;
                if (p.backend === 'torch') {
                  const model = p.graphs.find((g) => g.kind === 'model');
                  const head = model ? [...model.nodes].reverse().find((n) => n.type === 'Linear') : undefined;
                  if (head) head.params.out_features = p.classes;
                }
              }
            });
            setProfile(prof);
            setError('');
            setNotice(txt(`Đã gắn "${desc.name}" vào dự án.`, `Reconnected "${desc.name}" to the project.`));
          }}
        />
      )}
      {draft.backend === 'sklearn' && (
        <section className="card">
          <label>
            {t('Loại bài toán')}
            <select
              aria-label={t('Loại bài toán')}
              value={draft.task}
              onChange={(e) =>
                edit((p) => {
                  const nextTask = e.target.value as TaskKind;
                  p.task = nextTask;
                  p.training.metrics = [];
                  p.training.primary_metric = null;
                  p.training.metric_formulas = {};
                  p.training.metric_code = '';
                  p.data.stratify = p.task === 'classification';
                  const type = p.task === 'regression' ? 'Ridge' : 'LogisticRegression';
                  const model = p.graphs.find((g) => g.kind === 'model');
                  if (model) {
                    model.nodes = [{ ...model.nodes[0], type, params: {} }];
                    model.edges = [];
                  }
                })
              }
            >
              <option value="classification">{t('Classification · Phân loại')}</option>
              <option value="regression">{t('Regression · Dự đoán giá trị số')}</option>
            </select>
          </label>
          <p className="fine">{t('Chọn loại bài toán theo nhãn mục tiêu. Hồi quy cần cột nhãn là số liên tục.')}</p>
        </section>
      )}
      <div className="data-top">
        <section className="card dataset-card">
          <div className="section-head">
            <h3>
              <Database size={17} />
              {t('Nguồn dữ liệu')}
            </h3>
            <span className="pill">{!tabularProject ? 'IMAGE' : draft.backend === 'torch' ? 'TORCH · 1D/TABULAR' : 'TABULAR'}</span>
          </div>
          <select
            aria-label="Dataset"
            value={draft.data.dataset_id}
            disabled={tabularProject && !selectedDataset && (busy || importing || workerOffline)}
            onChange={(e) => chooseDataset(e.target.value)}
          >
            {modalityMismatch && selectedDataset && (
              <option disabled value={draft.data.dataset_id}>
                {selectedDataset.name} {t('· không tương thích')}
              </option>
            )}
            {datasets.filter(compatibleDataset).map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
            {!tabularProject && !datasets.some((d) => d.id === 'cifar10') && draft.data.dataset_id !== 'cifar10' && (
              <option value="cifar10">{t('CIFAR-10 · tải khi chọn')}</option>
            )}
            {!datasets.some((d) => d.id === draft.data.dataset_id) && (
              <option value={draft.data.dataset_id}>
                {draft.data.dataset_id} {t('· chưa tải')}
              </option>
            )}
          </select>
          <div className="row">
            <button
              className="secondary"
              disabled={busy || !system?.engine_ready || modalityMismatch || !selectedDataset}
              onClick={inspectDataset}
            >
              <Search size={15} />
              {t('Khám phá dữ liệu')}
            </button>
            <button
              className="secondary"
              disabled={busy || importing || (tabularProject && !selectedDataset && workerOffline)}
              onClick={() => {
                if (importRef.current) {
                  importRef.current.accept = tabularProject ? '.csv' : '.zip';
                  importRef.current.click();
                }
              }}
            >
              <Upload size={15} />
              {tabularProject ? t('Nhập CSV') : t('Nhập ZIP ảnh')}
            </button>
            {!tabularProject && (
              <button className="secondary" disabled={busy || importing} onClick={() => folderRef.current?.click()}>
                <FolderOpen size={15} />
                {t('Thư mục ảnh')}
              </button>
            )}
          </div>
          {draft.data.dataset_id === 'cifar10' && !datasets.some((d) => d.id === 'cifar10') && (
            <div className="callout">
              <p>{t('CIFAR-10 cần tải một lần (~170 MB). Dữ liệu được lưu để dùng offline; giữ nguyên test chính thức.')}</p>
              <button className="primary" onClick={() => act(() => api('/datasets/cifar10/download', {}))}>
                <Download size={15} />
                {t('Tải CIFAR-10')}
              </button>
            </div>
          )}
          <p className="fine">{t('CSV tối đa 100 MB. ZIP ảnh: mỗi lớp là một thư mục. Dữ liệu nhập được sao chép vào workspace.')}</p>
        </section>
        <section id="csv-split" tabIndex={-1} className="card split-card">
          <div className="section-head">
            <h3>{t('Chia tập dữ liệu')}</h3>
            <span className="pill mint">
              <ShieldCheck size={12} />
              {t('TÁCH TẬP ĐỘC LẬP')}
            </span>
          </div>
          <div className="split-visual">
            <span style={{ width: visibleSplit.train * 100 + '%' }}>Train</span>
            <span style={{ width: visibleSplit.validation * 100 + '%' }}>Val</span>
            <span style={{ width: visibleSplit.test * 100 + '%' }}>Test</span>
          </div>
          <div className="split-inputs">
            {(['train', 'validation', 'test'] as SplitRatioKey[]).map((key) => (
              <label key={key}>
                {key}
                <input
                  aria-label={key + ' %'}
                  type="number"
                  min="1"
                  max="98"
                  disabled={!!selectedDataset?.splits}
                  value={Math.round(visibleSplit[key] * 100)}
                  onChange={(e) =>
                    edit((p) => {
                      p.data[key] = Number(e.target.value) / 100;
                    })
                  }
                />
                <small>%</small>
              </label>
            ))}
          </div>
          {!selectedDataset?.splits && (
            <p className={splitInvalid ? 'error-text' : 'fine'} role={splitInvalid ? 'alert' : undefined}>
              {txt(`Tổng tỷ lệ: ${splitSum}%`, `Split total: ${splitSum}%`)}
              {splitInvalid ? txt(' — cần bằng 100% để lưu và huấn luyện.', ' — must equal 100% to save and train.') : ''}
            </p>
          )}
          <p className="fine">
            {selectedDataset?.splits
              ? t('Tập dữ liệu sử dụng ranh giới đã nhập. Nhập dataset mới để thay đổi cách chia tập.')
              : null}
          </p>
          <NumberField
            label={selectedDataset?.splits ? 'Random seed' : t('Seed chia dữ liệu')}
            value={draft.training.seed}
            min={0}
            onChange={(v) =>
              edit((p) => {
                p.training.seed = v;
              })
            }
          />
          <label className="check">
            <input
              type="checkbox"
              disabled={draft.task === 'regression'}
              checked={draft.task !== 'regression' && draft.data.stratify}
              onChange={(e) =>
                edit((p) => {
                  p.data.stratify = e.target.checked;
                })
              }
            />
            {t('Giữ tỷ lệ các lớp (stratified)')}
          </label>
          <p className="fine">
            {t('Split có seed cố định. Các bước fit chỉ học từ tập train.')}
            {draft.data.dataset_id === 'cifar10'
              ? t(' CIFAR: tỷ lệ train/val áp dụng trong 50.000 ảnh train; test luôn 10.000 ảnh.')
              : ''}
          </p>
        </section>
      </div>
      {profile ? (
        <>
          <div className="stats">
            <Stat label={t('SỐ MẪU')} value={profile.rows.toLocaleString()} />
            <Stat
              label={t('ĐẶC TRƯNG / LỚP')}
              value={
                profile.kind === 'tabular'
                  ? `${draft.data.features.length || columns.length - 1} / ${columns.length - 1} features`
                  : `${profile.classes} classes`
              }
            />
            <Stat
              label={draft.task === 'regression' ? t('BÀI TOÁN') : t('SỐ LỚP')}
              value={draft.task === 'regression' ? t('Hồi quy') : profile.classes || t('Chọn target')}
            />
            <Stat
              label={t('DỮ LIỆU THIẾU')}
              value={profile.columns ? profile.columns.reduce((acc, c) => acc + c.missing, 0) : '-'}
            />
            <Stat label={txt('DÒNG TRÙNG', 'DUPLICATES')} value={profile.duplicates ?? 0} />
          </div>
          {(profile.duplicates ?? 0) > 0 && (
            <button
              className="secondary spaced"
              disabled={workerOffline}
              onClick={() => act(() => api('/datasets/' + draft.data.dataset_id + '/deduplicate', {}))}
            >
              {t('Tạo version mới · bỏ dòng trùng')}
            </button>
          )}
          {profile.warnings?.map((w) => (
            <div className="banner warning" key={t(w)} role="alert">
              <AlertCircle size={16} />
              {t(w)}
            </div>
          ))}
          <div className="grid-two">
            <section className="card">
              <h3>
                {draft.task === 'regression' ? t('Phân phối nhãn mục tiêu') : t('Phân phối lớp')}{' '}
                <span className="muted">{draft.task === 'regression' ? 'Regression' : 'Class balance'}</span>
              </h3>
              {draft.task === 'regression' ? (
                <div>
                  <p>Target: {draft.data.target}</p>
                  {profile.summary?.[draft.data.target] ? (
                    <pre>{JSON.stringify(profile.summary[draft.data.target], null, 2)}</pre>
                  ) : (
                    <p className="error-text" role="alert">
                      {txt(
                        `Cột nhãn "${draft.data.target}" không phải cột số liên tục. Hãy chọn cột số cho hồi quy hoặc chuyển sang phân loại.`,
                        `Target column "${draft.data.target}" is not numeric. Select a numeric column for regression or switch to classification.`,
                      )}
                    </p>
                  )}
                </div>
              ) : (
                <Chart>
                  <BarChart data={Object.entries(profile.class_counts || {}).map(([name, count]) => ({ name, count }))}>
                    <CartesianGrid vertical={false} stroke="#e7eae6" />
                    <XAxis dataKey="name" fontSize={11} />
                    <YAxis fontSize={11} />
                    <Tooltip />
                    <Bar dataKey="count" fill="var(--accent)" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </Chart>
              )}
            </section>
            <section className="card">
              <h3>{profile.kind === 'tabular' ? t('Dữ liệu thiếu theo cột') : t('Độ phân giải ảnh')}</h3>
              {profile.kind === 'tabular'
                ? columns.map((c) => (
                    <div className="column-stat" key={c.name}>
                      <span>
                        {c.name}
                        <small>{c.dtype}</small>
                      </span>
                      <span className={'pill ' + (c.missing ? 'amber' : 'mint')}>{c.missing} missing</span>
                    </div>
                  ))
                : Object.entries(profile.resolutions || { '32×32': 60000 }).map(([name, n]) => (
                    <div className="column-stat" key={name}>
                      <span>{name}</span>
                      <strong>{String(n)}</strong>
                    </div>
                  ))}
            </section>
          </div>
          {profile.kind === 'tabular' && (
            <section className="card">
              <div className="section-head">
                <h3 id="csv-features" tabIndex={-1}>{t('Chọn nhãn và đặc trưng')}</h3>
                <span className="fine">Task: {draft.task}</span>
              </div>
              <label>
                {t('Cột nhãn (target)')}
                <select
                  id="csv-target" aria-label={t('Cột nhãn (target)')}
                  value={draft.data.target}
                  onChange={(e) => {
                    const nextTarget = e.target.value;
                    edit((p) => {
                      p.data.target = nextTarget;
                      if (p.data.features.length) p.data.features = p.data.features.filter((x) => x !== nextTarget);
                    });
                    if (system?.engine_ready && selectedDataset) {
                      setProfile(null);
                      api('/datasets/' + draft.data.dataset_id + '/profile', { target: nextTarget }).catch(alertError);
                    }
                  }}
                >
                  {columns.map((c) => (
                    <option key={c.name} value={c.name}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <div className="feature-checks">
                {columns
                  .filter((c) => c.name !== draft.data.target)
                  .map((c) => (
                    <label className="check" key={c.name}>
                      <input
                        type="checkbox"
                        checked={!draft.data.features.length || draft.data.features.includes(c.name)}
                        onChange={(e) => {
                          const allFeatures = columns.filter((v) => v.name !== draft.data.target).map((v) => v.name);
                          const chosen = draft.data.features.length ? draft.data.features : allFeatures;
                          const next = e.target.checked
                            ? [...new Set([...chosen, c.name])]
                            : chosen.filter((x) => x !== c.name);
                          if (!next.length) {
                            setError(
                              txt(
                                'Cần giữ ít nhất một cột đặc trưng để huấn luyện.',
                                'Keep at least one feature column for training.',
                              ),
                            );
                            return;
                          }
                          setError('');
                          edit((p) => {
                            p.data.features = next.length === allFeatures.length ? [] : next;
                          });
                        }}
                      />
                      {c.name}
                    </label>
                  ))}
              </div>
              <p className="fine">{t('Danh sách rỗng nghĩa là dùng mọi đặc trưng. Khi đổi target, nhấn Khám phá lại để cập nhật phân phối.')}</p>
              {draft.task !== 'regression' && (
                <label>
                  {t('Số lớp')}
                  <input
                    type="number"
                    value={draft.classes}
                    min={2}
                    onChange={(e) =>
                      edit((p) => {
                        p.classes = Number(e.target.value);
                      })
                    }
                  />
                </label>
              )}
            </section>
          )}
          {profile.kind === 'tabular' && (
            <div className="grid-two">
              {Object.entries(profile.histograms || {})
                .slice(0, 4)
                .map(([name, h]) => (
                  <section className="card" key={name}>
                    <h3>{name}</h3>
                    <Chart>
                      <BarChart data={h.counts.map((count, i) => ({ name: h.bins[i].toFixed(1), count }))}>
                        <XAxis dataKey="name" fontSize={10} />
                        <YAxis fontSize={10} />
                        <Tooltip />
                        <Bar dataKey="count" fill="var(--accent)" />
                      </BarChart>
                    </Chart>
                  </section>
                ))}
            </div>
          )}
          {profile.kind === 'tabular' && profile.correlation && (
            <section className="card">
              <h3>{t('Tương quan đặc trưng · Correlation')}</h3>
              <p className="fine">
                {profile.correlation_policy}
                {t('. Tương quan không chứng minh quan hệ nhân quả.')}
              </p>
              <div className="table-scroll">
                <table className="matrix">
                  <thead>
                    <tr>
                      <th />
                      {Object.keys(profile.correlation).map((k) => (
                        <th key={k}>{k}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {Object.keys(profile.correlation).map((a) => (
                      <tr key={a}>
                        <th>{a}</th>
                        {Object.keys(profile.correlation!).map((b) => {
                          const val = profile.correlation![a][b];
                          return (
                            <td
                              key={b}
                              style={{
                                background:
                                  val === null
                                    ? 'var(--surface-muted)'
                                    : `rgba(var(--heatmap-rgb),${Math.abs(val) * 0.65})`,
                              }}
                            >
                              {val?.toFixed(2) ?? '-'}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          {profile.kind === 'tabular' && (
            <section className="card">
              <h3>{t('Preview · 30 dòng đầu')}</h3>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      {columns.map((c) => (
                        <th key={c.name}>{c.name}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {tabularPreviewRows.map((row, i) => (
                      <tr key={i}>
                        {columns.map((c) => (
                          <td key={c.name}>{row[c.name] ?? <span className="missing">missing</span>}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          {profile.kind === 'image' && (
            <section className="card">
              <h3>{t('Ảnh mẫu')}</h3>
              <div className="image-gallery">
                {imagePreviewNames.map((name) => (
                  <figure key={name}>
                    <img
                      src={'/api/v1/datasets/' + draft.data.dataset_id + '/image?name=' + encodeURIComponent(name)}
                      alt={name}
                    />
                    <figcaption>{name.split('/')[0]}</figcaption>
                  </figure>
                ))}
              </div>
            </section>
          )}
        </>
      ) : (
        <section className="empty card">
          <div className="empty-symbol">
            <Database size={30} />
          </div>
          <h3>{t('Nhìn gần hơn vào dữ liệu')}</h3>
          <p>{t('Nhấn “Khám phá dữ liệu” để xem mẫu, phân phối lớp và những điều cần chú ý.')}</p>
          <small>{t('Tác vụ dữ liệu xếp hàng cùng training để bảo vệ bộ nhớ máy.')}</small>
        </section>
      )}
      <section className="card">
        <div className="section-head">
          <h3>{t('Preview trước / sau preprocessing')}</h3>
          <button
            className="secondary"
            disabled={workerOffline || modalityMismatch || !selectedDataset || !validation?.ok}
            onClick={() => act(() => api('/preview', draft))}
          >
            {t('Xem biến đổi')}
          </button>
        </div>
        <p className="fine">{t('Lấy sample thật. Preprocessing được fit chỉ trên train; preview không sửa config.')}</p>
        {transformPreview &&
          (transformPreview.kind === 'tabular' ? (
            <div className="grid-two">
              <pre>{JSON.stringify(transformPreview.before, null, 2)}</pre>
              <pre>{JSON.stringify({ features: transformPreview.features, values: transformPreview.after }, null, 2)}</pre>
            </div>
          ) : (
            <div className="preview-images">
              <figure>
                <img src={String(transformPreview.before)} alt={t('Ảnh gốc sau resize')} />
                <figcaption>{t('Trước augmentation')}</figcaption>
              </figure>
              <ArrowRight />
              <figure>
                <img src={String(transformPreview.after)} alt="Sau train augmentation" />
                <figcaption>Sau augmentation · train only</figcaption>
              </figure>
            </div>
          ))}
      </section>
      {draft.backend === 'torch' && (
        <section className="card">
          <h3>{inputMode === 'image' ? t('Tiền xử lý ảnh · áp dụng đúng tập') : t('Cấu hình đầu vào Tensor · PyTorch')}</h3>
          <label>
            {t('Dạng đầu vào dữ liệu')}
            <select
              aria-label={t('Dạng đầu vào dữ liệu')}
              value={inputMode}
              onChange={(e) => {
                const next = e.target.value as InputMode;
                edit((p) => {
                  p.data.input_mode = next;
                  const model = p.graphs.find((g) => g.kind === 'model');
                  const inp = model?.nodes.find((n) => n.type === 'Input');
                  if (inp) {
                    if (next === 'image') inp.params.shape = ['B', 3, p.data.image_size, p.data.image_size];
                    else if (next === 'tabular') inp.params.shape = ['B', 4];
                    else if (next === 'sequence_cl') inp.params.shape = ['B', 1, 4];
                    else inp.params.shape = ['B', 4, 1];
                  }
                  const dg = p.graphs.find((g) => g.kind === 'data');
                  if (dg && next === 'image') {
                    dg.nodes = dg.nodes.filter((n) => ['Dataset', 'Split'].includes(n.type));
                    if (dg.nodes.length === 2) {
                      dg.edges = [
                        { source: dg.nodes[0].id, target: dg.nodes[1].id, source_port: 'out', target_port: 'in', order: 0 },
                      ];
                    }
                    if (['iris', 'diabetes'].includes(p.data.dataset_id)) p.data.dataset_id = 'cifar10';
                  } else if (dg && next !== 'image') {
                    if (p.data.dataset_id === 'cifar10' || p.data.dataset_id === 'diabetes') p.data.dataset_id = 'iris';
                    if (dg.nodes.length <= 2) {
                      const stepTypes = ['Dataset', 'Split', 'Imputer', 'StandardScaler', 'OneHotEncoder'];
                      dg.nodes = stepTypes.map((tp, idx) => ({
                        id: 'd' + idx,
                        type: tp,
                        version: 1,
                        params: {},
                        position: { x: idx * 210, y: 100 },
                      }));
                      dg.edges = stepTypes.slice(0, -1).map((_, idx) => ({
                        source: 'd' + idx,
                        target: 'd' + (idx + 1),
                        source_port: 'out',
                        target_port: 'in',
                        order: 0,
                      }));
                    }
                  }
                });
              }}
            >
              <option value="image">{t('Ảnh 2D · [B, 3, H, W]')}</option>
              <option value="tabular">{t('Dữ liệu bảng · [B, F]')}</option>
              <option value="sequence_cl">{t('Chuỗi 1D (Conv1D) · [B, C, L]')}</option>
              <option value="sequence_lf">{t('Chuỗi 1D (RNN / GRU / Transformer) · [B, L, F]')}</option>
            </select>
          </label>
          {inputMode === 'image' ? (
            <div className="form-grid">
              <NumberField
                label={t('Số lớp ảnh')}
                value={draft.classes}
                min={2}
                onChange={(v) =>
                  edit((p) => {
                    p.classes = v;
                    const model = p.graphs.find((g) => g.kind === 'model');
                    const head = model ? [...model.nodes].reverse().find((n) => n.type === 'Linear') : undefined;
                    if (head) head.params.out_features = v;
                  })
                }
              />
              <NumberField
                label={t('Kích thước ảnh')}
                value={draft.data.image_size}
                min={8}
                max={256}
                onChange={(v) =>
                  edit((p) => {
                    p.data.image_size = v;
                    const model = p.graphs.find((g) => g.kind === 'model');
                    const inp = model?.nodes.find((n) => n.type === 'Input');
                    if (inp) inp.params.shape = ['B', 3, v, v];
                  })
                }
              />
              {(['normalize', 'augment_flip', 'augment_crop'] as ImageToggleKey[]).map((k) => (
                <label className="check" key={k}>
                  <input
                    type="checkbox"
                    checked={draft.data[k]}
                    onChange={(e) =>
                      edit((p) => {
                        p.data[k] = e.target.checked;
                      })
                    }
                  />
                  {IMAGE_TOGGLE_LABELS[k]}
                </label>
              ))}
            </div>
          ) : (
            <p className="fine">
              {t('Dùng DataGraph để cấu hình Imputer / Scaler / OneHotEncoder (chỉ fit trên train). Tensor đầu ra được định hình theo Input shape trong ModelGraph.')}
            </p>
          )}
        </section>
      )}
    </>
  );
}
