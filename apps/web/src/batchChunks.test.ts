import {
  MAX_BATCH_ROWS,
  MAX_BATCH_UTF8_BYTES,
  chunkRowsBySize,
  isBatchLimitError,
  sendAdaptiveBatches,
  utf8ByteLength,
} from './batchChunks.js';

const loadTest: string = 'node:test';
const loadAssert: string = 'node:assert/strict';
const { test } = await import(loadTest);
const { default: assert } = await import(loadAssert);

function makeLongVietnameseSurveyRows(rowCount: number, colCount: number): Record<string, number>[] {
  const headers = Array.from(
    { length: colCount },
    (_, c) =>
      `Câu hỏi khảo sát chi tiết số ${String(c + 1).padStart(3, '0')}: Bạn đánh giá mức độ hài lòng về trải nghiệm xây dựng mô hình học máy, hướng dẫn xử lý dữ liệu và tài liệu thực hành trực quan trên thang điểm từ 1 đến 10 như thế nào trong học kỳ này?`,
  );
  return Array.from({ length: rowCount }, (_, r) => {
    const row: Record<string, number> = {};
    for (let c = 0; c < colCount; c++) {
      row[headers[c]] = (r + c) % 10;
    }
    return row;
  });
}

test('chunkRowsBySize splits 128-column long Vietnamese headers under the 4 MiB API cap while preserving order', () => {
  const rows = makeLongVietnameseSurveyRows(128, 128);
  const unchunkedBytes = utf8ByteLength(JSON.stringify(rows));
  assert.ok(
    unchunkedBytes > 4 * 1024 * 1024,
    `Expected unchunked JSON > 4 MiB to reproduce #95, got ${unchunkedBytes} bytes`,
  );

  const chunks = chunkRowsBySize(rows, MAX_BATCH_ROWS, MAX_BATCH_UTF8_BYTES);
  assert.ok(chunks.length >= 2, `Expected >=2 chunks, got ${chunks.length}`);
  const reassembled: Record<string, number>[] = [];
  for (const chunk of chunks) {
    assert.ok(chunk.length >= 1 && chunk.length <= MAX_BATCH_ROWS);
    const bytes = utf8ByteLength(JSON.stringify(chunk));
    assert.ok(bytes <= MAX_BATCH_UTF8_BYTES, `Chunk exceeded 3 MiB budget: ${bytes}`);
    reassembled.push(...chunk);
  }
  assert.equal(reassembled.length, 128);
  assert.deepEqual(reassembled, rows);
});

test('sendAdaptiveBatches halves batches on 422 INFERENCE_BATCH_LIMIT and preserves exact row order', async () => {
  const rows = Array.from({ length: 10 }, (_, idx) => ({ idx, label_hint: 'x'.repeat(200) }));
  const seenSizes: number[] = [];
  const results = await sendAdaptiveBatches(
    rows,
    async (chunk) => {
      seenSizes.push(chunk.length);
      if (chunk.length > 3) {
        const err = new Error('INFERENCE_BATCH_LIMIT: Kích thước lô dự đoán vượt quá 4 MiB.') as Error & {
          status?: number;
          code?: string;
        };
        err.status = 422;
        err.code = 'INFERENCE_BATCH_LIMIT';
        throw err;
      }
      return chunk.map((r) => ({ idx: r.idx }));
    },
    { maxRows: 128, maxBytes: 10 * 1024 * 1024 },
  );

  assert.deepEqual(
    results.map((r) => r.idx),
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
  );
  assert.ok(seenSizes.includes(10));
  assert.ok(seenSizes.includes(5));
});

test('sendAdaptiveBatches propagates single-row INFERENCE_BATCH_LIMIT and non-limit errors without retrying', async () => {
  assert.equal(isBatchLimitError({ code: 'INFERENCE_BATCH_LIMIT', status: 422 }), true);
  assert.equal(
    isBatchLimitError({ status: 422, message: 'INFERENCE_BATCH_LIMIT: too large' }),
    true,
  );
  assert.equal(isBatchLimitError({ code: 'CPU_QUOTA_EXCEEDED', status: 429 }), false);

  let singleCalls = 0;
  await assert.rejects(
    () =>
      sendAdaptiveBatches([{ a: 1 }], async () => {
        singleCalls++;
        throw Object.assign(new Error('INFERENCE_BATCH_LIMIT'), {
          code: 'INFERENCE_BATCH_LIMIT',
          status: 422,
        });
      }),
    /INFERENCE_BATCH_LIMIT/,
  );
  assert.equal(singleCalls, 1);

  let quotaCalls = 0;
  await assert.rejects(
    () =>
      sendAdaptiveBatches([{ a: 1 }, { a: 2 }, { a: 3 }], async () => {
        quotaCalls++;
        throw Object.assign(new Error('CPU_QUOTA_EXCEEDED'), {
          code: 'CPU_QUOTA_EXCEEDED',
          status: 429,
        });
      }),
    /CPU_QUOTA_EXCEEDED/,
  );
  assert.equal(quotaCalls, 1);
});
