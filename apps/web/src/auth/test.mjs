// Run the client, session and form tests on Node 22+ without adding browser dependencies.
import {execFileSync} from 'node:child_process';
import {mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

const output = mkdtempSync(join(tmpdir(), 'neurostudio-auth-'));
function node(...args) {
  execFileSync(process.execPath, args, {stdio: 'inherit'});
}

try {
  writeFileSync(join(output, 'package.json'), JSON.stringify({type: 'module'}));
  node('node_modules/typescript/bin/tsc',
    '--target', 'ES2022', '--module', 'NodeNext', '--moduleResolution', 'NodeNext',
    '--lib', 'ES2022,DOM', '--strict', '--skipLibCheck', '--outDir', output,
    'src/auth/client/http.test.ts', 'src/auth/bootstrap/session.test.ts');
  node('--experimental-strip-types', '--test', 'src/auth/ui/auth.test.mjs',
    join(output, 'client/http.test.js'), join(output, 'bootstrap/session.test.js'));
} finally {
  rmSync(output, {force: true, recursive: true});
}
