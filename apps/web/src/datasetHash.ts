/** Dataset version labels are not content hashes. Keep report provenance aligned with Model Card. */
export function datasetContentHash(manifest?: {dataset_sha256?: string; dataset_hash?: string} | null): string | undefined {
  return [manifest?.dataset_sha256, manifest?.dataset_hash].find(value => typeof value === 'string' && /^[a-f0-9]{64}$/i.test(value));
}
