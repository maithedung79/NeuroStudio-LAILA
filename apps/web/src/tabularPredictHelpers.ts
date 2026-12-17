import { booleanFeature } from './predictionValues.js';
import type { TabularInferenceItem } from './types/run.js';

export type ValidationOutcome =
  | { ok: true; payload: Record<string, unknown>[] }
  | { ok: false; error: string };

export function buildInitialSampleValues(
  features: string[],
  dtypes: Record<string, string>,
): { values: Record<string, string>; rawJson: string } {
  const sample = Object.fromEntries(
    features.map((col) => [
      col,
      dtypes[col] === 'boolean' ? false : dtypes[col] === 'categorical' ? '' : 0,
    ]),
  );
  const values: Record<string, string> = {};
  for (const col of features) {
    values[col] = String(sample[col]);
  }
  return { values, rawJson: JSON.stringify([sample], null, 2) };
}

export function validateJsonSampleInput(
  rawJson: string,
  features: string[],
  dtypes: Record<string, string>,
  en: boolean,
): ValidationOutcome {
  let parsed: unknown;
  try {
    parsed = JSON.parse(rawJson);
  } catch {
    return {
      ok: false,
      error: en
        ? 'Invalid JSON. Enter a JSON object or array of records matching all feature columns and try again.'
        : 'JSON không hợp lệ. Hãy nhập một đối tượng hoặc mảng JSON chứa đủ cột đặc trưng rồi thử lại.',
    };
  }

  const rows: unknown[] = Array.isArray(parsed) ? parsed : [parsed];
  if (!rows.length) {
    return { ok: false, error: en ? 'Enter at least one sample.' : 'Cần ít nhất một mẫu.' };
  }

  const sanitized: Record<string, unknown>[] = [];
  for (const [index, row] of rows.entries()) {
    const prefix = (en ? 'Sample #' : 'Mẫu #') + (index + 1) + ': ';
    if (!row || typeof row !== 'object' || Array.isArray(row)) {
      return {
        ok: false,
        error: prefix + (en ? 'Expected a JSON object.' : 'Cần một đối tượng JSON.'),
      };
    }
    const record = { ...(row as Record<string, unknown>) };
    for (const col of features) {
      if (!Object.prototype.hasOwnProperty.call(record, col)) {
        return {
          ok: false,
          error: prefix + (en ? 'Missing column ' : 'Thiếu cột ') + col,
        };
      }
      const value = record[col];
      if (dtypes[col] === 'boolean') {
        const coerced = booleanFeature(value);
        if (coerced === undefined) {
          return {
            ok: false,
            error: prefix + col + (en ? ' requires true or false.' : ' cần true hoặc false.'),
          };
        }
        record[col] = coerced;
        continue;
      }
      if (
        value !== null &&
        (typeof value === 'object' ||
          (dtypes[col] === 'numeric' &&
            (typeof value === 'boolean' || !Number.isFinite(Number(value)))))
      ) {
        return {
          ok: false,
          error: prefix + (en ? 'Invalid value in ' : 'Giá trị không hợp lệ ở cột ') + col,
        };
      }
    }
    sanitized.push(record);
  }
  return { ok: true, payload: sanitized };
}

export function buildFormSamplePayload(
  values: Record<string, string>,
  features: string[],
  dtypes: Record<string, string>,
  en: boolean,
): ValidationOutcome {
  const row: Record<string, unknown> = {};
  for (const col of features) {
    const raw = (values[col] ?? '').trim();
    if (!raw) {
      return {
        ok: false,
        error: en
          ? `Column "${col}" is empty. Fill in a value for "${col}" and try again.`
          : `Cột "${col}" đang trống. Hãy nhập giá trị cho "${col}" rồi thử lại.`,
      };
    }
    if (dtypes[col] === 'boolean') {
      const parsed = booleanFeature(raw);
      if (parsed === undefined) {
        return {
          ok: false,
          error: col + (en ? ' requires true or false.' : ' cần true hoặc false.'),
        };
      }
      row[col] = parsed;
    } else if (dtypes[col] === 'numeric') {
      const parsed = Number(raw);
      if (!Number.isFinite(parsed)) {
        return {
          ok: false,
          error: en
            ? `Column "${col}" requires a finite number (received "${raw}"). Fix "${col}" and try again.`
            : `Cột "${col}" cần một số hữu hạn (nhận "${raw}"). Hãy sửa trường "${col}" rồi thử lại.`,
        };
      }
      row[col] = parsed;
    } else {
      row[col] = raw;
    }
  }
  return { ok: true, payload: [row] };
}

export function readErrorStatus(error: unknown): number | undefined {
  if (typeof error === 'object' && error !== null && 'status' in error && typeof error.status === 'number') {
    return error.status;
  }
  return undefined;
}

export function readErrorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  if (typeof error === 'object' && error !== null && 'message' in error && typeof error.message === 'string') {
    return error.message;
  }
  return String(error);
}

export type TabularPredictionList = TabularInferenceItem[];
