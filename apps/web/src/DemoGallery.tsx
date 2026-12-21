import { useState } from 'react';
import { ArrowRight, ChevronDown, ChevronUp, Cpu, Layers3 } from 'lucide-react';
import { getLanguage, t } from './i18n';

const demos = [
  ['iris', 'Iris · Logistic regression', 'Phân loại đầu tiên · 150 mẫu, 4 đặc trưng', 'blue'],
  ['regression', 'Diabetes · Ridge', 'Dự đoán giá trị liên tục · 442 mẫu', 'teal'],
  ['cifar10', 'CIFAR-10 · CNN', 'Xây mạng từ các lớp · cần PyTorch và tải dữ liệu', 'violet'],
  ['iris_rf', 'Iris · Random forest', 'So sánh nhiều cây quyết định', 'blue'],
  ['iris_svm', 'Iris · SVM', 'Khám phá ranh giới phân loại phi tuyến', 'violet'],
  ['iris_pca', 'Iris · PCA', 'Giảm chiều trước khi phân loại', 'blue'],
  ['diabetes_forest', 'Diabetes · Random forest', 'So sánh mô hình hồi quy', 'teal'],
  ['iris_mlp', 'Iris · PyTorch MLP', 'Mạng nơ-ron đa tầng cho dữ liệu bảng · cần PyTorch', 'violet'],
  ['iris_seq', 'Iris · Conv1D + GRU', 'Mạng 1D cho chuỗi đặc trưng · cần PyTorch', 'teal'],
  ['iris_res_mlp', 'Iris · Residual Skip (Add)', 'Nhánh nối tắt Add giúp giữ luồng gradient · cần PyTorch', 'violet'],
  ['iris_concat_mlp', 'Iris · Dual Branch Concat', 'Hai nhánh song song ghép qua Concatenate · cần PyTorch', 'blue'],
  ['diabetes_mlp', 'Diabetes · PyTorch Hồi quy', 'Dự đoán giá trị liên tục bằng ModelGraph PyTorch · cần PyTorch', 'teal'],
  ['diabetes_seq_reg', 'Diabetes · Conv1D Hồi quy', 'Mạng Conv1D hồi quy chuỗi đặc trưng · cần PyTorch', 'teal'],
];
const TORCH_TEMPLATES = new Set(['cifar10', 'iris_mlp', 'iris_seq', 'iris_res_mlp', 'iris_concat_mlp', 'diabetes_mlp', 'diabetes_seq_reg']);

function TemplateArt({ model }: { model: string }) {
  const tree = model.endsWith('_rf') || model.endsWith('forest');
  const regression = model === 'regression';
  const pca = model === 'iris_pca';
  const svm = model === 'iris_svm';
  const neural =
    model === 'iris_mlp' ||
    model === 'iris_seq' ||
    model === 'iris_res_mlp' ||
    model === 'iris_concat_mlp' ||
    model === 'diabetes_mlp' ||
    model === 'diabetes_seq_reg';
  const indexes = Array.from({ length: 32 }, (_, i) => i);
  return (
    <svg viewBox="0 0 240 84" className="template-sketch" aria-hidden="true">
      {model === 'cifar10' || neural ? (
        [0, 1, 2, 3, 4].map((i) => {
          const h = [62, 54, 46, 32, 24][i],
            x = 35 + i * 36;
          return (
            <g key={i}>
              {i < 4 && <path d={'M' + x + ' 42h36'} stroke="currentColor" strokeDasharray="3 3" />}
              {[2, 1, 0].map((j) => (
                <rect
                  key={j}
                  x={x + j * 5}
                  y={42 - h / 2 + j * 3}
                  width={20}
                  height={h}
                  rx={3}
                  fill="var(--sketch)"
                  stroke="currentColor"
                  strokeWidth={1.6}
                  transform={'skewY(-18) translate(0 ' + x * 0.325 + ')'}
                />
              ))}
            </g>
          );
        })
      ) : tree ? (
        [0, 1, 2].map((i) => (
          <g key={i} transform={'translate(' + (54 + i * 66) + ',13)'}>
            <path
              d="M0 2V16H-16V29M0 16H16V29M-16 29V42H-24V55M16 29V42H24V55M-16 42H-8V55M16 42H8V55"
              stroke="currentColor"
              strokeWidth="1.6"
              fill="none"
            />
            {[
              [0, 2],
              [-16, 29],
              [16, 29],
              [-24, 55],
              [-8, 55],
              [8, 55],
              [24, 55],
            ].map(([x, y], j) => (
              <circle key={j} cx={x} cy={y} r={4} fill={j <= 2 ? 'currentColor' : 'var(--secondary-ink)'} />
            ))}
          </g>
        ))
      ) : (
        <>
          {indexes.map((i) => {
            const angle = i * 2.4,
              a = i % 2,
              r = 3 + Math.sqrt(i) * 3.9;
            const x = regression || pca ? 22 + i * 6.2 : 120 + (a ? 1 : -1) * 40 + Math.cos(angle) * r * 1.8;
            const y =
              regression || pca
                ? 66 - i * 1.55 + Math.sin(i * 47) * (9 + 5 * Math.cos(i * 10))
                : 42 + (a ? -8 : 8) + Math.sin(angle) * r;
            return (
              <circle
                key={i}
                cx={x}
                cy={y}
                r={2.9 + (i % 3) * 0.25}
                opacity={0.6 + (i % 3) * 0.19}
                fill={a && !regression ? 'var(--secondary-ink)' : 'currentColor'}
              />
            );
          })}
          <path
            d={regression || pca ? 'M15 68L225 13' : svm ? 'M132 4C169 53 72 34 104 82' : 'M105 5L135 79'}
            stroke="var(--line-ink)"
            strokeWidth="2"
            strokeDasharray={regression ? undefined : '5 4'}
            fill="none"
          />
          {pca && <path d="M109 5L130 79" stroke="var(--line-ink)" strokeWidth="1.5" strokeDasharray="3 4" />}
        </>
      )}
    </svg>
  );
}

export function DemoGallery({ onCreate, busy, tabularOnly = false, torchEnabled = false }: { tabularOnly?: boolean; torchEnabled?:boolean; onCreate: (key: string) => void; busy: boolean }) {
  const available = tabularOnly ? demos.filter(([key]) => torchEnabled ? key!=='cifar10' : !TORCH_TEMPLATES.has(key)) : demos;
  const [all, setAll] = useState(false);
  const en = getLanguage() === 'en';
  return (
    <section className="demo-section" aria-label={t('Dự án mẫu')}>
      <div className="demo-heading">
        <h2>{en ? 'Project templates' : 'Dự án mẫu'}</h2>
        <button className="text-btn" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? (en ? 'Show less' : 'Thu gọn') : en ? 'View all ' + available.length : 'Xem cả ' + available.length + ' mẫu'}
          {all ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
        </button>
      </div>
      <div className="demo-gallery">
        {available.slice(0, all ? available.length : 3).map(([key, title, description, tone]) => (
          <button key={key} disabled={busy} className={'card demo-card ' + tone} onClick={() => onCreate(key)}>
            <div className="template-preview">
              <TemplateArt model={key} />
            </div>
            <small>
              {TORCH_TEMPLATES.has(key) ? (
                <>
                  <Layers3 size={13} />
                  PyTorch · GPU / CPU
                </>
              ) : (
                <>
                  <Cpu size={13} />
                  CPU · {en ? 'Offline' : 'Ngoại tuyến'}
                </>
              )}
            </small>
            <h3>{title}</h3>
            <p>{t(description)}</p>
            <strong>
              {t('Tạo dự án')} <ArrowRight size={15} />
            </strong>
          </button>
        ))}
      </div>
    </section>
  );
}
