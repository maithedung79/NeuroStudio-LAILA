import {
  buildFormSamplePayload,
  buildInitialSampleValues,
  readErrorMessage,
  readErrorStatus,
  validateJsonSampleInput,
} from './tabularPredictHelpers.js';

const loadTest: string = 'node:test';
const loadAssert: string = 'node:assert/strict';
const { test } = await import(loadTest);
const { default: assert } = await import(loadAssert);

const features = ['sepal_length', 'species_hint', 'is_rare'];
const dtypes = {
  sepal_length: 'numeric',
  species_hint: 'categorical',
  is_rare: 'boolean',
};

test('buildInitialSampleValues populates default form values and sample JSON', () => {
  const initial = buildInitialSampleValues(features, dtypes);
  assert.deepEqual(initial.values, {
    sepal_length: '0',
    species_hint: '',
    is_rare: 'false',
  });
  const parsed = JSON.parse(initial.rawJson);
  assert.deepEqual(parsed, [{ sepal_length: 0, species_hint: '', is_rare: false }]);
});

test('validateJsonSampleInput accepts single object and array records while coercing booleans', () => {
  const single = validateJsonSampleInput(
    JSON.stringify({ sepal_length: 5.1, species_hint: 'setosa', is_rare: 'true' }),
    features,
    dtypes,
    true,
  );
  assert.equal(single.ok, true);
  if (single.ok) {
    assert.deepEqual(single.payload, [{ sepal_length: 5.1, species_hint: 'setosa', is_rare: true }]);
  }

  const batch = validateJsonSampleInput(
    JSON.stringify([
      { sepal_length: 5.1, species_hint: 'a', is_rare: false },
      { sepal_length: 6.2, species_hint: 'b', is_rare: 1 },
    ]),
    features,
    dtypes,
    true,
  );
  assert.equal(batch.ok, true);
  if (batch.ok) {
    assert.equal(batch.payload.length, 2);
    assert.equal(batch.payload[1].is_rare, true);
  }
});

test('validateJsonSampleInput rejects invalid JSON, missing fields, and non-numeric numbers', () => {
  const badSyntax = validateJsonSampleInput('{broken', features, dtypes, true);
  assert.equal(badSyntax.ok, false);

  const emptyList = validateJsonSampleInput('[]', features, dtypes, true);
  assert.equal(emptyList.ok, false);

  const missingField = validateJsonSampleInput(
    JSON.stringify({ sepal_length: 1.0, species_hint: 'x' }),
    features,
    dtypes,
    true,
  );
  assert.equal(missingField.ok, false);
  if (!missingField.ok) assert.match(missingField.error, /is_rare/);

  const badNumeric = validateJsonSampleInput(
    JSON.stringify({ sepal_length: 'abc', species_hint: 'x', is_rare: true }),
    features,
    dtypes,
    true,
  );
  assert.equal(badNumeric.ok, false);

  const boolAsNumber = validateJsonSampleInput(
    JSON.stringify({ sepal_length: true, species_hint: 'x', is_rare: true }),
    features,
    dtypes,
    true,
  );
  assert.equal(boolAsNumber.ok, false);
});

test('buildFormSamplePayload validates required fields, numbers, booleans, and strings', () => {
  const ok = buildFormSamplePayload(
    { sepal_length: ' 5.4 ', species_hint: 'virginica', is_rare: '1' },
    features,
    dtypes,
    true,
  );
  assert.equal(ok.ok, true);
  if (ok.ok) {
    assert.deepEqual(ok.payload, [{ sepal_length: 5.4, species_hint: 'virginica', is_rare: true }]);
  }

  const emptyCol = buildFormSamplePayload(
    { sepal_length: '1.2', species_hint: '   ', is_rare: 'false' },
    features,
    dtypes,
    true,
  );
  assert.equal(emptyCol.ok, false);
  if (!emptyCol.ok) assert.match(emptyCol.error, /species_hint/);

  const badNumber = buildFormSamplePayload(
    { sepal_length: 'Infinity', species_hint: 'a', is_rare: 'false' },
    features,
    dtypes,
    true,
  );
  assert.equal(badNumber.ok, false);

  for (const invalidBool of ['yes', 'maybe']) {
    const badBool = buildFormSamplePayload(
      { sepal_length: '2.0', species_hint: 'a', is_rare: invalidBool },
      features,
      dtypes,
      true,
    );
    assert.equal(badBool.ok, false);
  }
});

test('readErrorStatus and readErrorMessage safely narrow unknown errors', () => {
  assert.equal(readErrorStatus({ status: 422 }), 422);
  assert.equal(readErrorStatus(new Error('boom')), undefined);
  assert.equal(readErrorMessage(new Error('failed')), 'failed');
  assert.equal(readErrorMessage({ message: 'bad input' }), 'bad input');
  assert.equal(readErrorMessage('raw text'), 'raw text');
});
