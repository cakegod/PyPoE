// Parse-only check for optional/not-ready variants (not part of the combined CSS proof).
// Usage: node verification/parse-check.mjs <file.css> [file2.css ...]
import fs from 'node:fs';
import postcss from 'postcss';
import nesting from 'postcss-nesting';

let failed = false;
for (const file of process.argv.slice(2)) {
  try {
    postcss([nesting()]).process(fs.readFileSync(file, 'utf8'), { from: file });
    console.log('PostCSS parse + nest flatten: OK', file);
  } catch (error) {
    failed = true;
    console.log('PostCSS parse + nest flatten: FAIL', file, error.message);
  }
}
process.exitCode = failed ? 1 : 0;
