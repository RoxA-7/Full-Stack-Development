#!/usr/bin/env node
/**
 * Syntax-check every test script in the combined Postman collection.
 *
 * Parsing only - nothing is executed and no request is sent. A script that
 * fails here would throw a SyntaxError inside the Postman Runner, which is
 * exactly the kind of breakage a merge could introduce.
 *
 * Usage: node dev/check_combined_postman.js
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const FILES = process.argv.slice(2);
const TARGETS = FILES.length
  ? FILES
  : [
      'postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json',
      'postman/read_stage.postman_collection.json',
      'postman/auth_stage.postman_collection.json',
      'postman/write_stage.postman_collection.json',
      'postman/statistics_stage.postman_collection.json',
    ];

let grandTotal = 0;
let grandBad = 0;

for (const rel of TARGETS) {
  const file = path.join(ROOT, rel);
  if (!fs.existsSync(file)) {
    console.log(`SKIP  ${rel} (not found)`);
    continue;
  }
  const collection = JSON.parse(fs.readFileSync(file, 'utf8'));

  let requests = 0;
  let scripts = 0;
  const failures = [];

  const visit = (items, folder) => {
    for (const node of items) {
      if (node.item) {
        visit(node.item, node.name || folder);
        continue;
      }
      requests += 1;
      for (const event of node.event || []) {
        if (event.listen !== 'test') continue;
        scripts += 1;
        const body = (event.script && event.script.exec || []).join('\n');
        try {
          // Compile inside a function scope: parses the body, runs nothing.
          new vm.Script(`(function(pm, pm_globals){\n${body}\n})`, {
            filename: `${node.name || 'request'}.js`,
          });
        } catch (err) {
          failures.push(`${node.name || 'request'} :: ${err.message}`);
        }
      }
    }
  };

  // collection-level scripts count too
  for (const event of collection.event || []) {
    if (event.listen !== 'test') continue;
    scripts += 1;
    const body = (event.script && event.script.exec || []).join('\n');
    try {
      new vm.Script(`(function(pm){\n${body}\n})`, { filename: 'collection-level.js' });
    } catch (err) {
      failures.push(`collection-level :: ${err.message}`);
    }
  }

  visit(collection.item || [], '');

  grandTotal += scripts;
  grandBad += failures.length;

  const name = collection.info ? collection.info.name : rel;
  console.log(`${failures.length ? 'FAIL' : 'OK  '}  ${name}`);
  console.log(`      requests=${requests}  test-scripts=${scripts}  syntax-errors=${failures.length}`);
  for (const f of failures.slice(0, 8)) console.log(`        ! ${f}`);
}

console.log('');
console.log(`TOTAL test scripts parsed: ${grandTotal}   syntax errors: ${grandBad}`);
process.exit(grandBad === 0 ? 0 : 1);
