import {restoreArgument, type RestoreShell} from './restoreArgument.js';
const testModule = 'node:test' as string;
const assertModule = 'node:assert/strict' as string;
const childModule = 'node:child_process' as string;
const processModule = 'node:process' as string;
const {test} = await import(testModule);
const {default: assert} = await import(assertModule);
const {spawnSync} = await import(childModule);
const {platform} = await import(processModule);

for (const shell of ['bash', 'powershell'] as const) {
  const executable = shell === 'bash' ? 'bash' : 'pwsh';
  const available = !spawnSync(executable, ['--version']).error;
  const required = shell === (platform === 'win32' ? 'powershell' : 'bash');
  test(`${shell} receives the exact restored and original workspace paths`, {skip: !required && !available}, () => {
    assert.ok(available, `${executable} must be installed on this platform`);
    const paths = [
      '/workspace/Kho $$', '/workspace/Kho $&', '/workspace/Kho tiếng Việt',
      "/workspace/Kho 'cũ'", '/workspace/Kho "mới"', '/workspace/Kho ‘cũ’ ‚mới‛',
      '/workspace/Kho $(printf changed) `printf changed` ${HOME}',
      '/workspace/Kho\nxuống dòng', "C:\\Users\\LAILA\\Kho 'cũ' $$ $&",
    ];
    for (const path of paths) {
      const argument = restoreArgument(path, shell as RestoreShell);
      const script = shell === 'bash'
        ? `set -- ${argument}; printf '%s\\0' "$@"`
        : `function Receive-Arguments { ConvertTo-Json -Compress -InputObject @($args) }; Receive-Arguments ${argument}`;
      const result = spawnSync(executable, shell === 'bash'
        ? ['--noprofile', '--norc', '-c', script]
        : ['-NoProfile', '-NonInteractive', '-Command', script], {encoding: 'utf8'});
      assert.equal(result.status, 0, result.stderr);
      const received = shell === 'bash' ? result.stdout.split('\0').slice(0, -1) : JSON.parse(result.stdout.trim());
      assert.deepEqual(received, ['--data-dir', path]);
    }
  });
}
