// Renders register bit-field diagrams at build time with bit-field (WaveDrom bit-field, MIT,
// Aliaksei Chapyzhenka, https://github.com/wavedrom/bitfield), installed globally (npm root -g).
// stdin: {"<register>": {"fields": [...], "opt": {...}}}; stdout: {"<register>": "<svg ...>"}.
// No bit-field code is copied into the pages: only the SVG it draws.
'use strict';
const path = require('path');
const {execSync} = require('child_process');
const root = execSync('npm root -g').toString().trim();
const lib = require(path.join(root, 'bit-field', 'lib'));
const onml = require(path.join(root, 'bit-field', 'node_modules', 'onml'));
let src = '';
process.stdin.on('data', d => { src += d; });
process.stdin.on('end', () => {
  const regs = JSON.parse(src);
  const out = {};
  for (const [name, r] of Object.entries(regs)) {
    out[name] = onml.stringify(lib.render(r.fields, r.opt));
  }
  process.stdout.write(JSON.stringify(out));
});
