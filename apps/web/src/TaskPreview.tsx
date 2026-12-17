import React from 'react';
import { getLanguage, t } from './i18n';
import type {
  ClassificationPreviewRow,
  DetectionPreviewRow,
  ImageReconstructionPreviewRow,
  SegmentationPreviewRow,
  TaskRunDetail,
  TimeSeriesPreviewRow,
} from './types';

const MASK_COLORS = ['transparent', '#a78bfa', '#34d399', '#f59e0b', '#f472b6', '#60a5fa'];

function Mask({ values }: { values: number[][] }) {
  const height = values.length;
  const width = values[0]?.length || 0;
  const paths: Record<number, string[]> = {};
  values.forEach((row, y) => {
    let start = 0;
    for (let x = 1; x <= width; x++) {
      if (x === width || row[x] !== row[start]) {
        const label = row[start];
        if (label) (paths[label] ??= []).push(`M${start} ${y}h${x - start}v1h-${x - start}z`);
        start = x;
      }
    }
  });
  return (
    <svg viewBox={`0 0 ${width} ${height}`}>
      {Object.entries(paths).map(([label, lines]) => (
        <path
          key={label}
          d={lines.join(' ')}
          fill={MASK_COLORS[1 + ((Number(label) - 1) % (MASK_COLORS.length - 1))]}
          fillOpacity=".6"
        />
      ))}
    </svg>
  );
}

export function TaskPreview({ run }: { run: TaskRunDetail | null }) {
  const rows = run?.predictions || [];
  const task = run?.spec?.config?.task;
  const en = getLanguage() === 'en';
  const txt = (vi: string, english: string) => (en ? english : vi);
  if (!run || !rows.length) return null;

  if (task === 'time_series') {
    const seriesRows = rows as TimeSeriesPreviewRow[];
    return (
      <section className="card">
        <h2>{txt('Dự báo trên validation', 'Validation forecast')}</h2>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{t('Thật')}</th>
                <th>{t('Dự đoán')}</th>
              </tr>
            </thead>
            <tbody>
              {seriesRows.slice(0, 30).map((r, i) => (
                <tr key={i}>
                  <td>{r.truth.toFixed(4)}</td>
                  <td>{r.predicted.toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    );
  }

  if (task === 'image_reconstruction') {
    const reconstructionRows = rows as ImageReconstructionPreviewRow[];
    return (
      <section className="card">
        <h2>{t('Ảnh gốc và ảnh tái tạo')}</h2>
        <p className="fine">
          {txt(
            'Ảnh gốc bên trái, ảnh tái tạo bên phải.',
            'Original image on the left, reconstructed output on the right.',
          )}
        </p>
        <div className="task-preview-grid">
          {reconstructionRows.map((r, i) => (
            <div className="task-mask-pair" key={i}>
              <figure style={{ margin: 0 }}>
                <img src={r.image} alt={`${txt('Ảnh gốc', 'Original')} ${i + 1}`} />
                <figcaption className="fine">{txt('Ảnh gốc', 'Original')}</figcaption>
              </figure>
              <figure style={{ margin: 0 }}>
                <img
                  src={r.reconstruction}
                  alt={`${txt('Ảnh tái tạo', 'Reconstruction')} ${i + 1}`}
                />
                <figcaption className="fine">{txt('Ảnh tái tạo', 'Reconstruction')}</figcaption>
              </figure>
            </div>
          ))}
        </div>
      </section>
    );
  }

  if (task === 'segmentation') {
    const segRows = rows as SegmentationPreviewRow[];
    const labels: string[] = run.manifest?.labels || [];
    const multiclass = run.spec?.config?.segmentation_mode === 'multiclass';
    return (
      <section className="card">
        <h2>{t('Mask trên validation')}</h2>
        <p className="fine">
          {multiclass
            ? txt(
                'Nhãn thật bên trái; dự đoán bên phải. Màu theo từng lớp bên dưới.',
                'Ground truth on the left; prediction on the right. Class colors shown below.',
              )
            : t('Nhãn thật bên trái; dự đoán bên phải. Màu tím là foreground.')}
        </p>
        {multiclass && labels.length > 0 && (
          <div className="row" style={{ marginBottom: 12 }}>
            {labels.map((name, idx) => (
              <span className="pill" key={name + idx}>
                {idx > 0 && (
                  <span
                    aria-hidden="true"
                    style={{
                      width: 10,
                      height: 10,
                      borderRadius: 2,
                      display: 'inline-block',
                      background: MASK_COLORS[1 + ((idx - 1) % (MASK_COLORS.length - 1))],
                    }}
                  />
                )}
                {idx}: {name}
              </span>
            ))}
          </div>
        )}
        <div className="task-preview-grid">
          {segRows.slice(0, 4).map((r, i) => (
            <div className="task-mask-pair" key={i}>
              {[r.truth, r.mask].map((mask, k) => (
                <div className="task-image-preview" key={k}>
                  <img src={r.image} alt={k ? t('Mask dự đoán') : t('Mask nhãn thật')} />
                  <Mask values={mask} />
                </div>
              ))}
            </div>
          ))}
        </div>
      </section>
    );
  }

  if (task === 'detection') {
    const detRows = rows as DetectionPreviewRow[];
    const labels: string[] = run.manifest?.labels || [];
    const size = run.spec?.config?.image_size || 128;
    return (
      <section className="card">
        <h2>{t('Bounding boxes trên validation')}</h2>
        <p className="fine">
          {t('Xanh lá: nhãn thật. Tím: dự đoán confidence ≥ 0.5. Ảnh được resize theo cấu hình.')}
        </p>
        <div className="task-preview-grid">
          {detRows.slice(0, 4).map((r, i) => (
            <div className="task-image-preview" key={i}>
              <img src={r.image} alt={`Validation sample ${i + 1}`} />
              <svg viewBox={`0 0 ${size} ${size}`}>
                {r.truth.boxes.map((b, j) => {
                  const lbl = r.truth.labels?.[j];
                  const lname = (lbl !== undefined && labels[lbl]) || `class ${lbl ?? 1}`;
                  return (
                    <g key={'t' + j}>
                      <title>{`${txt('Thật', 'Truth')}: ${lname}`}</title>
                      <rect
                        x={b[0]}
                        y={b[1]}
                        width={b[2] - b[0]}
                        height={b[3] - b[1]}
                        stroke="#34d399"
                        strokeWidth="1.5"
                        fill="none"
                      />
                    </g>
                  );
                })}
                {r.prediction.boxes.map((b, j) => {
                  const score = r.prediction.scores[j];
                  if (score < 0.5) return null;
                  const lbl = r.prediction.labels?.[j];
                  const lname = (lbl !== undefined && labels[lbl]) || `class ${lbl ?? 1}`;
                  const tag = `${lname} ${(score * 100).toFixed(0)}%`;
                  return (
                    <g key={'p' + j}>
                      <title>{tag}</title>
                      <rect
                        x={b[0]}
                        y={b[1]}
                        width={b[2] - b[0]}
                        height={b[3] - b[1]}
                        stroke="#a78bfa"
                        strokeWidth="1.5"
                        fill="none"
                      />
                      <text
                        x={Math.max(2, b[0])}
                        y={Math.max(9, b[1] - 2)}
                        fontSize="8"
                        fill="#a78bfa"
                      >
                        {tag}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
          ))}
        </div>
      </section>
    );
  }

  const classRows = rows as ClassificationPreviewRow[];
  return (
    <section className="card">
      <h2>{t('Dự đoán trên validation')}</h2>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>{t('Mẫu')}</th>
              <th>{t('Nhãn thật')}</th>
              <th>{t('Dự đoán')}</th>
              <th>Confidence</th>
            </tr>
          </thead>
          <tbody>
            {classRows.slice(0, 20).map((r, i) => (
              <tr key={i}>
                <td>{i + 1}</td>
                <td>{run.manifest?.labels?.[r.truth] || r.truth}</td>
                <td>{run.manifest?.labels?.[r.predicted] || r.predicted}</td>
                <td>{(Math.max(...r.scores) * 100).toFixed(1)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
