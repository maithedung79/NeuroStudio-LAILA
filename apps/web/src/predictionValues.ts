// Match the boolean values accepted by tabular_inference.validate_row.
export function booleanFeature(value: unknown): boolean | undefined {
  const input = typeof value === 'string' ? value.trim().toLowerCase() : value;
  if (input === true || input === 'true' || input === 1 || input === '1') return true;
  if (input === false || input === 'false' || input === 0 || input === '0') return false;
  return undefined;
}
