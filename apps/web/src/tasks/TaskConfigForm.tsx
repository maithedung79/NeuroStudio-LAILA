import React, { type Dispatch, type SetStateAction, useRef } from 'react';
import { Play } from 'lucide-react';
import { getLanguage, t } from '../i18n';
import { statusNames, terminal } from '../jobLabels';
import { TrainingObjectives } from '../TrainingObjectives';
import type {
  AdvancedTaskId,
  RunSummary,
  SegmentationLoss,
  SegmentationMode,
  TaskCatalog,
  TaskDatasetEntry,
  TaskNullableNumericField,
  TaskNumericField,
  TaskOptimizer,
  TaskStudyRunDetail,
  TaskTrainingConfig,
  TaskTrainingDraft,
} from '../types';
import type { Api } from '../workspace/contracts';
import { TaskDatasetImport } from './TaskDatasetImport';
import {
  MODEL_NAMES,
  TASK_NAMES,
  formatValidationMessage,
  isAdvancedTaskId,
  validateStudyLearningRates,
} from './validation';

const OPTIMIZERS: readonly TaskOptimizer[] = ['AdamW', 'Adam', 'SGD'];

export interface TaskConfigFormProps {
  api: Api;
  account: boolean;
  busy: boolean;
  active: boolean;
  missingEngine: boolean;
  needsNlp: boolean;
  catalog: TaskCatalog;
  config: TaskTrainingDraft;
  setConfig: Dispatch<SetStateAction<TaskTrainingDraft>>;
  datasets: TaskDatasetEntry[];
  dataset: TaskDatasetEntry | undefined;
  jobs: RunSummary[];
  study: TaskStudyRunDetail | null;
  selectStudy: (id: string, initial?: TaskStudyRunDetail | null) => void;
  currentStudy: () => boolean;
  rates: string;
  setRates: (value: string) => void;
  textColumn: string;
  setTextColumn: (value: string) => void;
  targetColumn: string;
  setTargetColumn: (value: string) => void;
  seriesValue: string;
  setSeriesValue: (value: string) => void;
  seriesTime: string;
  setSeriesTime: (value: string) => void;
  seriesWindow: number;
  setSeriesWindow: (value: number) => void;
  seriesHorizon: number;
  setSeriesHorizon: (value: number) => void;
  chooseTask: (task: AdvancedTaskId) => void;
  onTrainSubmit: () => void;
  onMessage: (message: string) => void;
  onError: (error: unknown) => void;
  act: (fn: () => Promise<void>, relevant?: () => boolean) => Promise<void>;
}

export function TaskConfigForm({
  api,
  account,
  busy,
  active,
  missingEngine,
  needsNlp,
  catalog,
  config,
  setConfig,
  datasets,
  dataset,
  jobs,
  study,
  selectStudy,
  currentStudy,
  rates,
  setRates,
  textColumn,
  setTextColumn,
  targetColumn,
  setTargetColumn,
  seriesValue,
  setSeriesValue,
  seriesTime,
  setSeriesTime,
  seriesWindow,
  setSeriesWindow,
  seriesHorizon,
  setSeriesHorizon,
  chooseTask,
  onTrainSubmit,
  onMessage,
  onError,
  act,
}: TaskConfigFormProps) {
  const en = getLanguage() === 'en';
  const txt = (vi: string, english: string) => (en ? english : vi);
  const form = useRef<HTMLFormElement>(null);

  const updateField = <K extends keyof TaskTrainingDraft>(key: K, value: TaskTrainingDraft[K]) => {
    setConfig((prev) => ({ ...prev, [key]: value }));
  };

  const updateObjectiveField = (key: string, value: unknown) => {
    setConfig((prev) => ({ ...prev, [key]: value }) as TaskTrainingDraft);
  };

  const renderNumberField = (
    key: TaskNumericField | TaskNullableNumericField,
    label: string,
    min: number,
    max: number,
    step: number | 'any' = 1,
  ) => {
    const rawValue = config[key];
    const displayValue = rawValue === null ? '' : rawValue;
    return (
      <label>
        {label}
        <input
          aria-label={label}
          type="number"
          required
          value={displayValue}
          min={min}
          max={max}
          step={step}
          onChange={(e) =>
            updateField(key, e.target.value === '' ? '' : Number(e.target.value))
          }
        />
      </label>
    );
  };

  const taskKeys = (Object.keys(catalog.models) as string[]).filter(isAdvancedTaskId);
  const modelChoices = (catalog.models[config.task] || []).filter(
    (m) => !account || !['hf_classifier', 'hf_causal'].includes(m),
  );
  const isVisionTask =
    config.task.includes('image') ||
    config.task === 'segmentation' ||
    config.task === 'detection';

  return (
    <form
      ref={form}
      className="card task-config"
      onSubmit={(e) => {
        e.preventDefault();
        onTrainSubmit();
      }}
    >
      <h2>{t('Cấu hình thử nghiệm')}</h2>
      <label>
        {t('Tên thử nghiệm')}
        <input
          required
          maxLength={120}
          value={config.name}
          onChange={(e) => updateField('name', e.target.value)}
        />
      </label>
      <label>
        {t('Bài toán')}
        <select
          aria-label={t('Bài toán')}
          value={config.task}
          onChange={(e) => {
            if (isAdvancedTaskId(e.target.value)) chooseTask(e.target.value);
          }}
        >
          {taskKeys.map((task) => (
            <option key={task} value={task}>
              {t(TASK_NAMES[task] || task)}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t('Mô hình')}
        <select
          aria-label={t('Mô hình')}
          value={config.model}
          onChange={(e) => {
            const nextModel = e.target.value;
            setConfig((prev) => ({
              ...prev,
              model: nextModel,
              ...(nextModel === 'vit_b_16' ? { image_size: 224 } : {}),
            }));
          }}
        >
          {modelChoices.map((m) => (
            <option key={m} value={m}>
              {t(MODEL_NAMES[m] || m)}
            </option>
          ))}
        </select>
      </label>

      <TaskDatasetImport
        api={api}
        account={account}
        busy={busy}
        catalog={catalog}
        config={config}
        datasets={datasets}
        dataset={dataset}
        jobs={jobs}
        textColumn={textColumn}
        setTextColumn={setTextColumn}
        targetColumn={targetColumn}
        setTargetColumn={setTargetColumn}
        seriesValue={seriesValue}
        setSeriesValue={setSeriesValue}
        seriesTime={seriesTime}
        setSeriesTime={setSeriesTime}
        seriesWindow={seriesWindow}
        setSeriesWindow={setSeriesWindow}
        seriesHorizon={seriesHorizon}
        setSeriesHorizon={setSeriesHorizon}
        onSelectDataset={(datasetId) => updateField('dataset_id', datasetId)}
        onMessage={onMessage}
        onError={onError}
        act={act}
      />

      <div className="two-fields">
        {renderNumberField('epochs', 'Epochs', 1, 1000)}
        {renderNumberField('batch_size', 'Batch size', 1, config.task === 'detection' ? 4 : 128)}
        {renderNumberField('learning_rate', 'Learning rate', 0.00000001, 1, 'any')}
        {renderNumberField('weight_decay', 'Weight decay', 0, 1, 'any')}
      </div>
      <label>
        Optimizer
        <select
          aria-label="Optimizer"
          value={config.optimizer}
          onChange={(e) => updateField('optimizer', e.target.value as TaskOptimizer)}
        >
          {OPTIMIZERS.map((o) => (
            <option key={o} value={o}>
              {o}
            </option>
          ))}
        </select>
      </label>
      {config.optimizer === 'SGD' && renderNumberField('momentum', 'Momentum', 0, 0.999, 'any')}

      <label>
        {t('Thiết bị')}
        <input
          aria-label={t('Thiết bị huấn luyện')}
          list="task-devices"
          value={config.device}
          required
          pattern="auto|cpu|mps|(cuda|rocm|xpu):[0-9]+"
          onChange={(e) => updateField('device', e.target.value)}
        />
        <datalist id="task-devices">
          <option value="auto" />
          <option value="cpu" />
          <option value="cuda:0" />
          <option value="cuda:1" />
          <option value="rocm:0" />
          <option value="xpu:0" />
          <option value="mps" />
        </datalist>
      </label>
      {renderNumberField('memory_fraction', t('Giới hạn VRAM · tỷ lệ tổng bộ nhớ GPU'), 0.05, 0.9, 0.05)}
      <p className="fine">
        {t(
          'Auto chọn GPU còn nhiều VRAM nhất; chuyển CPU nếu kiểm tra GPU thất bại. Giới hạn mặc định 20% giúp giảm nguy cơ OOM khi dùng chung máy. Có thể tăng sau khi kiểm tra VRAM trống.',
        )}
      </p>

      {isVisionTask ? renderNumberField('image_size', t('Kích thước ảnh'), 32, 512) : null}

      {config.task === 'segmentation' && (
        <>
          <label>
            {t('Kiểu mask')}
            <select
              aria-label={t('Kiểu mask')}
              value={config.segmentation_mode}
              onChange={(e) =>
                setConfig((prev) => ({
                  ...prev,
                  segmentation_mode: e.target.value as SegmentationMode,
                  loss: 'auto',
                }))
              }
            >
              <option value="binary">Binary foreground</option>
              <option value="multiclass">Multi-class · Indexed mask · Cross entropy</option>
            </select>
          </label>
          {config.segmentation_mode === 'multiclass' && (
            <p>
              {t(
                'Mask grayscale dùng chỉ số lớp 0..N-1. Giá trị 255 không tự đổi thành foreground trong chế độ này.',
              )}
            </p>
          )}
          {config.segmentation_mode === 'binary' && (
            <>
              <label>
                {t('Loss cho segmentation')}
                <select
                  aria-label={t('Loss cho segmentation')}
                  value={config.segmentation_loss}
                  onChange={(e) =>
                    updateField('segmentation_loss', e.target.value as SegmentationLoss)
                  }
                >
                  <option value="bce_dice">{t('BCE + Dice · phù hợp foreground ít')}</option>
                  <option value="bce">Binary cross entropy</option>
                </select>
              </label>
              {config.segmentation_loss === 'bce_dice' &&
                renderNumberField('dice_weight', t('Trọng số Dice loss'), 0, 1, 0.1)}
            </>
          )}
        </>
      )}

      {config.task.startsWith('text_') && (
        <>
          <div className="two-fields">
            {renderNumberField('max_length', t('Số token tối đa'), 8, 256)}
            {renderNumberField('hidden_size', 'Hidden size · GRU / Transformer', 16, 256, 8)}
          </div>
          {needsNlp ? (
            <p className="fine">
              {t(
                'Pretrained weights và tokenizer được tải từ Hugging Face lần đầu (~17–500 MB), lưu cùng model để inference offline.',
              )}
            </p>
          ) : (
            renderNumberField('max_vocab', t('Vocabulary tối đa'), 100, 100000)
          )}
          {config.model === 'bert_tiny_lora' && renderNumberField('lora_rank', 'LoRA rank', 1, 64)}
        </>
      )}

      {needsNlp && (
        <label className="check">
          <input
            type="checkbox"
            checked={config.freeze_backbone}
            onChange={(e) => updateField('freeze_backbone', e.target.checked)}
          />
          {txt('Đóng băng backbone / encoder pretrained', 'Freeze pretrained encoder / backbone')}
        </label>
      )}

      {!account && (
        <details className="spaced">
          <summary>{txt('Trọng số pretrained tùy chọn', 'Custom pretrained weights')}</summary>
          {config.task === 'image_classification' ? (
            <label>
              {txt('Đường dẫn state_dict / safetensors cục bộ', 'Local pretrained state_dict / safetensors path')}
              <input
                aria-label="Pretrained weights path"
                value={config.pretrained_path || ''}
                onChange={(e) => updateField('pretrained_path', e.target.value)}
              />
              <small>
                {txt(
                  'Kiến trúc phải khớp backbone torchvision đã chọn; head phân loại gốc sẽ được thay thế.',
                  'Architecture must match the selected torchvision backbone. Original classification head is replaced.',
                )}
              </small>
            </label>
          ) : config.model === 'hf_classifier' || config.model === 'hf_causal' ? (
            <>
              <label>
                {txt('Hugging Face model ID / thư mục cục bộ', 'Hugging Face model ID / local folder')}
                <input
                  aria-label="Hugging Face model"
                  value={config.hf_model || ''}
                  onChange={(e) => updateField('hf_model', e.target.value)}
                />
              </label>
              <label>
                Revision
                <input
                  value={config.hf_revision || 'main'}
                  onChange={(e) => updateField('hf_revision', e.target.value)}
                />
              </label>
            </>
          ) : (
            <p className="fine">
              {txt(
                'Chọn hf_classifier hoặc hf_causal để dùng mô hình Hugging Face tùy chọn. Không bật remote Python code.',
                'Select hf_classifier or hf_causal to use a custom Hugging Face model. Remote Python code is disabled.',
              )}
            </p>
          )}
        </details>
      )}

      {config.task === 'image_reconstruction' && (
        <>
          {renderNumberField('latent_size', 'Latent size', 4, 256)}
          {config.model === 'vae' && renderNumberField('kl_weight', 'KL weight', 0, 1, 'any')}
        </>
      )}

      {config.task === 'image_classification' && (
        <>
          <label className="check">
            <input
              type="checkbox"
              checked={config.pretrained}
              onChange={(e) => {
                const checked = e.target.checked;
                setConfig((prev) => ({
                  ...prev,
                  pretrained: checked,
                  freeze_backbone: checked ? prev.freeze_backbone : false,
                }));
              }}
            />
            {txt(
              'Dùng ImageNet pretrained weights · cần mạng lần đầu (~10–530 MB tùy backbone)',
              'Use ImageNet pretrained weights · Internet needed on first use (~10–530 MB by backbone)',
            )}
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={config.freeze_backbone}
              disabled={!config.pretrained && !config.pretrained_path}
              onChange={(e) => updateField('freeze_backbone', e.target.checked)}
            />
            {t('Đóng băng backbone, chỉ train đầu phân loại')}
          </label>
        </>
      )}

      <details className="spaced">
        <summary>{t('Reproducibility & giới hạn chạy')}</summary>
        <div className="two-fields">
          {renderNumberField('seed', 'Random seed', 0, 2147483647)}
          {renderNumberField('patience', 'Early stopping patience', 1, 100)}
          {renderNumberField('grad_clip', 'Gradient clip', 0.00001, 100, 'any')}
          {renderNumberField('timeout_seconds', t('Thời gian tối đa · giây'), 10, 86400)}
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={config.train_limit !== null}
            onChange={(e) => {
              const enabled = e.target.checked;
              setConfig((prev) => ({
                ...prev,
                train_limit: enabled ? 64 : null,
                validation_limit: enabled ? 32 : null,
              }));
            }}
          />
          {t('Chạy thử trên một phần dữ liệu')}
        </label>
        {config.train_limit !== null && (
          <div className="two-fields">
            {renderNumberField('train_limit', t('Số mẫu train tối đa'), 4, 1000000)}
            {renderNumberField('validation_limit', t('Số mẫu validation tối đa'), 2, 100000)}
          </div>
        )}
      </details>

      <details className="spaced">
        <summary>{t('Tìm learning rate phù hợp')}</summary>
        <p>
          {t(
            'Thử 2-8 cấu hình trên train và validation. Test được giữ riêng. Các cấu hình dùng số epoch và giới hạn mẫu ở trên.',
          )}
        </p>
        <label>
          {t('Learning rates · cách nhau bằng dấu phẩy')}
          <input
            aria-label={t('Learning rates · cách nhau bằng dấu phẩy')}
            value={rates}
            onChange={(e) => setRates(e.target.value)}
          />
        </label>
        <button
          type="button"
          className="secondary"
          disabled={
            busy ||
            !dataset ||
            active ||
            missingEngine ||
            (!!study && !terminal.includes(study.state))
          }
          onClick={() =>
            void act(async () => {
              const check = validateStudyLearningRates(rates);
              if (!check.ok) {
                throw new Error(formatValidationMessage(check, en));
              }
              const job = await api<TaskStudyRunDetail>('/tasks/study', {
                candidates: check.value.map((learning_rate) => ({ ...config, learning_rate })),
              });
              if (currentStudy()) selectStudy(job.id, job);
            }, currentStudy)
          }
        >
          {t('So sánh cấu hình')}
        </button>
        {study && <p role="status">{t(statusNames[study.state] || study.state)}</p>}
        {study?.error && <p role="alert">{study.error}</p>}
        {study?.state === 'COMPLETED' && study.result && (
          <>
            <p>
              {t('Cấu hình được chọn trên validation')}: {study.result.best_config.learning_rate}
            </p>
            <button
              type="button"
              className="secondary"
              onClick={() => {
                const best: TaskTrainingConfig = study.result!.best_config;
                setConfig({ ...config, ...best });
              }}
            >
              {t('Áp dụng cấu hình tốt nhất')}
            </button>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Learning rate</th>
                    <th>Validation</th>
                  </tr>
                </thead>
                <tbody>
                  {study.result.trials.map((trial) => (
                    <tr key={trial.trial}>
                      <td>{trial.config.learning_rate}</td>
                      <td>
                        {trial.objective}: {trial.score.toFixed(4)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </details>

      <TrainingObjectives config={config} task={config.task} update={updateObjectiveField} />
      <button
        className="primary spaced"
        type="submit"
        disabled={busy || !dataset || active || missingEngine}
      >
        <Play size={16} />
        {t('Bắt đầu huấn luyện')}
      </button>
    </form>
  );
}
