/** Verify zero explicit TypeScript `any` keywords across apps/web/src/ via the TypeScript AST. */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import ts from 'typescript';

const SRC_ROOT = resolve(import.meta.dirname, '..', 'src');

function collectSourceFiles(dir) {
  const results = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    const st = statSync(full);
    if (st.isDirectory()) {
      results.push(...collectSourceFiles(full));
    } else if (/\.(ts|tsx)$/.test(entry) && !entry.endsWith('.d.ts')) {
      results.push(full);
    }
  }
  return results.sort();
}

const findings = [];
for (const file of collectSourceFiles(SRC_ROOT)) {
  const text = readFileSync(file, 'utf8');
  const scriptKind = file.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, scriptKind);

  const visit = (node) => {
    if (node.kind === ts.SyntaxKind.AnyKeyword) {
      const pos = source.getLineAndCharacterOfPosition(node.getStart(source));
      findings.push({
        file: relative(resolve(SRC_ROOT, '..'), file).replaceAll('\\', '/'),
        line: pos.line + 1,
        col: pos.character + 1,
      });
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
}

if (findings.length > 0) {
  console.error(`Found ${findings.length} explicit TypeScript 'any' occurrence(s):`);
  for (const item of findings) {
    console.error(`  ${item.file}:${item.line}:${item.col}`);
  }
  process.exit(1);
}

console.log('OK: 0 explicit TypeScript `any` usages across apps/web/src/');
