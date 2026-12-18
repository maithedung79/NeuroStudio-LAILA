import React from 'react';
import GraphEditor from '../GraphEditor';
import { ModelSettings } from '../ParameterFields';
import { t } from '../i18n';
import { LineChart, Line, XAxis, YAxis, Tooltip } from 'recharts';
import { Layers3, RotateCcw, RotateCw } from 'lucide-react';
import { Chart, CodeView } from './components';
import type {
  BlockSpec,
  ExplanationResult,
  FeatureMapsResult,
  InputMode,
  Project,
  RunDetail,
  SavedProjectRecord,
  ValidationResult,
} from '../types';
import type { Act, Api } from './contracts';

type ToyTensorKey = 'input' | 'kernel' | 'convolution' | 'pool';

export interface ModelLabProps {
  api: Api;
  act: Act;
  txt: (vi: string, en: string) => string;
  record: SavedProjectRecord;
  draft: Project;
  registry: BlockSpec[];
  validation: ValidationResult | null;
  advanced: boolean;
  inputMode: InputMode;
  canUndo: boolean;
  canRedo: boolean;
  onHistory: (back: boolean) => void;
  edit: (fn: (project: Project) => void) => void;
  run: RunDetail | null;
  featureMaps: FeatureMapsResult | null;
  explanation: ExplanationResult | null;
}

export function ModelLab({
  api,
  act,
  txt,
  record,
  draft,
  registry,
  validation,
  advanced,
  inputMode,
  canUndo,
  canRedo,
  onHistory,
  edit,
  run,
  featureMaps,
  explanation,
}: ModelLabProps) {
  const modelGraph = draft.graphs.find((g) => g.kind === 'model');

  return (
    <>
      <div className="model-summary">
        <span>
          <span className={'status-dot ' + (!validation?.ok ? 'bad' : '')} />
          {validation?.ok ? t('Graph hợp lệ') : t('Cần kiểm tra graph')}
        </span>
        <span>
          <Layers3 size={15} />
          {validation?.parameters?.toLocaleString() || 0} {txt('tham số', 'parameters')}
        </span>
        <span>{draft.backend === 'torch' ? 'PyTorch · float32' : 'scikit-learn · CPU'}</span>
        {draft.backend === 'torch' && validation?.memory_estimate && (
          <span title={validation.memory_estimate.note}>
            ~{validation.memory_estimate.layer_outputs_mb.toFixed(1)} MB layer outputs · estimate
          </span>
        )}
        <div className="grow" />
        <button className="icon-btn" onClick={() => onHistory(true)} aria-label={txt('Hoàn tác', 'Undo')} disabled={!canUndo}>
          <RotateCcw size={16} />
        </button>
        <button className="icon-btn" onClick={() => onHistory(false)} aria-label={txt('Làm lại', 'Redo')} disabled={!canRedo}>
          <RotateCw size={16} />
        </button>
      </div>
      <section className="card">
        {draft.backend === 'torch' ? (
          <details className="layer-settings-drawer" open={advanced}>
            <summary>{t('Tham số mô hình')}</summary>
            <ModelSettings key={record.id} draft={draft} edit={edit} registry={registry} />
          </details>
        ) : (
          <ModelSettings key={record.id} draft={draft} edit={edit} registry={registry} />
        )}
      </section>
      <GraphEditor key={record.id} draft={draft} edit={edit} registry={registry} validation={validation} />
      <section className="card">
        <h3>Model summary</h3>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Block</th>
                <th>Output shape</th>
                <th>Parameters</th>
              </tr>
            </thead>
            <tbody>
              {(modelGraph?.nodes || []).map((n) => (
                <tr key={n.id}>
                  <td>
                    {n.type} <span className="muted">{n.id}</span>
                  </td>
                  <td>{JSON.stringify(validation?.inferred?.[n.id]?.shape || 'estimator')}</td>
                  <td>{validation?.parameter_counts?.[n.id] || 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      {advanced && <CodeView api={api} draft={draft} act={act} />}
      {draft.backend === 'torch' &&
        inputMode === 'image' &&
        run?.state === 'COMPLETED' &&
        (!run.manifest?.input_mode || run.manifest.input_mode === 'image') && (
          <section className="card">
            <div className="section-head">
              <h3>Feature maps · best checkpoint</h3>
              <button className="secondary" onClick={() => act(() => api('/runs/' + run.id + '/feature-maps', {}))}>
                {txt('Xem với đầu vào minh họa', 'View illustrative input')}
              </button>
            </div>
            {featureMaps && (
              <>
                <p className="fine">
                  {featureMaps.layer} · {JSON.stringify(featureMaps.shape)} · {featureMaps.note}
                </p>
                <div className="image-gallery">
                  {featureMaps.images.map((m) => (
                    <figure key={m.channel}>
                      <img src={m.image} alt={'Channel ' + m.channel} />
                      <figcaption>
                        {t('kênh')} {m.channel} · [{m.min.toFixed(2)}, {m.max.toFixed(2)}]
                      </figcaption>
                    </figure>
                  ))}
                </div>
                {featureMaps.diagnostics && (
                  <details>
                    <summary>{t('Độ nhạy và gradient của mô hình')}</summary>
                    <p>{featureMaps.diagnostics.objective}</p>
                    <p>{featureMaps.diagnostics.elapsed_seconds.toFixed(3)} s</p>
                    <img
                      src={featureMaps.diagnostics.saliency_image}
                      alt="Input saliency"
                      style={{ width: 192, imageRendering: 'pixelated' }}
                    />
                    <div className="table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Parameter</th>
                            <th>Gradient L2</th>
                            <th>Weight L2</th>
                          </tr>
                        </thead>
                        <tbody>
                          {featureMaps.diagnostics.gradient_norms.map((g) => (
                            <tr key={g.layer}>
                              <td>{g.layer}</td>
                              <td>{g.gradient_l2.toExponential(3)}</td>
                              <td>{g.parameter_l2.toExponential(3)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                )}
              </>
            )}
          </section>
        )}
      {draft.backend === 'torch' && (
        <section className="card">
          <div className="section-head">
            <h3>{t('Nhìn thấy phép tính')}</h3>
            <button className="secondary" onClick={() => act(() => api('/explain', {}))}>
              {t('Minh họa bằng PyTorch')}
            </button>
          </div>
          {explanation && (
            <>
              <p className="fine">{explanation.note}</p>
              <div className="grid-two">
                <Chart>
                  <LineChart data={explanation.activations}>
                    <XAxis dataKey="x" fontSize={10} />
                    <YAxis fontSize={10} />
                    <Tooltip />
                    {['ReLU', 'Sigmoid', 'Tanh'].map((k, i) => (
                      <Line
                        key={k}
                        dataKey={k}
                        stroke={['var(--accent)', 'var(--accent-secondary)', 'var(--success)'][i]}
                        dot={false}
                      />
                    ))}
                  </LineChart>
                </Chart>
                <div className="toy-tensors">
                  {(['input', 'kernel', 'convolution', 'pool'] as ToyTensorKey[]).map((k) => (
                    <div key={k}>
                      <small>{k}</small>
                      <table className="matrix">
                        <tbody>
                          {explanation[k].map((row, i) => (
                            <tr key={i}>
                              {row.map((v, j) => (
                                <td key={j}>{v.toFixed(2)}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </section>
      )}
    </>
  );
}
