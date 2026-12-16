// Click-through check of a views page, in a headless browser (port of the WI-020 check).
// Opens every view by clicking its block in the parent view (the real zoom), screenshots it,
// zooms back out, and reports script errors, URLs loaded, a page wider than the window, views not reached and
// blocks with text overflowing the box (specification §4, check Page).
// Usage: node check_page.mjs <page.html> <screens folder> [width] [height]
// Needs playwright (or playwright-core) resolvable by Node; PLAYWRIGHT names another module path,
// CHROME the path of a Chromium build where playwright has none.
import fs from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium } = process.env.PLAYWRIGHT ? await import(process.env.PLAYWRIGHT) : require('playwright');
const [,, page, out, W = '1600', H = '950'] = process.argv;
fs.mkdirSync(out, { recursive: true });
const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
const p = await b.newPage({ viewport: { width: +W, height: +H } });
const errs = [];
p.on('pageerror', e => errs.push(String(e)));
await p.route(/^(?!file:|data:|blob:|about:)/, r => r.abort());
p.on('request', r => { if (!/^(file|data|blob|about):/.test(r.url())) errs.push('URL loaded: ' + r.url()); });
p.on('console', m => { if (m.type() === 'error' && !/fonts\.g/.test(m.text())) errs.push(m.text()); });
await p.goto('file://' + fs.realpathSync(page));
await p.waitForTimeout(800);
const wide = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
if (wide > 0) errs.push(`page wider than the window by ${wide} px`);
const views = await p.evaluate(() => Object.keys(DATA.views));
const parent = await p.evaluate(() => Object.fromEntries(Object.keys(DATA.views).map(v => [v, v === DATA.root ? null : (DATA.items[v].parent || DATA.root)])));
const idle = async () => { await p.waitForFunction(() => !window.__views.busy, null, { timeout: 8000 }); await p.waitForTimeout(250); };
const reached = new Set();
const report = [];
async function overflow() {
  return p.evaluate(() => {
    const bad = [];
    document.querySelectorAll('#svg .nd').forEach(g => {
      const r = g.querySelector('.bx').getBBox();
      g.querySelectorAll('text').forEach(t => {
        const q = t.getBBox();
        if (q.x < r.x - 1 || q.x + q.width > r.x + r.width + 1 || q.y < r.y - 1 || q.y + q.height > r.y + r.height + 1) bad.push(`${g.dataset.id}: "${t.textContent}"`);
      });
    });
    return bad;
  });
}
async function visit(v) {
  const path = [];
  for (let x = v; x; x = parent[x]) path.unshift(x);
  await p.evaluate(r => window.__views.goView(r), path[0]);
  await idle();
  for (const x of path.slice(1)) {
    await p.click(`#svg .nd[data-id="${x}"]`);
    await idle();
  }
  const cur = await p.evaluate(() => window.__views.cur);
  if (cur === v) reached.add(v);
  await p.mouse.move(5, 5);
  await p.waitForTimeout(150);
  await p.screenshot({ path: `${out}/view-${v}.png` });
  const of = await overflow();
  report.push(`${v}: ${cur === v ? 'reached' : 'NOT reached (at ' + cur + ')'}${of.length ? '; text outside its box: ' + of.join(', ') : ''}`);
}
for (const v of views) await visit(v);
// zoom out from the deepest view twice
await p.keyboard.press('Escape'); await idle(); await p.keyboard.press('Escape'); await idle();
const after = await p.evaluate(() => window.__views.cur);
report.push(`zoom out twice from the last view: now at ${after}`);
console.log(report.join('\n'));
console.log(`views: ${views.length}, reached: ${reached.size}`);
console.log(errs.length ? 'ERRORS:\n' + errs.join('\n') : 'errors: 0');
await b.close();
process.exit(errs.length || reached.size !== views.length ? 1 : 0);
