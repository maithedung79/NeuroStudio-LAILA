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
    '--rootDir', 'src',
    '--lib', 'ES2022,DOM', '--strict', '--skipLibCheck', '--outDir', output,
    'src/auth/client/http.test.ts', 'src/auth/bootstrap/session.test.ts',
    'src/projects/draftStorage.test.ts', 'src/tasks/validation.test.ts',
    'src/batchChunks.test.ts', 'src/runHistory.test.ts', 'src/graphAutoFix.test.ts', 'src/restoreArgument.test.ts', 'src/automlReport.test.ts', 'src/deviceOptions.test.ts',
    'src/tabularPredictHelpers.test.ts', 'src/explorationHelpers.test.ts', 'src/comparison.test.ts', 'src/pollScheduler.test.ts', 'src/comparisonLoader.test.ts', 'src/csvPreflight.test.ts', 'src/contextHelp.test.ts', 'src/upgradeReceipt.test.ts');
  node('--experimental-strip-types', '--test', 'src/auth/ui/auth.test.mjs',
    join(output, 'auth/client/http.test.js'),
    join(output, 'auth/bootstrap/session.test.js'),
    join(output, 'projects/draftStorage.test.js'),
    join(output, 'tasks/validation.test.js'),
    join(output, 'batchChunks.test.js'),
    join(output, 'runHistory.test.js'),
    join(output, 'graphAutoFix.test.js'), join(output, 'restoreArgument.test.js'), join(output, 'automlReport.test.js'), join(output,'deviceOptions.test.js'),
    join(output, 'tabularPredictHelpers.test.js'),
    join(output, 'explorationHelpers.test.js'), join(output, 'comparison.test.js'), join(output, 'pollScheduler.test.js'), join(output, 'comparisonLoader.test.js'), join(output, 'csvPreflight.test.js'), join(output, 'contextHelp.test.js'), join(output, 'upgradeReceipt.test.js'));
} finally {
  rmSync(output, {force: true, recursive: true});
}
