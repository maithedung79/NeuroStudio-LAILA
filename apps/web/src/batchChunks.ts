/** Row-count and UTF-8 JSON byte-budget batching for tabular CSV batch inference (#95). */

export const MAX_BATCH_ROWS = 128;
/** Keep comfortable headroom under the API's 4 MiB canonical(sample) limit. */
export const MAX_BATCH_UTF8_BYTES = 3 * 1024 * 1024;

const encoder = new TextEncoder();

export function utf8ByteLength(text: string): number {
  return encoder.encode(text).length;
}

export function chunkRowsBySize<T>(
  rows: readonly T[],
  maxRows = MAX_BATCH_ROWS,
  maxBytes = MAX_BATCH_UTF8_BYTES,
): T[][] {
  if (!rows.length) return [];
  const rowCap = Math.max(1, Math.floor(maxRows));
  const byteCap = Math.max(2, Math.floor(maxBytes));
  const chunks: T[][] = [];
  let current: T[] = [];
  let currentBytes = 2; // "[]"

  for (const row of rows) {
    const rowBytes = utf8ByteLength(JSON.stringify(row));
    const added = current.length === 0 ? rowBytes : rowBytes + 1; // "," separator
    if (current.length > 0 && (current.length >= rowCap || currentBytes + added > byteCap)) {
      chunks.push(current);
      current = [row];
      currentBytes = 2 + rowBytes;
    } else {
      current.push(row);
      currentBytes += added;
    }
  }
  if (current.length > 0) chunks.push(current);
  return chunks;
}

export function isBatchLimitError(error: unknown): boolean {
  if (!error || typeof error !== 'object') return false;
  const candidate = error as { code?: unknown; status?: unknown; message?: unknown };
  if (candidate.code === 'INFERENCE_BATCH_LIMIT') return true;
  if (
    candidate.status === 422 &&
    typeof candidate.message === 'string' &&
    candidate.message.includes('INFERENCE_BATCH_LIMIT')
  ) {
    return true;
  }
  return false;
}

export async function sendAdaptiveBatches<Row, Result>(
  rows: readonly Row[],
  send: (chunk: Row[]) => Promise<Result[]>,
  options: { maxRows?: number; maxBytes?: number } = {},
): Promise<Result[]> {
  const queue = chunkRowsBySize(rows, options.maxRows, options.maxBytes);
  const collected: Result[] = [];
  while (queue.length > 0) {
    const chunk = queue.shift()!;
    try {
      const part = await send(chunk);
      collected.push(...part);
    } catch (error) {
      if (isBatchLimitError(error) && chunk.length > 1) {
        const mid = Math.ceil(chunk.length / 2);
        queue.unshift(chunk.slice(0, mid), chunk.slice(mid));
        continue;
      }
      throw error;
    }
  }
  return collected;
}
