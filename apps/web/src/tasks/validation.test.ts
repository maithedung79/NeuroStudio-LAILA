import {
  checkModelAvailability,
  getFileExtension,
  isAdvancedTaskId,
  validateDatasetUpload,
  validatePredictFile,
  validatePredictTextInput,
  validateSeriesImport,
  validateSeriesWindowJson,
  validateStudyLearningRates,
} from './validation.js';

const loadTest: string = 'node:test';
const loadAssert: string = 'node:assert/strict';
const { test } = await import(loadTest);
const { default: assert } = await import(loadAssert);

test('checkModelAvailability enforces PyTorch, NLP, and PEFT requirements accurately', () => {
  // Missing PyTorch blocks every model.
  const noTorch = checkModelAvailability('unet', {
    engine_torch: false,
    engine_nlp: false,
    engine_peft: false,
  });
  assert.equal(noTorch.available, false);
  assert.equal(noTorch.missingTorch, true);
  assert.equal(noTorch.reasonCode, 'PYTORCH_REQUIRED');

  // Undefined capabilities also block with PYTORCH_REQUIRED.
  assert.equal(checkModelAvailability('resnet18', undefined).reasonCode, 'PYTORCH_REQUIRED');

  // PyTorch CPU alone unlocks offline models (vision, audio, series, GRU/Transformer text).
  const torchOnly = { engine_torch: true, engine_nlp: false, engine_peft: false };
  for (const model of [
    'unet',
    'resnet18',
    'fasterrcnn_mobilenet',
    'conv_autoencoder',
    'vae',
    'bigru',
    'transformer',
    'causal_gru',
    'seq2seq_gru',
    'spectrogram_cnn',
    'linear_forecaster',
    'gru_forecaster',
  ]) {
    const status = checkModelAvailability(model, torchOnly);
    assert.equal(status.available, true, `Expected ${model} to be available on PyTorch CPU`);
    assert.equal(status.reasonCode, 'OK');
  }

  // NLP models require engine_nlp when PyTorch is present.
  for (const model of ['bert_tiny', 'bert_base', 'distilbert', 'gpt2', 'hf_classifier', 'hf_causal']) {
    const status = checkModelAvailability(model, torchOnly);
    assert.equal(status.available, false);
    assert.equal(status.missingNlp, true);
    assert.equal(status.reasonCode, 'NLP_REQUIRED');
  }

  // LoRA requires both engine_nlp and engine_peft.
  const torchAndNlp = { engine_torch: true, engine_nlp: true, engine_peft: false };
  assert.equal(checkModelAvailability('bert_tiny', torchAndNlp).available, true);
  const loraNoPeft = checkModelAvailability('bert_tiny_lora', torchAndNlp);
  assert.equal(loraNoPeft.available, false);
  assert.equal(loraNoPeft.missingPeft, true);
  assert.equal(loraNoPeft.reasonCode, 'PEFT_REQUIRED');

  const allReady = { engine_torch: true, engine_nlp: true, engine_peft: true };
  assert.equal(checkModelAvailability('bert_tiny_lora', allReady).available, true);
});

test('validateSeriesWindowJson validates JSON array shape, length, and finite numbers', () => {
  const ok = validateSeriesWindowJson('[1, 2.5, -3.25, 0]', 4);
  assert.equal(ok.ok, true);
  if (ok.ok) assert.deepEqual(ok.value, [1, 2.5, -3.25, 0]);

  for (const bad of ['', '   ', 'not json', '{}', '42', '[]', '[1, 2]', '[1, 2, 3, 4, 5]', '[1, 2, "3", 4]', '[1, true, 3, 4]', '[1, null, 3, 4]']) {
    const res = validateSeriesWindowJson(bad, 4);
    assert.equal(res.ok, false, `Expected failure for input: ${bad}`);
    if (!res.ok) assert.equal(res.code, 'SERIES_INPUT');
  }

  const badWindow = validateSeriesWindowJson('[1, 2]', 1);
  assert.equal(badWindow.ok, false);
  if (!badWindow.ok) assert.equal(badWindow.code, 'SERIES_WINDOW_INVALID');
});

test('validateSeriesImport enforces CSV file, value column, and window/horizon bounds', () => {
  assert.equal(validateSeriesImport('sales.csv', 'value', 16, 1).ok, true);
  assert.equal(validateSeriesImport('C:\\data\\SALES.CSV', 'close', 2, 256).ok, true);

  const nonCsv = validateSeriesImport('sales.json', 'value', 16, 1);
  assert.equal(nonCsv.ok, false);
  if (!nonCsv.ok) assert.equal(nonCsv.code, 'SERIES_IMPORT');

  const blankCol = validateSeriesImport('sales.csv', '   ', 16, 1);
  assert.equal(blankCol.ok, false);
  if (!blankCol.ok) assert.equal(blankCol.code, 'CSV_COLUMNS');

  assert.equal(validateSeriesImport('sales.csv', 'value', 1, 1).ok, false);
  assert.equal(validateSeriesImport('sales.csv', 'value', 257, 1).ok, false);
  assert.equal(validateSeriesImport('sales.csv', 'value', 16, 0).ok, false);
  assert.equal(validateSeriesImport('sales.csv', 'value', 16, 257).ok, false);
  assert.equal(validateSeriesImport('sales.csv', 'value', 4.5, 1).ok, false);
});

test('validateDatasetUpload checks ZIP/CSV extensions per task and text CSV column names', () => {
  assert.equal(validateDatasetUpload('text_classification', 'reviews.csv', 'text', 'label').ok, true);
  assert.equal(validateDatasetUpload('text_classification', 'bundle.zip').ok, true);
  assert.equal(validateDatasetUpload('text_classification', 'reviews.csv', '', 'label').ok, false);
  assert.equal(validateDatasetUpload('text_classification', 'reviews.txt').ok, false);

  for (const zipOnlyTask of [
    'image_classification',
    'segmentation',
    'detection',
    'image_reconstruction',
    'text_generation',
    'audio_classification',
  ] as const) {
    assert.equal(validateDatasetUpload(zipOnlyTask, 'dataset.zip').ok, true);
    const bad = validateDatasetUpload(zipOnlyTask, 'dataset.csv');
    assert.equal(bad.ok, false);
    if (!bad.ok) assert.equal(bad.code, 'DATASET_FILE');
  }

  const ts = validateDatasetUpload('time_series', 'series.csv');
  assert.equal(ts.ok, false);
  if (!ts.ok) assert.equal(ts.code, 'SERIES_IMPORT');
});

test('validatePredictFile validates WAV for audio and image extensions for vision tasks', () => {
  assert.equal(validatePredictFile('audio_classification', 'clip.wav').ok, true);
  assert.equal(validatePredictFile('audio_classification', 'CLIP.WAV').ok, true);
  const badAudio = validatePredictFile('audio_classification', 'clip.mp3');
  assert.equal(badAudio.ok, false);
  if (!badAudio.ok) assert.equal(badAudio.code, 'PREDICT_FILE');

  for (const visionTask of [
    'image_classification',
    'segmentation',
    'detection',
    'image_reconstruction',
  ] as const) {
    for (const ext of ['.png', '.jpg', '.jpeg', '.bmp', '.webp', '.PNG']) {
      assert.equal(validatePredictFile(visionTask, 'sample' + ext).ok, true);
    }
    const badImg = validatePredictFile(visionTask, 'sample.gif');
    assert.equal(badImg.ok, false);
    if (!badImg.ok) assert.equal(badImg.code, 'PREDICT_FILE');
  }

  const textFile = validatePredictFile('text_classification', 'doc.txt');
  assert.equal(textFile.ok, false);
  if (!textFile.ok) assert.equal(textFile.code, 'PREDICT_TEXT');

  const seriesFile = validatePredictFile('time_series', 'series.csv');
  assert.equal(seriesFile.ok, false);
  if (!seriesFile.ok) assert.equal(seriesFile.code, 'SERIES_INPUT');
});

test('validatePredictTextInput rejects empty/oversized text and checks time-series window', () => {
  assert.equal(validatePredictTextInput('text_classification', 'Xin chào LAILA').ok, true);
  assert.equal(validatePredictTextInput('text_generation', 'Once upon a time').ok, true);

  for (const task of ['text_classification', 'text_generation'] as const) {
    const empty = validatePredictTextInput(task, '   \n\t ');
    assert.equal(empty.ok, false);
    if (!empty.ok) assert.equal(empty.code, 'PREDICT_TEXT');

    const tooLong = validatePredictTextInput(task, 'a'.repeat(100001));
    assert.equal(tooLong.ok, false);
    if (!tooLong.ok) assert.equal(tooLong.code, 'PREDICT_TEXT');
  }

  assert.equal(validatePredictTextInput('time_series', '[1, 2, 3]', 3).ok, true);
  assert.equal(validatePredictTextInput('time_series', '[]', 3).ok, false);
  assert.equal(validatePredictTextInput('segmentation', 'not a file').ok, false);
});

test('validateStudyLearningRates requires 2 to 8 finite rates in (0, 1]', () => {
  const valid = validateStudyLearningRates('0.001, 0.0003, 0.01');
  assert.equal(valid.ok, true);
  if (valid.ok) assert.deepEqual(valid.value, [0.001, 0.0003, 0.01]);

  for (const invalid of [
    '',
    '0.001',
    '0.001, 0',
    '0.001, -0.01',
    '0.001, 1.5',
    '0.001, abc',
    '0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9',
  ]) {
    const res = validateStudyLearningRates(invalid);
    assert.equal(res.ok, false, `Expected failure for rates: ${invalid}`);
    if (!res.ok) assert.equal(res.code, 'STUDY_LR_INVALID');
  }
});

test('helper utilities identify extensions and advanced task ids cleanly', () => {
  assert.equal(getFileExtension('folder/sub\\Image.JPEG'), '.jpeg');
  assert.equal(getFileExtension('.hidden'), '');
  assert.equal(getFileExtension('noext'), '');
  assert.equal(isAdvancedTaskId('time_series'), true);
  assert.equal(isAdvancedTaskId('audio_classification'), true);
  assert.equal(isAdvancedTaskId('tabular_regression'), false);
});
