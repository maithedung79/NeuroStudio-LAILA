export type RestoreShell = 'bash' | 'powershell';

/** A single literal argument, with no variable or command expansion. */
export function restoreArgument(path: string, shell: RestoreShell): string {
  const quoted = shell === 'bash'
    ? path.replaceAll("'", "'\\''")
    // PowerShell also treats typographic single quotes as delimiters.
    : path.replace(/['\u2018\u2019\u201a\u201b]/g, quote => quote + quote);
  return `--data-dir '${quoted}'`;
}
