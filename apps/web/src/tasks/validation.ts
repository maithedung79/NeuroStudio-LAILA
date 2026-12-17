/** Pure constants, capability guards, and client-side input validators for Task Studio (8 tasks). */
import type { AdvancedTaskId, TaskCapabilities, TaskTrainingDraft } from '../types/tasks.js';

export const TASK_NAMES: Record<AdvancedTaskId, string> = {
  time_series: 'Dự báo chuỗi thời gian',
  image_classification: 'Phân loại ảnh · Transfer learning',
  segmentation: 'Phân vùng ảnh',
  detection: 'Phát hiện đối tượng',
  text_classification: 'Phân loại văn bản',
  image_reconstruction: 'Tái tạo ảnh · Autoencoder / VAE',
  text_generation: 'Sinh văn bản · Causal LM / Seq2seq',
  audio_classification: 'Phân loại âm thanh',
};

export const MODEL_NAMES: Record<string, string> = {
  conv_autoencoder: 'Convolutional autoencoder',
  vae: 'Variational autoencoder',
  causal_gru: 'Causal GRU language model',
  seq2seq_gru: 'GRU encoder-decoder',
  resnet18: 'ResNet-18',
  resnet34: 'ResNet-34',
  resnet50: 'ResNet-50',
  resnet101: 'ResNet-101',
  efficientnet_b0: 'EfficientNet B0',
  efficientnet_b1: 'EfficientNet B1',
  efficientnet_v2_s: 'EfficientNet V2 S',
  mobilenet_v2: 'MobileNet V2',
  mobilenet_v3_small: 'MobileNet V3 Small',
  mobilenet_v3_large: 'MobileNet V3 Large',
  densenet121: 'DenseNet-121',
  vgg16: 'VGG-16',
  convnext_tiny: 'ConvNeXt Tiny',
  vit_b_16: 'Vision Transformer B/16',
  swin_t: 'Swin Transformer Tiny',
  bert_base: 'BERT Base',
  distilbert: 'DistilBERT',
  deberta: 'DeBERTa',
  gpt2: 'GPT-2',
  distilgpt2: 'DistilGPT-2',
  hf_classifier: 'Custom Hugging Face classifier',
  hf_causal: 'Custom Hugging Face causal LM',
  gru_forecaster: 'GRU forecaster',
  linear_forecaster: 'Linear forecaster',
  unet: 'U-Net · segmentation',
  fasterrcnn_mobilenet: 'Faster R-CNN · MobileNetV3',
  bigru: 'Embedding + BiGRU',
  transformer: 'Transformer Encoder',
  bert_tiny: 'BERT Tiny · fine-tune toàn bộ',
  bert_tiny_lora: 'BERT Tiny · LoRA',
  spectrogram_cnn: 'Spectrogram CNN',
};

export const NLP_MODELS: ReadonlySet<string> = new Set([
  'bert_tiny',
  'bert_tiny_lora',
  'bert_base',
  'distilbert',
  'deberta',
  'hf_classifier',
  'gpt2',
  'distilgpt2',
  'hf_causal',
]);

export const PEFT_MODELS: ReadonlySet<string> = new Set(['bert_tiny_lora']);

export const IMAGE_EXTENSIONS: readonly string[] = ['.png', '.jpg', '.jpeg', '.bmp', '.webp'];
export const AUDIO_EXTENSIONS: readonly string[] = ['.wav'];

export const DEMO_SUPPORTED_TASKS: ReadonlySet<AdvancedTaskId> = new Set([
  'image_classification',
  'image_reconstruction',
  'text_classification',
  'text_generation',
]);

export const INITIAL_TASK_CONFIG: TaskTrainingDraft = {
  name: 'Thử nghiệm mới',
  task: 'segmentation',
  model: 'unet',
  dataset_id: '',
  epochs: 3,
  batch_size: 4,
  learning_rate: 0.001,
  weight_decay: 0.0001,
  optimizer: 'AdamW',
  momentum: 0.9,
  device: 'auto',
  memory_fraction: 0.2,
  image_size: 128,
  max_length: 64,
  max_vocab: 10000,
  hidden_size: 64,
  latent_size: 32,
  kl_weight: 0.001,
  lora_rank: 8,
  segmentation_mode: 'binary',
  segmentation_loss: 'bce_dice',
  dice_weight: 0.5,
  freeze_backbone: false,
  pretrained: false,
  pretrained_path: '',
  hf_model: '',
  hf_revision: 'main',
  seed: 42,
  patience: 5,
  grad_clip: 1,
  timeout_seconds: 3600,
  train_limit: null,
  validation_limit: null,
  loss: 'auto',
  loss_code: '',
  metrics: [],
  primary_metric: null,
  primary_mode: 'auto',
  metric_formulas: {},
  metric_code: '',
};

export interface ModelAvailability {
  available: boolean;
  needsNlp: boolean;
  needsPeft: boolean;
  missingTorch: boolean;
  missingNlp: boolean;
  missingPeft: boolean;
  reasonCode: 'OK' | 'PYTORCH_REQUIRED' | 'NLP_REQUIRED' | 'PEFT_REQUIRED';
}

export type ValidationResult<T = undefined> =
  | { ok: true; value: T }
  | { ok: false; code: string; messageVi: string; messageEn: string };

export function isAdvancedTaskId(value: string): value is AdvancedTaskId {
  return value in TASK_NAMES;
}

export function getFileExtension(filename: string): string {
  const trimmed = filename.trim();
  const base = trimmed.split(/[\\/]/).pop() || '';
  const dot = base.lastIndexOf('.');
  if (dot <= 0) return '';
  return base.slice(dot).toLowerCase();
}

export function checkModelAvailability(
  model: string,
  capabilities?: TaskCapabilities | null,
): ModelAvailability {
  const needsNlp = NLP_MODELS.has(model);
  const needsPeft = PEFT_MODELS.has(model);
  const missingTorch = !capabilities?.engine_torch;
  const missingNlp = needsNlp && !capabilities?.engine_nlp;
  const missingPeft = needsPeft && !capabilities?.engine_peft;
  const reasonCode = missingTorch
    ? 'PYTORCH_REQUIRED'
    : missingNlp
      ? 'NLP_REQUIRED'
      : missingPeft
        ? 'PEFT_REQUIRED'
        : 'OK';
  return {
    available: !missingTorch && !missingNlp && !missingPeft,
    needsNlp,
    needsPeft,
    missingTorch,
    missingNlp,
    missingPeft,
    reasonCode,
  };
}

export function validateSeriesWindowJson(
  raw: string,
  expectedWindow: number,
): ValidationResult<number[]> {
  if (!Number.isInteger(expectedWindow) || expectedWindow < 2 || expectedWindow > 256) {
    return {
      ok: false,
      code: 'SERIES_WINDOW_INVALID',
      messageVi: 'Độ dài cửa sổ mô hình phải là số nguyên từ 2 đến 256.',
      messageEn: 'Model input window must be an integer between 2 and 256.',
    };
  }
  const trimmed = raw.trim();
  if (!trimmed || trimmed.length > 100000) {
    return {
      ok: false,
      code: 'SERIES_INPUT',
      messageVi: `Cần mảng JSON gồm đúng ${expectedWindow} giá trị số (ví dụ: [1.0, 2.0, ...]).`,
      messageEn: `Enter a JSON array of exactly ${expectedWindow} numeric values.`,
    };
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    return {
      ok: false,
      code: 'SERIES_INPUT',
      messageVi: `Cần mảng JSON hợp lệ gồm đúng ${expectedWindow} giá trị số (ví dụ: [1.0, 2.0, ...]).`,
      messageEn: `Enter a valid JSON array of ${expectedWindow} numbers (e.g., [1.0, 2.0, ...]).`,
    };
  }
  if (!Array.isArray(parsed)) {
    return {
      ok: false,
      code: 'SERIES_INPUT',
      messageVi: `Cần mảng JSON gồm đúng ${expectedWindow} số hữu hạn.`,
      messageEn: `Expected a JSON array of ${expectedWindow} finite numbers.`,
    };
  }
  if (parsed.length !== expectedWindow) {
    return {
      ok: false,
      code: 'SERIES_INPUT',
      messageVi: `Mô hình cần đúng ${expectedWindow} điểm đầu vào (đã nhận ${parsed.length} điểm).`,
      messageEn: `Model requires exactly ${expectedWindow} input points (received ${parsed.length}).`,
    };
  }
  for (const item of parsed) {
    if (typeof item !== 'number' || !Number.isFinite(item)) {
      return {
        ok: false,
        code: 'SERIES_INPUT',
        messageVi: `Cả ${expectedWindow} phần tử phải là số hữu hạn.`,
        messageEn: `All ${expectedWindow} items must be finite numbers.`,
      };
    }
  }
  return { ok: true, value: parsed as number[] };
}

export function validateSeriesImport(
  filename: string,
  valueColumn: string,
  window: number,
  horizon: number,
): ValidationResult<undefined> {
  if (getFileExtension(filename) !== '.csv') {
    return {
      ok: false,
      code: 'SERIES_IMPORT',
      messageVi: 'Chuỗi thời gian yêu cầu tệp .csv.',
      messageEn: 'Time-series import requires a .csv file.',
    };
  }
  if (!valueColumn.trim() || valueColumn.trim().length > 500) {
    return {
      ok: false,
      code: 'CSV_COLUMNS',
      messageVi: 'Tên cột giá trị không được để trống và tối đa 500 ký tự.',
      messageEn: 'Value column name must be non-empty and at most 500 characters.',
    };
  }
  if (!Number.isInteger(window) || window < 2 || window > 256) {
    return {
      ok: false,
      code: 'SERIES_IMPORT',
      messageVi: 'Độ dài cửa sổ (window) phải là số nguyên trong khoảng 2–256.',
      messageEn: 'Input window must be an integer between 2 and 256.',
    };
  }
  if (!Number.isInteger(horizon) || horizon < 1 || horizon > 256) {
    return {
      ok: false,
      code: 'SERIES_IMPORT',
      messageVi: 'Bước dự báo (horizon) phải là số nguyên trong khoảng 1–256.',
      messageEn: 'Forecast horizon must be an integer between 1 and 256.',
    };
  }
  return { ok: true, value: undefined };
}

export function validateDatasetUpload(
  task: AdvancedTaskId,
  filename: string,
  textColumn = 'text',
  targetColumn = 'label',
): ValidationResult<undefined> {
  if (task === 'time_series') {
    return {
      ok: false,
      code: 'SERIES_IMPORT',
      messageVi: 'Dùng mục Nhập CSV chuỗi thời gian cho bài toán time_series.',
      messageEn: 'Use the chronological CSV importer for time_series.',
    };
  }
  const ext = getFileExtension(filename);
  const allowed = task === 'text_classification' ? ['.zip', '.csv'] : ['.zip'];
  if (!allowed.includes(ext)) {
    return {
      ok: false,
      code: 'DATASET_FILE',
      messageVi:
        task === 'text_classification'
          ? 'Chọn tệp .zip chứa manifest.json hoặc tệp .csv văn bản.'
          : 'Chọn tệp .zip chứa manifest.json ở thư mục gốc.',
      messageEn:
        task === 'text_classification'
          ? 'Choose a .zip bundle with manifest.json or a text .csv file.'
          : 'Choose a .zip bundle containing manifest.json at the root.',
    };
  }
  if (
    task === 'text_classification' &&
    ext === '.csv' &&
    (!textColumn.trim() ||
      !targetColumn.trim() ||
      Math.max(textColumn.trim().length, targetColumn.trim().length) > 500)
  ) {
    return {
      ok: false,
      code: 'CSV_COLUMNS',
      messageVi: 'Tên cột văn bản và cột nhãn không được để trống (tối đa 500 ký tự).',
      messageEn: 'Text column and label column names are required (max 500 chars).',
    };
  }
  return { ok: true, value: undefined };
}

export function validatePredictFile(
  task: AdvancedTaskId,
  filename: string,
): ValidationResult<undefined> {
  if (task === 'time_series') {
    return {
      ok: false,
      code: 'SERIES_INPUT',
      messageVi: 'Nhập mảng JSON vào ô dự báo thay vì tải tệp.',
      messageEn: 'Enter a JSON numeric array instead of uploading a file.',
    };
  }
  if (task === 'text_classification' || task === 'text_generation') {
    return {
      ok: false,
      code: 'PREDICT_TEXT',
      messageVi: 'Dùng ô văn bản để dự đoán cho mô hình văn bản.',
      messageEn: 'Use the text input box to run text predictions.',
    };
  }
  const ext = getFileExtension(filename);
  if (task === 'audio_classification') {
    if (!AUDIO_EXTENSIONS.includes(ext)) {
      return {
        ok: false,
        code: 'PREDICT_FILE',
        messageVi: 'Bài toán âm thanh chỉ nhận tệp WAV (.wav).',
        messageEn: 'Audio classification requires a .wav file.',
      };
    }
    return { ok: true, value: undefined };
  }
  if (!IMAGE_EXTENSIONS.includes(ext)) {
    return {
      ok: false,
      code: 'PREDICT_FILE',
      messageVi: 'Cần tệp ảnh định dạng PNG, JPG, JPEG, BMP hoặc WEBP.',
      messageEn: 'Supported image formats: PNG, JPG, JPEG, BMP, or WEBP.',
    };
  }
  return { ok: true, value: undefined };
}

export function validatePredictTextInput(
  task: AdvancedTaskId,
  raw: string,
  expectedWindow?: number,
): ValidationResult<string> {
  if (task === 'time_series') {
    if (expectedWindow !== undefined) {
      const check = validateSeriesWindowJson(raw, expectedWindow);
      if (!check.ok) return check;
      return { ok: true, value: raw.trim() };
    }
    const trimmed = raw.trim();
    if (!trimmed || trimmed.length > 100000) {
      return {
        ok: false,
        code: 'SERIES_INPUT',
        messageVi: 'Nhập mảng JSON gồm các giá trị số hợp lệ.',
        messageEn: 'Enter a valid JSON array of numeric values.',
      };
    }
    return { ok: true, value: trimmed };
  }
  if (task !== 'text_classification' && task !== 'text_generation') {
    return {
      ok: false,
      code: 'PREDICT_FILE',
      messageVi: 'Bài toán này yêu cầu chọn tệp đầu vào thay vì văn bản.',
      messageEn: 'This task requires a file upload rather than text input.',
    };
  }
  const trimmed = raw.trim();
  if (!trimmed || raw.length > 100000) {
    return {
      ok: false,
      code: 'PREDICT_TEXT',
      messageVi: 'Cần văn bản không rỗng và không vượt quá 100.000 ký tự.',
      messageEn: 'Provide non-empty text up to 100,000 characters.',
    };
  }
  return { ok: true, value: raw };
}

export function validateStudyLearningRates(raw: string): ValidationResult<number[]> {
  const parts = raw
    .split(',')
    .map((v) => v.trim())
    .filter((v) => v.length > 0);
  const values = parts.map((v) => Number(v));
  if (
    values.length < 2 ||
    values.length > 8 ||
    values.some((v) => !Number.isFinite(v) || v <= 0 || v > 1)
  ) {
    return {
      ok: false,
      code: 'STUDY_LR_INVALID',
      messageVi: 'Nhập 2-8 learning rate trong khoảng (0, 1].',
      messageEn: 'Enter 2-8 learning rates in the range (0, 1].',
    };
  }
  return { ok: true, value: values };
}

export function formatValidationMessage(
  result: { messageVi: string; messageEn: string },
  en: boolean,
): string {
  return en ? result.messageEn : result.messageVi;
}
