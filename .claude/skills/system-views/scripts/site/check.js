// Browser check of the four pages of the first iteration (WI-050): life-cycle overview, module page, requirements
// overview, system explorer; light and dark theme, 1440x900 and 1920x1080.
// usage: eval "$(python3 <aeo-agent>/.claude/skills/human-projection/scripts/check_page.py --env)"
//        NODE_PATH=<folder with playwright-core> node check.js <folder with the built pages> [--shots <folder>] [--full] [--page home|modules|requirements|system]
// Every page x theme x size: opens the page from disk; fails on a script error, on any URL other than the page and
// its assets/, on horizontal overflow, on an in-page link without a target, on the wrong theme; the three overview
// pages must fit the first view without vertical scroll.
// Then, per page kind (the checks of the round that built it):
//   life cycle     theme default and switch kept across pages; tooltips; the moved-on banner fits.
//   module         flow tabs, stepper, legend hover, in-page links.
//   requirements   the overview tab first and by default: one tile per functional area and the no-area tile, the totals
//                  summing to the strip's subrequirements, each tile opening the forward tree at its area; then the
//                  hover card on every target, every item opens by #id, panel links, link chain, a stage by a click, the
//                  backward view, every count opens a list of as many items, the home counts open theirs; no text under 12 px.
//   system         four zoom levels by clicks and wheel, every block/line/port hovered and clicked, every item by #id,
//                  every scenario played to its end, autoplay, link from another page (#<checks.module>).
//                  Level 0 (WI-050 A1.1): the first view; every actor shown, every actor opens its goal tree, the tree
//                  fits, every flow link resolves (system.html#<id> plays) or is listed (software.html, a later page).
// Screenshots go to <shots> (default ./screens); the report to <shots>/check.txt; the exit code is 0 on PASS.
'use strict';
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright-core');

const argv = process.argv.slice(2);
const flag = n => { const i = argv.indexOf(n); return i < 0 ? null : argv[i + 1]; };
const OUT = path.resolve(argv.find(a => !a.startsWith('--') && ![flag('--shots'), flag('--page'), flag('--project')].includes(a)) || '.');
// check targets from the project's presentation file (.projections/presentation.yaml, key checks); --project <repo>
const PROJECT = path.resolve(flag('--project') || path.join(OUT, '..', '..'));
const C = JSON.parse(require('child_process').execFileSync('python3', ['-c',
  'import json,sys,yaml; print(json.dumps((yaml.safe_load(open(sys.argv[1])) or {}).get("checks") or {}))',
  path.join(PROJECT, '.projections', 'presentation.yaml')]).toString());
for (const k of ['module', 'module_ids', 'area', 'requirement_stated', 'requirement_hover', 'requirement_open', 'procedure']) {
  if (!C[k]) { console.log(`FAIL presentation file: checks.${k} not set (${PROJECT})`); process.exit(2); }
}
const SHOTS = path.resolve(flag('--shots') || 'screens');
const ASSETS = 'file://' + path.join(OUT, 'assets') + '/';
const SIZES = [[1440, 900], [1920, 1080]];
const KEY = 'views:theme';
const full = argv.includes('--full');
const url = rel => 'file://' + path.join(OUT, rel);

let browser, failures = 0;
const out = [];
const fail = m => { failures++; out.push('FAIL ' + m); };
const log = m => out.push(m);

// ---------------------------------------------------------------------------- life cycle and module page (round 2)
async function checkLifecycleAndModule() {
  // WI-050 iteration 2: every module page (one per arch/modules/<module>/spec.yaml)
  const PAGES = ['index.html'].concat(fs.readdirSync(path.join(OUT, 'modules')).filter(f => f.endsWith('.html')).sort().map(f => 'modules/' + f));
  const THEMES = ['light', 'dark'];
  const log = [], report = [];
  // default theme per page, switch, kept across pages
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await ctx.newPage();
    const th = () => page.evaluate(() => document.documentElement.getAttribute('data-theme'));
    await page.goto(url('index.html'));
    const homeDefault = await th();
    await page.goto(url(`modules/${C.module}.html`));
    const modDefault = await th();
    await page.click('#theme');
    const afterClick = await th();
    const stored = await page.evaluate(k => localStorage.getItem(k), KEY);
    await page.goto(url('index.html'));
    const homeAfter = await th();
    await page.click('#theme');
    await page.goto(url(`modules/${C.module}.html`));
    const modAfter = await th();
    const ok = homeDefault === 'dark' && modDefault === 'light' && afterClick === 'dark' && stored === 'dark'
      && homeAfter === 'dark' && modAfter === 'light';
    log.push(`theme: home default ${homeDefault}, module default ${modDefault}; switch on module -> ${afterClick} ` +
      `(stored ${stored}); home then ${homeAfter}; switch on home, module then ${modAfter}: ${ok ? 'ok' : 'FAIL'}`);
    if (!ok) failures++;
    await ctx.close();
  }

  // ---- 2. and 3. every page, theme and size
  for (const rel of PAGES) {
    for (const theme of THEMES) {
      for (const [w, h] of SIZES) {
        const ctx = await browser.newContext({ viewport: { width: w, height: h } });
        await ctx.addInitScript(([k, t]) => { try { localStorage.setItem(k, t); } catch (e) { /* none */ } }, [KEY, theme]);
        const page = await ctx.newPage();
        const errors = [], urls = [];
        page.on('pageerror', e => errors.push('pageerror: ' + e.message));
        page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
        page.on('request', r => { const u = r.url().split('?')[0]; if (u !== url(rel) && !u.startsWith(ASSETS)) urls.push(r.url()); });
        await page.goto(url(rel));
        await page.addStyleTag({ content: 'html { scroll-behavior: auto !important; }' });
        await page.waitForTimeout(300);
        const name = rel.replace(/\//g, '_').replace('.html', '');
        await page.screenshot({ path: path.join(SHOTS, `${name}-${theme}-${w}x${h}.png`) });
        if (full && rel.startsWith('modules')) await page.screenshot({ path: path.join(SHOTS, `${name}-${theme}-${w}-full.png`), fullPage: true });
        const m = await page.evaluate(() => {
          const out = {};
          out.theme = document.documentElement.getAttribute('data-theme');
          out.scrollW = document.documentElement.scrollWidth;
          out.innerW = window.innerWidth;
          out.scrollH = document.documentElement.scrollHeight;
          out.innerH = window.innerHeight;
          const bad = [];
          document.querySelectorAll('a[href^="#"]').forEach(a => {
            const id = decodeURIComponent(a.getAttribute('href').slice(1));
            if (id && !document.getElementById(id)) bad.push(id);
          });
          out.badAnchors = [...new Set(bad)];
          out.inPage = document.querySelectorAll('a[href^="#"]').length;
          out.words = document.body.innerText.split(/\s+/).filter(Boolean).length;
          const small = new Set();
          document.querySelectorAll('body *').forEach(el => {
            for (const n of el.childNodes) if (n.nodeType === 3 && n.textContent.trim()) {
              const r = el.getBoundingClientRect(); if (r.width === 0) break;
              const px = parseFloat(getComputedStyle(el).fontSize);
              if (el.closest('svg')) { const svg = el.closest('svg'); const s = svg.getBoundingClientRect().width / (svg.viewBox.baseVal.width || svg.getBoundingClientRect().width); if (px * s < 10.5) small.add('svg ' + (svg.getAttribute('class') || '') + ' ' + (px * s).toFixed(1)); }
              else if (px < 11.5) small.add(el.tagName.toLowerCase() + '.' + el.className + ' ' + px.toFixed(1));
              break;
            }
          });
          out.small = [...small].slice(0, 10);
          return out;
        });
        const clicks = [];
        if (m.theme !== theme) { failures++; clicks.push(`FAIL theme is ${m.theme}`); }
        if (theme === 'light') {
          if (rel.startsWith('modules')) {
            // module sections are tabs (WI-062): open the flows tab before the stepper clicks
            await page.evaluate(() => { const n = document.querySelector('.mnav .nv[data-tab="flows"]'); if (n) n.click(); });
            for (const t of await page.$$('.tabs .tab')) {
              await t.click();
              const n = await page.evaluate(() => window.VIEWS_FLOW.state.scn);
              for (let k = 0; k < 4; k++) await page.click('[data-act="next"]');
              await page.click('[data-act="nexthere"]');
              await page.click('[data-act="prev"]');
              const st = await page.evaluate(() => ({ i: window.VIEWS_FLOW.state.i,
                on: document.querySelectorAll('.flowpane:not([hidden]) .srow.on').length,
                card: document.querySelectorAll('.stepcard:not([hidden])').length }));
              clicks.push(`${n}: step ${st.i + 1}, lit rows ${st.on}, cards ${st.card}`);
              if (st.on !== 1 || st.card !== 1) { failures++; clicks.push('  FAIL stepper state'); }
            }
            await page.click('.tabs .tab');
            // WI-062 (architect 2026-12-20 19:13): no text over text in the diagrams of a module page
            const overlapIn = async (sel) => page.evaluate((sel) => {
              const bad = [];
              document.querySelectorAll(sel).forEach(svg => {
                const r = [...svg.querySelectorAll('text')].map(t => ({ t: t.textContent, b: t.getBoundingClientRect() }))
                  .filter(x => x.b.width > 0 && x.t.trim());
                for (let i = 0; i < r.length; i++) for (let j = i + 1; j < r.length; j++) {
                  const a = r[i].b, c = r[j].b;
                  const w = Math.min(a.right, c.right) - Math.max(a.left, c.left), h = Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top);
                  if (w > 2 && h > 3) bad.push(`${r[i].t} / ${r[j].t}`);
                }
              });
              return bad;
            }, sel);
            const ov1 = await overlapIn('.flowpane:not([hidden]) svg.seq');
            await page.evaluate(() => { const n = document.querySelector('.mnav .nv[data-tab="spec"]'); if (n) n.click(); });
            const ov2 = await overlapIn('svg.strm');
            const ov = [...ov1, ...ov2];
            clicks.push(ov.length ? `FAIL text overlap in diagrams: ${ov.slice(0, 4).join(' | ')}` : 'diagrams: no text overlap (stream view, first flow)');
            if (ov.length) failures++;
            await page.evaluate(() => { const n = document.querySelector('.mnav .nv[data-tab="flows"]'); if (n) n.click(); });
            // KNOWN DEFECT of the first iteration, not fixed here (no change to what a page shows): the round-3 rule
            // `.st { position: absolute; overflow: hidden }` of site.css also hits `.steplist .st`, so the step list
            // collapses and its rows lie on top of each other. The click then goes to the element itself.
            // iteration 2: the module page has no step list (the diagram and the player only); the diagram row is clicked then
            const hasList = await page.evaluate(() => !!document.querySelector('.steplist'));
            const collapsed = hasList && await page.evaluate(() => document.querySelector('.steplist').getBoundingClientRect().height < 100);
            if (collapsed) clicks.push('KNOWN DEFECT: the step list is collapsed (.st of the requirements page, site.css line ~717)');
            await page.locator(hasList ? '.steplist .st:nth-child(3)' : '.flowpane:not([hidden]) .srow').nth(2).dispatchEvent('click');
            await page.keyboard.press('ArrowRight');
            await page.hover('.iflegend .lgi');
            clicks.push('legend hover lights ' + await page.evaluate(() => document.querySelectorAll('svg.ctx .lit').length) + ' figure part(s)');
            for (const id of C.module_ids) {
              await page.evaluate(i => { const a = document.createElement('a'); a.href = i; document.body.appendChild(a); a.click(); a.remove(); }, id);
              await page.waitForTimeout(60);
            }
            clicks.push('in-page links followed: ' + C.module_ids.join(', '));
          } else {
            await page.hover('#p-SYA');
            const t1 = await page.evaluate(() => !document.getElementById('tip').hidden);
            await page.hover('.mm');
            const t2 = await page.evaluate(() => !document.getElementById('tip').hidden);
            await page.hover('.count');
            const t3 = await page.evaluate(() => !document.getElementById('tip').hidden);
            clicks.push(`tooltips: process ${t1}, element square ${t2}, count ${t3}`);
            if (!(t1 && t2 && t3)) failures++;
          }
        }
        if (rel === 'index.html' && w === 1440 && theme === 'dark') {
          await page.hover('#p-PLA');
          await page.screenshot({ path: path.join(SHOTS, `index-dark-1440-tooltip.png`) });
          await page.mouse.move(2, 2);
          await page.goto(url(rel) + '?stale');
          await page.waitForTimeout(200);
          await page.screenshot({ path: path.join(SHOTS, `index-dark-1440-stale.png`) });
          const fit = await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight);
          clicks.push('with the moved-on banner, fits without scrolling: ' + fit);
          if (!fit) failures++;
        }
        if (rel.startsWith('modules/') && w === 1440) {   // WI-050 iteration 2: the module page's first screen fits 1440 x 900
          const nb = await page.evaluate(() => { const n = document.querySelector('.mnav'); return n ? Math.round(n.getBoundingClientRect().bottom + window.scrollY) : -1; });
          const ok = nb > 0 && nb <= h;
          clicks.push(`first screen (title, life cycle, context, place, sections) ends at ${nb}px: ${ok ? 'fits' : 'FAIL does not fit'}`);
          if (!ok) failures++;
        }
        if (rel === 'index.html' || rel.startsWith('modules/')) {   // WI-050 iteration 2: no text below 12 px on the home and module pages (SVG text as drawn)
          const under = await page.evaluate(mod => {
            document.getElementById('tip').hidden = false; document.getElementById('tip').innerHTML = '<b>x</b><span class="mono">y</span>';
            const bad = new Set();
            document.querySelectorAll('body *').forEach(el => {
              for (const n of el.childNodes) if (n.nodeType === 3 && n.textContent.trim()) {
                if (mod && el.getBoundingClientRect().width === 0) break;   // module pages: text not drawn (hidden flow, closed details, <title>)
                let px = parseFloat(getComputedStyle(el).fontSize); const svg = el.closest('svg');
                if (svg) px *= svg.getBoundingClientRect().width / svg.viewBox.baseVal.width;
                if (px < 12) bad.add(el.tagName.toLowerCase() + '.' + (el.getAttribute('class') || '') + ' ' + px.toFixed(1));
                break;
              }
            });
            document.getElementById('tip').hidden = true;
            return [...bad];
          }, rel.startsWith('modules/'));
          if (under.length) { failures++; clicks.push('FAIL text under 12 px: ' + under.join('; ')); }
          else clicks.push('no text under 12 px');
        }
        const over = m.scrollW > m.innerW + 1;
        const tall = rel === 'index.html' && m.scrollH > m.innerH;
        if (errors.length || urls.length || over || m.badAnchors.length || tall) failures++;
        report.push({ page: rel, theme, size: `${w}x${h}`, errors, urls, overflow: over ? m.scrollW - m.innerW : 0,
          height: m.scrollH, fits: !tall, words: m.words, inPageLinks: m.inPage, badAnchors: m.badAnchors, small: m.small, clicks });
        await ctx.close();
      }
    }
  }
  log.forEach(l => out.push(l));
  for (const r of report) {
    out.push(`${r.page} ${r.theme} ${r.size}: errors ${r.errors.length}, URLs ${r.urls.length}, overflow ${r.overflow}px, ` +
      `height ${r.height}px${r.page === 'index.html' ? (r.fits ? ' (fits)' : ' (SCROLLS)') : ''}, words ${r.words}, ` +
      `in-page links ${r.inPageLinks}, unresolved ${r.badAnchors.length}` + (r.badAnchors.length ? ' ' + r.badAnchors.slice(0, 20).join(' ') : ''));
    r.errors.forEach(e => out.push('  ' + e));
    r.urls.forEach(e => out.push('  URL ' + e));
    if (r.small.length) out.push('  small text: ' + r.small.join('; '));
    r.clicks.forEach(c => out.push('  ' + c));
  }
}

// ---------------------------------------------------------------------------- requirements page (iteration 2)
// no text under 12 px among the visible text of the page (the hover card included when shown)
const SMALL = () => {
  const bad = new Set();
  document.querySelectorAll('body *').forEach(el => {
    for (const n of el.childNodes) if (n.nodeType === 3 && n.textContent.trim()) {
      const r = el.getBoundingClientRect(); if (r.width === 0 || r.height === 0) break;
      const px = parseFloat(getComputedStyle(el).fontSize);
      if (px < 12) bad.add(el.tagName.toLowerCase() + '.' + (el.getAttribute('class') || '') + ' ' + px.toFixed(1));
      break;
    }
  });
  return [...bad];
};
// in the page: go to #<hash> and wait for the page to route it
const GO = `window.__go = h => new Promise(r => { const t = setTimeout(r, 60);
  if (location.hash === h) { clearTimeout(t); r(); return; }
  window.addEventListener('hashchange', () => { clearTimeout(t); setTimeout(r, 0); }, { once: true }); location.hash = h; });`;
async function checkRequirements() {
  const PAGE = url('requirements.html');
  const THEMES = ['dark', 'light'];
  for (const theme of THEMES) {
    for (const [w, h] of SIZES) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h } });
      await ctx.addInitScript(([k, t]) => { try { localStorage.setItem(k, t); } catch (e) { /* none */ } }, [KEY, theme]);
      const page = await ctx.newPage();
      const errors = [], urls = [];
      page.on('pageerror', e => errors.push('pageerror: ' + e.message));
      page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
      page.on('request', r => { const u = r.url().split('?')[0].split('#')[0]; if (u !== PAGE && !u.startsWith(ASSETS)) urls.push(r.url()); });
      await page.goto(PAGE);
      await page.waitForTimeout(400);
      const tag = `${theme}-${w}x${h}`;
      // the overview tab (2026-12-20): the first and default view; one tile per functional area and the no-area tile;
      // the totals sum to the strip's subrequirements; a tile opens the forward tree at its area
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}.png`) });
      const ov = await page.evaluate(() => {
        const o = {}, R = window.REQ, ovw = document.getElementById('ovw');
        o.view = window.VIEWS_REQ.view();
        o.shown = !ovw.hidden && document.getElementById('fig').hidden && document.getElementById('back').hidden &&
          document.getElementById('view-ovw').classList.contains('on');
        o.sH = document.documentElement.scrollHeight; o.sW = document.documentElement.scrollWidth;
        const tiles = [...document.querySelectorAll('#ovw .ot')];
        o.tiles = tiles.map(t => t.dataset.ov);
        o.areas = R.areas.slice();
        const rows = [...document.querySelectorAll('#ovw .otab tr.orow')];
        o.rows = rows.map(r => r.dataset.ov);
        o.sum = rows.reduce((a, r) => a + parseInt(r.querySelector('.orc').textContent, 10), 0);
        o.noTotal = tiles.filter(t => t.querySelector('.ott')).length;
        o.short = tiles.map(t => t.querySelector('.otn').textContent);
        o.rowOk = rows.filter(r => { const d = R.ovw.tiles.find(x => x.id === r.dataset.ov); return !d || parseInt(r.querySelector('.orc').textContent, 10) !== d.total.length; }).map(r => r.dataset.ov);
        const mx = Math.max(...R.ovw.tiles.map(x => x.total.length)), bw = rows.map(r => { const b = r.querySelector('.orb .obt'); return r.querySelector('.orb i').getBoundingClientRect().width / b.getBoundingClientRect().width; });
        o.scaleBad = rows.filter((r, i) => Math.abs(bw[i] - R.ovw.tiles.find(x => x.id === r.dataset.ov).total.length / mx) > 0.01).map(r => r.dataset.ov);
        o.tileBg = getComputedStyle(tiles[0]).backgroundColor; o.boxBg = getComputedStyle(document.querySelector('#ovw .ovbg .nd .bx')).fill;
        o.frameBg = getComputedStyle(document.querySelector('#ovw .odia')).backgroundColor;
        o.strip = parseInt(document.querySelector('#stage-sub .cv').textContent, 10);
        o.leaves = R.stages.sub.length;
        // each count of a tile is the length of its list (traceability.py by_area); each stage list within the strip's
        o.counts = tiles.filter(t => {
          const d = R.ovw.tiles.find(x => x.id === t.dataset.ov), n = [...t.querySelectorAll('.obn')].map(x => parseInt(x.textContent, 10));
          const lists = [d.allocated, d.specified, d.implemented, d.verified];
          const inStrip = ['allocated', 'specified', 'implemented', 'verified'].every((s, i) => lists[i].every(r => R.stages[s].indexOf(r) >= 0));
          return n.length !== 4 || n.some((v, i) => v !== lists[i].length) || !inStrip || d.total.some(r => R.stages.sub.indexOf(r) < 0);
        }).map(t => t.dataset.ov);
        o.empty = tiles.map(t => [...t.querySelectorAll('.obt')].filter((b, i) => parseInt(t.querySelectorAll('.obn')[i].textContent, 10) === 0 && !b.classList.contains('zero')).length).reduce((a, b) => a + b, 0);
        o.over = tiles.filter(t => t.scrollHeight > t.clientHeight + 1 || t.scrollWidth > t.clientWidth + 1).map(t => t.dataset.ov);
        const box = ovw.getBoundingClientRect(), rs = tiles.map(t => t.getBoundingClientRect());
        o.out = tiles.filter((t, i) => rs[i].left < box.left - 1 || rs[i].right > box.right + 1 || rs[i].top < box.top - 1 || rs[i].bottom > box.bottom + 1).map(t => t.dataset.ov);
        o.overlap = [];
        rs.forEach((a, i) => rs.slice(i + 1).forEach((b, j) => { if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) o.overlap.push(o.tiles[i] + '/' + o.tiles[i + 1 + j]); }));
        const svg = ovw.querySelector('svg.ovbg'), k = svg.getScreenCTM().a;
        o.svgMin = Math.min(...[...svg.querySelectorAll('text')].map(t => parseFloat(getComputedStyle(t).fontSize) * k));
        o.nodes = svg.querySelectorAll('.nd').length;
        return o;
      });
      ov.small = await page.evaluate(SMALL);
      out.push(`  overview: default ${ov.view}, ${ov.tiles.length} tiles for ${ov.areas.length} areas (none included: ${ov.tiles.includes('none')}), ` +
        `sum of totals ${ov.sum}, strip ${ov.strip}, leaves ${ov.leaves}; ${ov.nodes} card blocks in the background, smallest text ${ov.svgMin.toFixed(1)} px; page ${ov.sW}x${ov.sH}`);
      if (ov.view !== 'ovw' || !ov.shown) fail(`${tag} overview is not the default view (${ov.view})`);
      if (ov.tiles.length !== ov.areas.length || ov.areas.some(a => !ov.tiles.includes(a)) || !ov.tiles.includes('none')) fail(`${tag} overview tiles ${ov.tiles.join(' ')} for areas ${ov.areas.join(' ')}`);
      if (ov.sum !== ov.strip || ov.sum !== ov.leaves) fail(`${tag} overview: sum of totals ${ov.sum}, strip ${ov.strip}, leaves ${ov.leaves}`);
      if (ov.rows.length !== ov.tiles.length || ov.rows.some((r, i) => r !== ov.tiles[i])) fail(`${tag} overview table rows ${ov.rows.join(' ')} for tiles ${ov.tiles.join(' ')}`);
      if (ov.noTotal) fail(`${tag} overview: ${ov.noTotal} tiles still carry a total`);
      if (ov.rowOk.length) fail(`${tag} overview table: number differs from the area's subrequirements in ${ov.rowOk.join(' ')}`);
      if (ov.scaleBad.length) fail(`${tag} overview table: bars not on one scale in ${ov.scaleBad.join(' ')}`);
      if (ov.tileBg === ov.boxBg) fail(`${tag} overview: tile fill ${ov.tileBg} is the card's ${ov.boxBg}`);
      out.push(`  overview table: ${ov.rows.length} rows for ${ov.tiles.length} tiles; tile names ${ov.short.join(' | ')}; tile fill ${ov.tileBg}, card block ${ov.boxBg}`);
      if (ov.counts.length) fail(`${tag} overview: counts differ from their lists in ${ov.counts.join(' ')}`);
      if (ov.empty) fail(`${tag} overview: ${ov.empty} empty stages not drawn as an empty track`);
      if (ov.over.length) fail(`${tag} overview: tile content cut in ${ov.over.join(' ')}`);
      if (ov.out.length) fail(`${tag} overview: tiles outside the view ${ov.out.join(' ')}`);
      if (ov.overlap.length) fail(`${tag} overview: tiles overlap ${ov.overlap.join(' ')}`);
      if (ov.svgMin < 11.95) fail(`${tag} overview: background text ${ov.svgMin.toFixed(1)} px`);
      if (ov.sW > w || ov.sH > h) fail(`${tag} overview: page ${ov.sW}x${ov.sH}`);
      if (ov.small.length) fail(`${tag} overview: text under 12 px: ${ov.small.join('; ')}`);
      // row hover lights its tile (and the tile its row); a row click does what the tile click does
      await page.hover(`.orow[data-ov="${C.area}"]`); await page.waitForTimeout(80);
      const rowHot = await page.evaluate(area => ({ tile: document.getElementById('ov-' + area).classList.contains('hot'),
        others: document.querySelectorAll('#ovw .ot.hot').length, bg: document.querySelectorAll('#ovw .ovbg .hl').length }), C.area);
      if (!rowHot.tile || rowHot.others !== 1 || !rowHot.bg) fail(`${tag} overview row hover: tile lit ${rowHot.tile}, ${rowHot.others} tiles lit, ${rowHot.bg} background items`);
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-overview-rowhover.png`) });
      await page.hover('#ov-management'); await page.waitForTimeout(80);
      const tileRow = await page.evaluate(() => document.querySelector('.orow[data-ov="management"]').classList.contains('hot') && document.querySelectorAll('#ovw .orow.hot').length === 1);
      if (!tileRow) fail(`${tag} overview tile hover: its table row not lit`);
      await page.click(`.orow[data-ov="${C.area}"]`); await page.waitForTimeout(150);
      const rowClick = await page.evaluate(() => window.VIEWS_REQ.view() + ' ' + window.VIEWS_REQ.current());
      if (rowClick !== 'fwd ' + C.area) fail(`${tag} overview row click: ${rowClick}`);
      await page.click('#view-ovw'); await page.waitForTimeout(100);
      await page.hover('#ov-' + C.area);
      await page.waitForTimeout(80);
      const ovTip = await page.evaluate(() => ({ tip: !document.getElementById('tip').hidden && /Clock/.test(document.getElementById('tip').textContent),
        hl: document.querySelectorAll('#ovw .ovbg .hl').length }));
      if (!ovTip.tip || !ovTip.hl) fail(`${tag} overview hover: card ${ovTip.tip}, ${ovTip.hl} background items lit`);
      const ovTipSmall = await page.evaluate(SMALL);
      if (ovTipSmall.length) fail(`${tag} overview hover card: text under 12 px: ${ovTipSmall.join('; ')}`);
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-overview-hover.png`) });
      const opened = [];
      for (const a of ov.tiles) {
        await page.click(`#ov-${a}`); await page.waitForTimeout(150);
        const r = await page.evaluate(id => ({ view: window.VIEWS_REQ.view(), cur: window.VIEWS_REQ.current(), fig: !document.getElementById('fig').hidden,
          sel: !!document.querySelector(`#fig section.ar[id="${id}"].sel`), lit: document.querySelectorAll('#fig .m.lit').length,
          sub: parseInt(([...document.querySelectorAll('#panel .pdl dt')].find(d => d.textContent === 'Subrequirements') || { nextElementSibling: { textContent: '-1' } }).nextElementSibling.textContent, 10),
          total: window.REQ.ovw.tiles.find(t => t.id === id).total.length }), a);
        if (r.view !== 'fwd' || r.cur !== a || !r.fig || !r.sel || !r.lit || r.sub !== r.total) opened.push(`${a}: ${JSON.stringify(r)}`);
        if (a === C.area) await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-overview-open.png`) });
        await page.click('#view-ovw'); await page.waitForTimeout(100);
      }
      out.push(`  overview tiles that open the forward tree at their area: ${ov.tiles.length - opened.length} of ${ov.tiles.length}`);
      if (opened.length) fail(`${tag} overview click: ${opened.join('; ')}`);
      await page.mouse.move(2, 2);
      // the forward view, as before the overview
      await page.click('#view-fwd'); await page.waitForTimeout(300);
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-fwd.png`) });
      const m = await page.evaluate(() => {
        const o = {};
        o.theme = document.documentElement.getAttribute('data-theme');
        o.scrollW = document.documentElement.scrollWidth; o.innerW = window.innerWidth;
        o.scrollH = document.documentElement.scrollHeight; o.innerH = window.innerHeight;
        o.s = getComputedStyle(document.getElementById('fig')).getPropertyValue('--s');
        o.marks = document.querySelectorAll('#fig .m').length;
        o.tiles = document.querySelectorAll('#fig .st').length;
        o.over = [...document.querySelectorAll('#fig .marks')].filter(x => x.scrollHeight > x.clientHeight + 1 || x.scrollWidth > x.clientWidth + 1).map(x => x.parentElement.id);
        o.bad = [...new Set([...document.querySelectorAll('a[href^="#"]')].map(a => decodeURIComponent(a.getAttribute('href').slice(1))).filter(id => id && !document.getElementById(id)))];
        o.words = document.body.innerText.split(/\s+/).filter(Boolean).length;
        o.clipped = [...document.querySelectorAll('#fig .sth a.sid')].filter(i => i.scrollWidth > i.parentElement.clientWidth).map(i => i.textContent);
        o.strip = [...document.querySelectorAll('.funnel .cn, .funnel .fin')].filter(x => x.scrollWidth > x.clientWidth + 1).map(x => x.textContent);
        return o;
      });
      m.small = await page.evaluate(SMALL);
      const line = `${tag}: theme ${m.theme}, words ${m.words}, mark ${m.s}, ${m.marks} marks in ${m.tiles} tiles, ` +
        `page ${m.scrollW}x${m.scrollH} in ${m.innerW}x${m.innerH}, errors ${errors.length}, URLs ${urls.length}`;
      out.push(line);
      if (m.theme !== theme) fail(`${tag} theme is ${m.theme}`);
      if (m.scrollW > m.innerW) fail(`${tag} horizontal overflow ${m.scrollW - m.innerW}px`);
      if (m.scrollH > m.innerH) fail(`${tag} scrolls vertically ${m.scrollH - m.innerH}px`);
      if (m.over.length) fail(`${tag} marks overflow tiles ${m.over.join(' ')}`);
      if (m.bad.length) fail(`${tag} unresolved anchors ${m.bad.slice(0, 20).join(' ')}`);
      if (m.strip.length) fail(`${tag} strip labels clipped: ${m.strip.join(' | ')}`);
      if (m.clipped.length) fail(`${tag} identifiers clipped in their tile: ${m.clipped.join(' ')}`);
      const cut = await page.evaluate(() => [...document.querySelectorAll('#fig .arn')].filter(n => n.scrollHeight > n.clientHeight + 1 || n.scrollWidth > n.clientWidth + 1).map(n => n.textContent));
      if (cut.length) fail(`${tag} area titles cut: ${cut.join(' | ')}`);
      const par = await page.evaluate(() => ({ marks: document.querySelectorAll('#parm .pm').length, n: window.REQ.params.length,
        ok: window.REQ.params.every(id => document.getElementById(id) && window.REQ.items[id].k === 'param') }));
      out.push(`  parameters: ${par.marks} marks, ${par.n} identifiers, each an anchor: ${par.ok}`);
      if (par.marks !== par.n || !par.ok) fail(`${tag} parameter anchors ${JSON.stringify(par)}`);
      if (m.small.length) fail(`${tag} text under 12 px: ${m.small.join('; ')}`);

      // views of the interactions, screenshot in every theme and size
      await page.hover('#' + C.requirement_stated + ' .sth');
      await page.waitForTimeout(80);
      if (await page.evaluate(() => document.getElementById('tip').hidden)) fail(`${tag} no card on a stated requirement`);
      const tipSmall = await page.evaluate(SMALL);
      if (tipSmall.length) fail(`${tag} hover card: text under 12 px: ${tipSmall.join('; ')}`);
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-hover.png`) });
      await page.hover(`#fig [id="${C.requirement_hover}"]`);
      await page.waitForTimeout(80);
      if (await page.evaluate(() => document.getElementById('tip').hidden)) fail(`${tag} no card on a subrequirement`);
      await page.mouse.move(2, 2);
      const areasBefore = await page.evaluate(() => [...document.querySelectorAll('#fig .ar')].map(a => [a.id, a.offsetTop, a.offsetLeft]));
      await page.click(`#fig .st[id="${C.requirement_open}"] .sth`);
      await page.waitForTimeout(250);
      await page.mouse.move(2, 2);
      const areasAfter = await page.evaluate(() => [...document.querySelectorAll('#fig .ar')].map(a => [a.id, a.offsetTop, a.offsetLeft]));
      const moved = areasBefore.filter((a, i) => a[0] !== areasAfter[i][0] || Math.abs(a[1] - areasAfter[i][1]) > 1 || areasAfter[i][2] > a[2] + 1);
      out.push(`  panel open: ${moved.length} areas moved out of their place`);
      if (moved.length) fail(`${tag} areas moved when the panel opened: ${moved.map(a => a[0]).join(' ')}`);
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-open.png`) });
      const after = await page.evaluate(() => ({ cur: window.VIEWS_REQ.current(), sH: document.documentElement.scrollHeight, sW: document.documentElement.scrollWidth,
        over: [...document.querySelectorAll('#fig .marks')].filter(x => x.scrollHeight > x.clientHeight + 1).length }));
      if (after.cur !== C.requirement_open) fail(`${tag} click on a tile opened ${after.cur}`);
      if (after.sH > h || after.sW > w || after.over) fail(`${tag} with the panel open: page ${after.sW}x${after.sH}, ${after.over} tiles overflow`);
      const clipOpen = await page.evaluate(() => [...document.querySelectorAll('#fig .sth a.sid')].filter(i => i.scrollWidth > i.parentElement.clientWidth).map(i => i.textContent)
        .concat([...document.querySelectorAll('#fig .arn')].filter(n => n.scrollHeight > n.clientHeight + 1 || n.scrollWidth > n.clientWidth + 1).map(n => n.textContent)));
      if (clipOpen.length) fail(`${tag} with the panel open, labels cut: ${clipOpen.join(' | ')}`);
      const openSmall = await page.evaluate(SMALL);
      if (openSmall.length) fail(`${tag} panel open: text under 12 px: ${openSmall.join('; ')}`);
      await page.goto(PAGE + '#' + C.module); await page.waitForTimeout(250);
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-element.png`) });
      await page.keyboard.press('Escape');
      // a stage of the strip by a click: the lens on the tree and the list it counts
      await page.click('#stage-allocated .cv'); await page.waitForTimeout(150);
      const lensA = await page.evaluate(() => ({ lens: window.VIEWS_REQ.lens(), cur: window.VIEWS_REQ.current(), hit: document.querySelectorAll('#fig .m.hit').length }));
      out.push(`  stage allocated by a click: lens ${lensA.lens}, list ${lensA.cur}, ${lensA.hit} marks lit`);
      if (lensA.lens !== 'allocated' || lensA.cur !== 'allocated') fail(`${tag} stage allocated: lens ${lensA.lens}, list ${lensA.cur}`);
      await page.mouse.move(2, 2);
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-lens-allocated.png`) });
      await page.keyboard.press('Escape');
      // the second view: backward traceability and the VCRM
      await page.click('#view-back'); await page.waitForTimeout(250);
      const bv = await page.evaluate(() => ({ back: !document.getElementById('back').hidden, fig: document.getElementById('fig').hidden,
        rows: document.querySelectorAll('#back .btab tbody tr').length, vm: [...document.querySelectorAll('#back a.vq')].reduce((n, a) => n + parseInt(a.textContent, 10), 0),
        sH: document.documentElement.scrollHeight, sW: document.documentElement.scrollWidth,
        inner: (b => [b.scrollWidth > b.clientWidth + 1, b.scrollHeight > b.clientHeight + 1])(document.getElementById('back')),
        tabOver: [...document.querySelectorAll('#back table')].filter(t => t.getBoundingClientRect().width > t.parentElement.clientWidth + 1).length }));
      bv.small = await page.evaluate(SMALL);
      out.push(`  backward view: ${bv.rows} kinds of item, ${bv.vm} module requirements in the VCRM; page ${bv.sW}x${bv.sH}; view scrolls x ${bv.inner[0]}, y ${bv.inner[1]}`);
      if (!bv.back || !bv.fig || bv.rows !== 6 || !bv.vm) fail(`${tag} backward view ${JSON.stringify(bv)}`);
      if (bv.tabOver) fail(`${tag} backward view: ${bv.tabOver} table(s) wider than their section`);
      if (bv.sH > h || bv.sW > w || bv.inner[0]) fail(`${tag} backward view overflows: page ${bv.sW}x${bv.sH}, view scrolls x ${bv.inner[0]}`);
      if (bv.small.length) fail(`${tag} backward view: text under 12 px: ${bv.small.join('; ')}`);
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-back.png`) });
      // WI-062 r1: a VCRM cell is a count that opens its module requirements (the glyphs removed)
      await page.click('#back a.vq'); await page.waitForTimeout(200);
      const vcur = await page.evaluate(() => ({ cur: window.VIEWS_REQ.current(), n: parseInt(document.querySelector('#back a.vq').textContent, 10),
        items: document.querySelectorAll('#panel .chips a.id.k-mreq').length,
        inner: (b => b.scrollWidth > b.clientWidth + 1)(document.getElementById('back')) }));
      if (!/^vcrm-/.test(vcur.cur || '') || vcur.n !== vcur.items) fail(`${tag} click on a VCRM count: ${JSON.stringify(vcur)}`);
      await page.hover('#panel .chips a.id.k-mreq'); await page.waitForTimeout(80);
      if (await page.evaluate(() => document.getElementById('tip').hidden)) fail(`${tag} no card on a module requirement of a VCRM list`);
      if (vcur.inner) fail(`${tag} backward view with the panel open scrolls sideways`);
      await page.mouse.move(2, 2);
      await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-back-open.png`) });
      const vc = await page.evaluate(() => ({ heads: [...document.querySelectorAll('#back .vxtab thead th .num')].map(n => parseInt(n.textContent, 10)),
        col: [...document.querySelectorAll('#back .vxtab tbody tr')].map(r => r.querySelector('th.lv') ? r.querySelector('th.lv').textContent : ''),
        nr: parseInt([...document.querySelectorAll('#back .vxtab thead th')].filter(t => /not stated/.test(t.textContent))[0].querySelector('.num').textContent, 10),
        sys: parseInt(document.querySelector('#vcrm-system').textContent, 10),
        swv: [...document.querySelectorAll('#back .vxtab tbody tr')].filter(r => /SW unit/.test(r.textContent)).map(r => [...r.querySelectorAll('td.vc')].every(c => c.textContent.trim() === '0')),
        nums: [...document.querySelectorAll('#back a.vq')].every(a => /^\d+$/.test(a.textContent) && !!document.getElementById(a.hash.slice(1))) }));
      out.push(`  VCRM: header totals ${vc.heads.join(' ')}, system ${vc.sys}, SWV row ${JSON.stringify(vc.swv)}, each count a link to its list ${vc.nums}`);
      if (vc.nr < vc.sys || vc.swv.length !== 1 || !vc.swv[0] || !vc.nums) fail(`${tag} VCRM ${JSON.stringify(vc)}`);
      await page.click('#view-fwd'); await page.waitForTimeout(150);
      // derived: a secondary count under specified, no lens on the tree
      await page.click('#stage-derived'); await page.waitForTimeout(150);
      const dl = await page.evaluate(() => ({ lens: window.VIEWS_REQ.lens(), cur: window.VIEWS_REQ.current(), dim: getComputedStyle(document.querySelector('#fig .m')).opacity, chev: !!document.querySelector('.funnel .fs.der') }));
      if (dl.lens || dl.chev || +dl.dim < 0.7) fail(`${tag} derived: ${JSON.stringify(dl)}`);
      await page.keyboard.press('Escape');

      if (theme === 'light' && w === 1440) {
        await page.goto(PAGE + '#view-fwd'); await page.waitForTimeout(300);
        // every hover target shows a card
        const targets = await page.evaluate(() => [...document.querySelectorAll('#fig .m, #fig .sth, #fig .arh')].map(e => e.dataset.id));
        let noCard = [];
        for (const id of targets) {
          const sel = `#fig [data-id="${id}"].m, #fig .sth[data-id="${id}"], #fig .arh[data-id="${id}"]`;
          await page.hover(sel);
          const ok = await page.evaluate(() => !document.getElementById('tip').hidden && document.getElementById('tip').textContent.length > 5);
          if (!ok) noCard.push(id);
        }
        await page.click('#view-back'); await page.waitForTimeout(200);
        const vms = [];   // WI-062 r1: no VCRM glyphs; module requirements hover in the lists
        for (const id of vms) {
          await page.hover(`#back .vm[data-id="${id}"]`);
          const ok = await page.evaluate(() => !document.getElementById('tip').hidden && document.getElementById('tip').textContent.length > 5);
          if (!ok) noCard.push(id);
        }
        out.push(`  hover: ${targets.length + vms.length} targets, ${targets.length + vms.length - noCard.length} cards`);
        if (noCard.length) fail(`no card for ${noCard.slice(0, 20).join(' ')}`);
        await page.mouse.move(2, 2);
        // every item opens by #<id>; every in-page link of its panel resolves to an item
        await page.evaluate(GO);
        const res = await page.evaluate(async () => {
          const ids = Object.keys(window.REQ.items), bad = [], badLinks = new Set(); let links = 0;
          for (const id of ids) {
            await window.__go('#' + encodeURIComponent(id));
            const p = document.getElementById('panel');
            if (p.hidden || window.VIEWS_REQ.current() !== id || !p.querySelector('.pid')) bad.push(id);
            p.querySelectorAll('a[href^="#"]').forEach(a => { links++; const t = decodeURIComponent(a.getAttribute('href').slice(1)); if (!window.REQ.items[t] || !document.getElementById(t)) badLinks.add(t); });
          }
          return { n: ids.length, bad, links, badLinks: [...badLinks] };
        });
        out.push(`  open in place: ${res.n} items, ${res.n - res.bad.length} opened; ${res.links} in-page links in panels, ${res.badLinks.length} unresolved`);
        if (res.bad.length) fail(`items that do not open: ${res.bad.slice(0, 20).join(' ')}`);
        if (res.badLinks.length) fail(`panel links without an item: ${res.badLinks.slice(0, 20).join(' ')}`);
        // every count of the strip and of the backward table opens a list of as many items as it shows
        const lists = await page.evaluate(async () => {
          const links = [...document.querySelectorAll('.funnel a[href^="#stage-"], #back a.bn, #back a.vn')], bad = [];
          for (const a of links) {
            const n = parseInt((a.querySelector('.num, .cv') || a).textContent, 10);
            await window.__go(a.getAttribute('href'));
            const p = document.getElementById('panel'), shown = p.querySelector('.pid .num');
            const items = p.querySelectorAll('.pbody .chips > a.id, .pbody .chips > .pid0').length;
            const k = a.getAttribute('href').slice(1);
            const listed = k.startsWith('stage-pl') || k.startsWith('stage-ps') || k.startsWith('stage-rfsoc') || k.startsWith('stage-outside')
              ? items - p.querySelectorAll('.pbody > section.ps:first-of-type .chips > a.id').length : items;
            if (p.hidden || !shown || parseInt(shown.textContent, 10) !== n || listed !== n) bad.push(`${k}: count ${n}, panel ${shown && shown.textContent}, listed ${listed}`);
          }
          return { n: links.length, bad };
        });
        out.push(`  counts that open their list: ${lists.n}, ${lists.n - lists.bad.length} with as many items as the count`);
        if (lists.bad.length) fail('counts and lists differ: ' + lists.bad.join('; '));
        // follow links by real clicks: stated -> subrequirement -> test point -> requirement; issue; back; close
        await page.goto(PAGE + '#' + C.requirement_open);
        await page.waitForTimeout(200);
        const chain = [];
        for (const sel of ['#panel .tree a.id', '#panel .plist a.k-tp', '#panel .chips a.id', '#panel a.k-area']) {
          const a = await page.$(sel);
          if (!a) { chain.push(sel + ' missing'); continue; }
          await a.click(); await page.waitForTimeout(120);
          chain.push(await page.evaluate(() => window.VIEWS_REQ.current()));
        }
        await page.goto(PAGE + '#' + C.requirement_stated); await page.waitForTimeout(150);
        const iss = await page.$('#panel a.k-issue');
        if (iss) { await iss.click(); await page.waitForTimeout(120); chain.push(await page.evaluate(() => window.VIEWS_REQ.current())); }
        await page.click('#panel .pback'); await page.waitForTimeout(150);
        chain.push('back ' + await page.evaluate(() => window.VIEWS_REQ.current()));
        await page.click('#panel .pclose'); await page.waitForTimeout(150);
        chain.push('closed ' + await page.evaluate(() => document.getElementById('panel').hidden));
        await page.click('#stage-pl'); await page.waitForTimeout(120);
        chain.push('PL elements ' + await page.evaluate(() => document.querySelectorAll('#panel .pbody > section.ps:first-of-type .chips a.id').length));
        out.push('  clicks: ' + chain.join(' > '));
        if (chain.some(c => /missing|undefined|null$/.test(String(c)))) fail('click chain ' + chain.join(' > '));
        // the counts of the home page open on this page the list they count
        const hp = await ctx.newPage();
        await hp.goto(url('index.html')); await hp.waitForTimeout(200);
        const homeLinks = await hp.evaluate(() => [...document.querySelectorAll('.funnel a[href]')].map(a => [a.getAttribute('href'), parseInt((a.querySelector('.cv, .num') || a).textContent, 10)]));
        await hp.close();
        const homeBad = [];
        for (const [href, n] of homeLinks) {
          if (!href.startsWith('requirements.html#stage-')) { homeBad.push(`${href}: not a stage of the requirements page`); continue; }
          await page.goto(url(href)); await page.waitForTimeout(120);
          const shown = await page.evaluate(() => { const s = document.querySelector('#panel .pid .num'); return document.getElementById('panel').hidden || !s ? null : parseInt(s.textContent, 10); });
          if (shown !== n) homeBad.push(`${href}: home ${n}, list ${shown}`);
        }
        out.push(`  home counts: ${homeLinks.length} links, ${homeLinks.length - homeBad.length} open a list of the same count`);
        if (homeBad.length) fail('home counts: ' + homeBad.join('; '));
      }
      if (theme === 'dark' && w === 1440) {
        await page.goto(PAGE + '?stale');
        await page.waitForTimeout(300);
        await page.screenshot({ path: path.join(SHOTS, `requirements-${tag}-stale.png`) });
        const fit = await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight && !document.getElementById('stale').hidden);
        out.push('  with the moved-on banner, fits without scrolling: ' + fit);
        if (!fit) fail('banner view scrolls');
      }
      if (errors.length) fail(`${tag} ${errors.join(' | ')}`);
      if (urls.length) fail(`${tag} URLs ${urls.join(' ')}`);
      await ctx.close();
    }
  }
}

// ---------------------------------------------------------------------------- system explorer (round 4)
async function checkSystem() {
  const PAGE = url('system.html');
  const THEMES = ['dark', 'light'];
  async function open(theme, w, h, suffix = '') {
    const ctx = await browser.newContext({ viewport: { width: w, height: h } });
    await ctx.addInitScript(([k, t]) => { try { localStorage.setItem(k, t); } catch (e) { /* none */ } }, [KEY, theme]);
    const page = await ctx.newPage();
    const errors = [], urls = [];
    page.on('pageerror', e => errors.push('pageerror: ' + e.message));
    page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
    page.on('request', r => { const u = r.url().split('?')[0].split('#')[0]; if (u !== PAGE && !u.startsWith(ASSETS)) urls.push(r.url()); });
    await page.goto(PAGE + suffix);
    await page.waitForTimeout(500);
    page.l0first = await page.evaluate(() => !!(window.SYSUI.l0 && window.SYSUI.l0.on()));    // WI-050 A1.1
    if (!suffix.startsWith('#')) await page.evaluate(() => window.SYSUI.l0 && window.SYSUI.l0.hide());
    return { ctx, page, errors, urls };
  }
  const idle = async page => { await page.waitForTimeout(120); await page.waitForFunction(() => !window.SYSUI.busy(), null, { timeout: 8000 }); await page.waitForTimeout(150); };
  const cur = page => page.evaluate(() => window.SYSUI.cur());
  async function measure(page) {
    return page.evaluate(() => {
      const o = {};
      o.theme = document.documentElement.getAttribute('data-theme');
      o.scrollW = document.documentElement.scrollWidth; o.innerW = window.innerWidth;
      o.scrollH = document.documentElement.scrollHeight; o.innerH = window.innerHeight;
      o.words = document.body.innerText.split(/\s+/).filter(Boolean).length;
      const svg = document.getElementById('svg');
      o.svgText = [...svg.querySelectorAll('text')].length;
      // text outside its block
      o.outside = [];
      svg.querySelectorAll('.nd').forEach(g => {
        const r = g.querySelector('.bx').getBBox();
        g.querySelectorAll('text.t, text.s').forEach(t => {
          const b = t.getBBox();
          if (b.x < r.x - 1 || b.x + b.width > r.x + r.width + 1 || b.y < r.y - 1 || b.y + b.height > r.y + r.height + 1) o.outside.push(g.dataset.id + ':' + t.textContent);
        });
      });
      // smallest rendered text of the diagram, in screen pixels
      const k = svg.getBoundingClientRect().width / svg.viewBox.baseVal.width;
      o.minPx = Math.min(...[...svg.querySelectorAll('.nd text.t')].map(t => parseFloat(getComputedStyle(t).fontSize) * k));
      // iteration 2: every text of the diagram and of the page, in screen pixels (the look: nothing below 12 px)
      const sv = [...svg.querySelectorAll('text')].filter(t => t.getBBox().width > 0 && !t.closest('.thumb') && getComputedStyle(t).visibility !== 'hidden')
        .map(t => [parseFloat(getComputedStyle(t).fontSize) * k, t.textContent]);
      sv.sort((a, b) => a[0] - b[0]);
      o.minAll = sv.length ? sv[0] : [99, ''];
      o.small = [];
      document.querySelectorAll('body *').forEach(e => {
        if (e.closest('svg') && !e.closest('.seq')) return;
        for (const n of e.childNodes) {
          if (n.nodeType !== 3 || !n.textContent.trim()) continue;
          const r = e.getBoundingClientRect(); if (!r.width || !r.height) break;
          const px = parseFloat(getComputedStyle(e).fontSize) * (e.closest('.seq') ? 1 : 1);
          if (px < 11.95) o.small.push(e.tagName.toLowerCase() + '.' + (e.getAttribute('class') || '') + ' ' + px.toFixed(1) + ' "' + n.textContent.trim().slice(0, 20) + '"');
          break;
        }
      });
      return o;
    });
  }
  function report(tag, m, errors, urls) {
    log(`${tag}: theme ${m.theme}, page ${m.scrollW}x${m.scrollH} in ${m.innerW}x${m.innerH}, words ${m.words}, smallest block name ${m.minPx.toFixed(1)} px, errors ${errors.length}, URLs ${urls.length}`);
    if (m.theme !== tag.split('-')[0]) fail(`${tag}: theme ${m.theme}`);
    if (m.scrollW > m.innerW) fail(`${tag}: horizontal scroll ${m.scrollW} > ${m.innerW}`);
    if (m.scrollH > m.innerH) fail(`${tag}: the first view scrolls ${m.scrollH} > ${m.innerH}`);
    if (m.outside.length) fail(`${tag}: text outside its block: ${m.outside.join(', ')}`);
    small(tag, m);
  }
  function small(tag, m) {   // iteration 2: nothing below 12 px
    if (m.minAll[0] < 11.95) fail(`${tag}: diagram text ${m.minAll[0].toFixed(1)} px: "${m.minAll[1]}"`);
    if (m.small.length) fail(`${tag}: page text below 12 px: ${[...new Set(m.small)].slice(0, 6).join('; ')}`);
  }

  // ---------------------------------------------------------------- WI-050 A1.1: level 0, the operational concept
  async function checkLevel0(page, tag, theme, w, h) {
    if (!page.l0first) fail(`${tag} level 0: not the first view`);
    await page.evaluate(() => window.SYSUI.l0.show()); await page.waitForTimeout(200);
    const L = await page.evaluate(() => ({ actors: window.SYS.l0.actors.map(a => [a.id, a.name]), findings: window.SYS.l0.findings.length,
      links: Object.values(window.SYS.l0.goals).filter(g => g.link).map(g => [g.id, g.link]) }));
    const m0 = await measure(page);
    if (m0.scrollW > m0.innerW || m0.scrollH > m0.innerH) fail(`${tag} level 0: page scrolls ${m0.scrollW}x${m0.scrollH}`);
    small(`${tag} level 0`, m0);
    const shown = await page.evaluate(() => [...document.querySelectorAll('#l0ctx .l0act')].filter(b => b.getBoundingClientRect().width > 0)
      .map(b => [b.dataset.actor, b.querySelector('.l0an').textContent]));
    for (const [id, name] of L.actors) {
      const s = shown.find(x => x[0] === id);
      if (!s) fail(`${tag} level 0: actor ${id} not shown`);
      else if (s[1] !== name) fail(`${tag} level 0: actor ${id} shown as "${s[1]}", not "${name}"`);
      if (name === 'not stated') log(`  level 0: actor ${id} has no name (finding)`);
    }
    const cut = await page.evaluate(() => { const r = document.getElementById('l0').getBoundingClientRect();
      return [...document.querySelectorAll('#l0ctx .l0act, #l0ctx .l0soi')].filter(b => { const q = b.getBoundingClientRect(); return q.top < r.top - 1 || q.bottom > r.bottom + 1 || q.left < r.left - 1 || q.right > r.right + 1; }).length; });
    if (cut) fail(`${tag} level 0: ${cut} boxes outside the view`);
    await page.mouse.move(5, 5);
    await page.screenshot({ path: path.join(SHOTS, `system-${tag}-l0.png`) });
    const trees = [];
    for (const [id] of L.actors) {
      await page.click(`#l0ctx .l0act[data-actor="${id}"]`); await page.waitForTimeout(150);
      const t = await page.evaluate(a => {
        const tr = document.querySelector(`.l0tree[data-tree="${a}"]`);
        if (!tr || tr.hidden) return null;
        const r = tr.getBoundingClientRect(), cols = tr.querySelector('.l0cols');
        const gs = [...tr.querySelectorAll('.l0g')];
        const out = gs.filter(g => { const q = g.getBoundingClientRect(); return q.bottom > r.bottom + 1 || q.right > r.right + 1 || g.scrollWidth > g.clientWidth + 1; }).map(g => g.dataset.g || 'head');
        return { goals: gs.filter(g => g.dataset.g).length, out, over: tr.scrollHeight > tr.clientHeight + 1 || cols.scrollWidth > cols.clientWidth + 1,
          others: [...document.querySelectorAll('.l0tree')].filter(x => !x.hidden).length, ctx: !document.getElementById('l0ctx').hidden };
      }, id);
      if (!t) { fail(`${tag} level 0: actor ${id} does not open its goal tree`); continue; }
      if (!t.goals) fail(`${tag} level 0: the goal tree of ${id} is empty`);
      if (t.out.length || t.over) fail(`${tag} level 0: the goal tree of ${id} does not fit (${t.out.join(' ')})`);
      if (t.others !== 1 || t.ctx) fail(`${tag} level 0: ${t.others} trees shown, actors view ${t.ctx}`);
      const m = await measure(page);
      small(`${tag} level 0 ${id}`, m);
      if (m.scrollW > m.innerW || m.scrollH > m.innerH) fail(`${tag} level 0 ${id}: page scrolls`);
      // hover: the card of a goal
      const g1 = await page.evaluate(a => (document.querySelector(`.l0tree[data-tree="${a}"] .l0usr[data-g]`) || document.querySelector(`.l0tree[data-tree="${a}"] .l0g[data-g]`)).dataset.g, id);
      await page.hover(`.l0tree[data-tree="${id}"] .l0g[data-g="${g1}"] .l0gn`); await page.waitForTimeout(150);
      if (await page.evaluate(() => document.getElementById('tip').hidden)) fail(`${tag} level 0: no card on goal ${g1}`);
      trees.push(`${id} ${t.goals}`);
      if (id === L.actors[0][0]) await page.screenshot({ path: path.join(SHOTS, `system-${tag}-l0-open.png`) });
      await page.click(`.l0tree[data-tree="${id}"] .l0back`); await page.waitForTimeout(120);
      if (await page.evaluate(() => document.getElementById('l0ctx').hidden)) fail(`${tag} level 0: back does not close the tree of ${id}`);
    }
    // every link resolves (system.html plays it) or is listed (software.html, a later page)
    const lk = await page.evaluate(() => [...document.querySelectorAll('#l0 a.l0fl[href]')].map(a => [a.dataset.l0go, a.getAttribute('href')]));
    const plays = await page.evaluate(() => Object.fromEntries(window.SYS.scen.map(s => [s.id, 1])));
    const listed = [];
    for (const [id, href] of lk) {
      if (href === `system.html#${id}`) { if (!plays[id]) fail(`${tag} level 0: link ${href} does not resolve`); }
      else if (href === `software.html#${id}`) listed.push(href);
      else fail(`${tag} level 0: link ${href} unexpected`);
    }
    const missing = L.links.filter(([id]) => !lk.some(x => x[0] === id)).map(x => x[0]);
    if (missing.length) fail(`${tag} level 0: goals with a flow but no link: ${missing.join(' ')}`);
    log(`  level 0: first view ${page.l0first}, actors ${shown.length} of ${L.actors.length}, trees ${trees.join(', ')}, links ${lk.length} (to software.html, listed: ${listed.join(' ') || 'none'}), findings ${L.findings}, smallest text ${m0.minAll[0].toFixed(1)} px`);
    // in to level 1 by the + button
    await page.click('#zin'); await idle(page);
    if (await page.evaluate(() => window.SYSUI.l0.on()) || await cur(page) !== 'CONTEXT') fail(`${tag} level 0: + does not open level 1`);
    if (theme === 'light' && w === 1440) {           // once: a link plays its flow; wheel out of level 1 gives level 0
      const { ctx: c2, page: p2, errors: e2 } = await open(theme, w, h);
      await p2.evaluate(() => window.SYSUI.l0.show()); await p2.waitForTimeout(150);
      const [fid, fhref] = lk.find(x => x[1].startsWith('system.html#')) || [];
      if (fid) {
        const act = await p2.evaluate(f => document.querySelector(`a.l0fl[data-l0go="${f}"]`).closest('.l0tree').dataset.tree, fid);
        await p2.click(`#l0ctx .l0act[data-actor="${act}"]`); await p2.waitForTimeout(150);
        await p2.click(`.l0tree[data-tree="${act}"] a.l0fl[data-l0go="${fid}"]`); await idle(p2); await p2.waitForTimeout(300);
        const st = await p2.evaluate(() => ({ on: window.SYSUI.l0.on(), play: window.SYSUI.play(), cur: window.SYSUI.cur(), l2: window.SYS.meta.l2 }));
        if (st.on || !st.play || st.play.id !== fid || st.cur !== st.l2) fail(`level 0: link ${fhref} gave ${JSON.stringify(st)}`);
        log(`  level 0: link ${fhref} plays ${st.play && st.play.id} over ${st.cur}`);
      }
      await p2.evaluate(() => window.SYSUI.go('CONTEXT')); await idle(p2); await p2.waitForTimeout(700);
      const b = await p2.locator('#svg').boundingBox();
      await p2.mouse.move(b.x + 10, b.y + 10); await p2.mouse.wheel(0, 120); await p2.waitForTimeout(400);
      if (!await p2.evaluate(() => window.SYSUI.l0.on())) fail('level 0: wheel out of level 1 does not give level 0');
      await p2.waitForTimeout(700); await p2.mouse.wheel(0, -120); await idle(p2);
      if (await p2.evaluate(() => window.SYSUI.l0.on())) fail('level 0: wheel in on level 0 does not give level 1');
      if (e2.length) fail(`level 0: ${e2.join(' | ')}`);
      await c2.close();
    }
  }

  // ---------------------------------------------------------------- each theme and size: the four levels
  for (const theme of THEMES) {
    for (const [w, h] of SIZES) {
      const tag = `${theme}-${w}x${h}`;
      const { ctx, page, errors, urls } = await open(theme, w, h);
      report(tag, await measure(page), errors, urls);
      // decided fixes (iteration 2, system fixes): the flows list shows every flow without a cut, each on two lines
      {
        const fl = await page.evaluate(() => {
          const body = document.getElementById('r-scen').getBoundingClientRect();
          const bs = [...document.querySelectorAll('#r-scen .oslist button')].map(b => b.getBoundingClientRect());
          const last = bs[bs.length - 1];
          const one = [...document.querySelectorAll('#r-scen .osn')].every(n => n.getBoundingClientRect().height < 26);
          return { n: bs.length, cut: last.bottom > body.bottom + 1, one, id: ([...document.querySelectorAll('#r-scen .osn')].pop() || {}).textContent };
        });
        if (fl.cut) fail(`${tag}: the flows list is cut at ${fl.id}`);
        if (!fl.one) fail(`${tag}: a flow title takes more than one line`);
        log(`  flows list: ${fl.n} rows, last ${fl.id}, cut ${fl.cut}, titles on one line ${fl.one}`);
      }
      await checkLevel0(page, tag, theme, w, h);      // WI-050 A1.1
      await page.screenshot({ path: path.join(SHOTS, `system-${tag}-0-context.png`) });
      const CK = await page.evaluate(() => window.SYS.meta.checks);   // iteration 2: the ids of the checks come with the page
      const PARENT = await page.evaluate(() => Object.fromEntries(Object.entries(window.SYS.views).map(([k, v]) => [k, v.parent])));
      const chain = CK.chain;
      for (const [node, view, name] of chain) {
        await page.click(`.nd[data-id="${node}"]`);
        await idle(page);
        const c = await cur(page);
        if (c !== view) fail(`${tag}: click ${node} opened ${c}, not ${view}`);
        const m = await measure(page);
        if (m.outside.length) fail(`${tag} ${view}: text outside its block: ${m.outside.join(', ')}`);
        if (m.scrollW > m.innerW || m.scrollH > m.innerH) fail(`${tag} ${view}: page scrolls`);
        small(`${tag} ${view}`, m);
        if (view === CK.chain[1][1]) {     // the RFSoC level: boxes and buses only, until a block is hovered
          const vis = await page.evaluate(() => [...document.querySelectorAll('#svg .ed')].filter(e => getComputedStyle(e).display !== 'none' && !e.classList.contains('r-bus')).length);
          if (vis) fail(`${tag} ${view}: ${vis} lines drawn by default besides the buses`);
          await page.hover(`.nd[data-id="${C.module}"]`); await page.waitForTimeout(150);
          const lit = await page.evaluate(() => [...document.querySelectorAll('#svg .ed')].filter(e => getComputedStyle(e).display !== 'none' && !e.classList.contains('r-bus')).length);
          if (!lit) fail(`${tag} ${view}: no line drawn on hover of ${C.module}`);
          log(`  ${view}: lines besides buses: ${vis} by default, ${lit} on hover of ${C.module}`);
        }
        log(`  ${view}: smallest block name ${m.minPx.toFixed(1)} px, smallest text ${m.minAll[0].toFixed(1)} px`);
        await page.mouse.move(5, 5); await page.waitForTimeout(150);
        await page.screenshot({ path: path.join(SHOTS, `system-${tag}-${name}.png`) });
      }
      // out by the wheel, one level per notch, then in again by the wheel over the card
      const box = await page.locator('#svg').boundingBox();
      await page.mouse.move(box.x + 10, box.y + 10);
      const outs = []; for (let x = PARENT[chain[chain.length - 1][1]]; x; x = PARENT[x]) outs.push(x);
      for (const want of outs) {
        await page.mouse.wheel(0, 120); await idle(page); await page.waitForTimeout(700);
        const c = await cur(page);
        if (c !== want) fail(`${tag}: wheel out gave ${c}, not ${want}`);
      }
      const soi = await page.evaluate(() => window.SYS.meta.soi);
      const card = await page.locator(`.nd[data-id="${soi}"] .bx`).boundingBox();
      await page.mouse.move(card.x + card.width / 2, card.y + card.height / 2);
      await page.mouse.wheel(0, -120); await idle(page);
      if (await cur(page) !== soi) fail(`${tag}: wheel in over the card gave ${await cur(page)}`);
      if (errors.length) fail(`${tag}: ${errors.join(' | ')}`);
      if (urls.length) fail(`${tag}: URLs loaded: ${urls.join(' ')}`);
      // a scenario mid-way
      await page.click('#t-scen');
      await page.click(`.oslist button[data-play="${CK.shot}"]`);
      await idle(page); await page.waitForTimeout(400);
      await page.click('#p-play'); await page.waitForTimeout(400); await page.click('#p-play');
      await page.click('#p-next'); await page.click('#p-next'); await page.click('#p-next');
      await page.waitForTimeout(1300);
      await page.mouse.move(5, 5);
      {
        const sq = await page.evaluate(() => {
          const svg = document.querySelector('#seqwrap svg.seq'), W = svg.viewBox.baseVal.width;
          const names = [...svg.querySelectorAll('text.ll')].map(t => { const b = t.getBBox(); return b.x >= -0.5 && b.x + b.width <= W + 0.5; });
          const on = svg.querySelector('.srow.on text.full'), sh = svg.querySelector('.srow.on text.short');
          const full = on && getComputedStyle(on).display !== 'none' && on.getBBox().x >= -0.5 && on.getBBox().x + on.getBBox().width <= W + 0.5;
          const wrap = document.getElementById('seqwrap').getBoundingClientRect();
          const r = on && on.getBoundingClientRect();
          return { names: names.length, clipped: names.filter(x => !x).length, full: !!full, inView: !!r && r.left >= wrap.left - 1 && r.right <= wrap.right + 1, shortHidden: sh && getComputedStyle(sh).display === 'none' };
        });
        log(`  player: ${sq.names} lifeline names, ${sq.clipped} clipped; active message in full ${sq.full}, in view ${sq.inView}`);
        if (sq.clipped) fail(`${tag}: ${sq.clipped} lifeline names clipped`);
        if (!sq.full || !sq.inView) fail(`${tag}: the active message is not shown in full and in view`);
      }
      await page.screenshot({ path: path.join(SHOTS, `system-${tag}-4-scenario.png`) });
      if (errors.length) fail(`${tag} scenario: ${errors.join(' | ')}`);
      await ctx.close();
    }
  }

  // ---------------------------------------------------------------- once: every target
  {
    const tag = 'light-1440x900';
    const { ctx, page, errors, urls } = await open('light', 1440, 900);
    const CK = await page.evaluate(() => window.SYS.meta.checks);
    const V = await page.evaluate(() => Object.fromEntries(Object.entries(window.SYS.views).map(([k, v]) => [k, { level: v.level, parent: v.parent, zoom: v.nodes.filter(n => n.to).map(n => [n.id, n.to]) }])));
    // every block that opens a level, clicked
    let opened = 0, tried = 0;
    const reached = new Set(['CONTEXT']);
    async function reach(view) {   // go to a view by clicks from the context
      const path_ = []; for (let x = view; x; x = V[x].parent) path_.unshift(x);
      if (await cur(page) !== 'CONTEXT') { await page.evaluate(() => window.SYSUI.go('CONTEXT')); await idle(page); await page.waitForTimeout(250); }
      for (let i = 1; i < path_.length; i++) {
        const via = V[path_[i - 1]].zoom.find(([, to]) => to === path_[i]);
        await page.click(`.nd[data-id="${via[0]}"]`); await idle(page);
      }
    }
    for (const view of Object.keys(V).filter(v => V[v].level < 3)) {
      for (const [node, to] of V[view].zoom) {
        await reach(view);
        tried++;
        await page.click(`.nd[data-id="${node}"]`); await idle(page);
        const c = await cur(page);
        if (c === to) { opened++; reached.add(to); } else fail(`click ${node} in ${view} opened ${c}, not ${to}`);
      }
    }
    // level 3: a neighbour that is a thread element opens its own view
    const [nFrom, nTo] = CK.neighbour;
    await reach('L3:' + nFrom);
    await page.click(`.nd[data-id="${nTo}"]`); await idle(page); await page.waitForTimeout(300);
    if (await cur(page) !== 'L3:' + nTo) fail(`level 3: neighbour ${nTo} did not open its view`);
    const missing = Object.keys(V).filter(v => !reached.has(v));
    log(`zoom: ${opened} of ${tried} blocks opened their level by a click; views reached ${reached.size} of ${Object.keys(V).length}${missing.length ? ' (not reached: ' + missing.join(' ') + ')' : ''}`);
    if (missing.length) fail('views not reached by a click: ' + missing.join(' '));

    // hover and click every target of every view
    let hovers = 0, cards = 0, clicks = 0, panels = 0;
    for (const view of Object.keys(V)) {
      await page.evaluate(v => window.SYSUI.go(v), view); await idle(page); await page.waitForTimeout(250);
      const targets = await page.evaluate(() => {
        const t = [];
        document.querySelectorAll('#svg .nd').forEach(e => t.push(['.nd', e.dataset.id]));
        document.querySelectorAll('#svg .ed').forEach(e => t.push(['.ed', e.dataset.id]));
        document.querySelectorAll('#svg .pt').forEach(e => t.push(['.pt', e.dataset.id]));
        document.querySelectorAll('#svg .stub').forEach(e => t.push(['.stub', e.dataset.id]));
        document.querySelectorAll('#svg .grp').forEach(e => t.push(['.grp', e.dataset.id]));
        return t;
      });
      for (const [cls, id] of targets) {
        const r = await page.evaluate(([cls, id]) => {
          const e = document.querySelector(`#svg ${cls}[data-id="${CSS.escape(id)}"]`);
          const tip = document.getElementById('tip');
          tip.hidden = true;
          e.dispatchEvent(new MouseEvent('mouseenter', { clientX: 300, clientY: 300 }));
          const card = !tip.hidden && tip.textContent.trim().length > 0;
          e.dispatchEvent(new MouseEvent('mouseleave'));
          return { card };
        }, [cls, id]);
        hovers++; if (r.card) cards++; else fail(`${view}: hover ${cls} ${id}: no card`);
        const zoomer = cls === '.nd' && V[view].zoom.some(([n]) => n === id);
        if (zoomer) continue;    // clicking it opens a level: done above
        const p = await page.evaluate(([cls, id]) => {
          const e = document.querySelector(`#svg ${cls}[data-id="${CSS.escape(id)}"]`);
          (e.querySelector('.hit') || e.querySelector('.bx') || e).dispatchEvent(new MouseEvent('click', { bubbles: true }));
          const det = document.getElementById('r-det');
          return { shown: !det.hidden, text: det.textContent };
        }, [cls, id]);
        clicks++;
        if (p.shown && p.text.length > 10) panels++; else fail(`${view}: click ${cls} ${id}: no panel`);
      }
    }
    log(`hover: ${hovers} targets, ${cards} cards; click: ${clicks} targets, ${panels} panels (blocks that open a level counted above)`);

    // every item by #id; every in-page link of every panel
    const res = await page.evaluate(async () => {
      const ids = Object.keys(window.SYS.items);
      const bad = new Set(), ext = new Set(), extBad = new Set();
      let links = 0, opened = 0;
      for (const id of ids) {
        window.SYSUI.open(id);
        await new Promise(r => setTimeout(r, 0));
        await new Promise(r => { const t = () => window.SYSUI.busy() ? setTimeout(t, 50) : r(); t(); });
        await new Promise(r => setTimeout(r, 230));
        const det = document.getElementById('r-det');
        const scen = document.getElementById('r-scen');
        const it = window.SYS.items[id];
        const want = it.k === 'bundle' ? it.members : [id];   // a bundle has no identifier of its own: its panel lists its members
        if ((!det.hidden && want.every(x => det.textContent.includes(x))) || (!scen.hidden && scen.textContent.includes(id))) opened++;
        document.querySelectorAll('#rail a').forEach(a => {
          links++;
          const go = a.dataset.go, href = a.getAttribute('href') || '';
          if (go) { if (!window.SYS.items[go]) bad.add(go); }
          else if (href.startsWith('#')) { if (!window.SYS.items[decodeURIComponent(href.slice(1))]) bad.add(href); }
          else { ext.add(href); if (!/^(requirements\.html#[\w-]+|modules\/\w+\.html(#[\w.-]+)?|index\.html(#[\w-]+)?)$/.test(href)) extBad.add(href); }
        });
      }
      return { n: ids.length, opened, links, bad: [...bad], ext: [...ext], extBad: [...extBad] };
    });
    log(`open in place: ${res.n} items by #id, ${res.opened} shown; ${res.links} links in panels, ${res.bad.length} in-page unresolved, ${res.ext.length} distinct links to other pages, ${res.extBad.length} of an unknown form`);
    if (res.opened !== res.n) fail(`items not shown by #id: ${res.n - res.opened}`);
    if (res.bad.length) fail('unresolved in-page links: ' + res.bad.join(' '));
    if (res.extBad.length) fail('links of an unknown form: ' + res.extBad.join(' '));
    // links to the requirements page against the round-3 page 
    const v3 = url('requirements.html').replace('file://', '');
    if (fs.existsSync(v3)) {
      const m = fs.readFileSync(v3, 'utf8').match(/window\.REQ = (\{.*?\});<\/script>/s);
      const R = m ? JSON.parse(m[1]).items : {};
      const reqLinks = res.ext.filter(h => h.startsWith('requirements.html#')).map(h => h.split('#')[1]);
      const miss = reqLinks.filter(x => !R[x]);
      log(`links to requirements.html: ${reqLinks.length} identifiers; ${reqLinks.length - miss.length} open on requirements.html; ${miss.length} do not (${miss.join(' ')})`);
    }

    // every scenario, played to its end by the next button; each step lights the diagram
    await page.evaluate(() => window.SYSUI.go('CONTEXT')); await idle(page);
    const scen = await page.evaluate(() => window.SYS.scen.map(s => [s.id, s.steps.length]));
    let played = 0, steps = 0, dark = 0;
    for (const [id, n] of scen) {
      await page.click('#t-scen');
      if (await page.$('#osback')) await page.click('#osback');
      await page.click(`.oslist button[data-play="${id}"]`);
      await idle(page); await page.waitForTimeout(300);
      await page.click('#p-play');   // autoplay started on choosing: pause
      await page.click('#p-first');
      for (let i = 0; i < n; i++) {
        const st = await page.evaluate(() => ({ p: window.SYSUI.play(), lit: document.querySelectorAll('#svg .nd.on, #svg .pt.on').length, row: document.querySelectorAll('#seqwrap .srow.on').length }));
        steps++;
        if (st.p.i !== i) fail(`${id}: at step ${i + 1} the player shows ${st.p.i + 1}`);
        if (!st.lit || st.row !== 1) { dark++; fail(`${id} step ${i + 1}: lit blocks ${st.lit}, lit rows ${st.row}`); }
        if (i < n - 1) await page.click('#p-next');
      }
      const end = await page.evaluate(() => window.SYSUI.play());
      if (end.i === end.n - 1) played++; else fail(`${id}: ended at ${end.i + 1} of ${end.n}`);
    }
    log(`scenarios: ${played} of ${scen.length} played to their last step; ${steps} steps, ${steps - dark} lit the diagram`);
    // the play button runs on its own
    const nAuto = scen.find(([id]) => id === CK.auto)[1];
    await page.click('#osback'); await page.click(`.oslist button[data-play="${CK.auto}"]`); await idle(page);
    await page.waitForTimeout(1700 * nAuto + 800);
    const auto = await page.evaluate(() => window.SYSUI.play());
    log(`autoplay ${CK.auto}: reached step ${auto.i + 1} of ${auto.n}, running ${auto.running}`);
    if (auto.i !== auto.n - 1) fail(`autoplay did not reach the last step of ${CK.auto}`);
    // one hover card and one panel for the record, the scenario closed
    await page.click('#osback');
    await page.evaluate(v => window.SYSUI.go(v), CK.chain[1][1]); await idle(page);
    await page.hover(`.nd[data-id="${CK.hover}"]`); await page.waitForTimeout(200);
    await page.screenshot({ path: path.join(SHOTS, 'system-light-1440x900-hover.png') });
    {   // the hover card never covers a "module page" link: over the focus block of each module with a page
      await page.evaluate(m => window.SYSUI.go('L3:' + m), C.module); await idle(page);
      const fb = await page.locator('.nd.focusel .bx').boundingBox();
      let covered = 0, tries = 0;
      for (const [fx, fy] of [[.5, .5], [.5, .88], [.3, .9], [.7, .7], [.5, .3]]) {
        await page.mouse.move(fb.x + fb.width * fx, fb.y + fb.height * fy); await page.waitForTimeout(120);
        const o = await page.evaluate(() => {
          const t = document.getElementById('tip').getBoundingClientRect(), l = document.querySelector('a.modl').getBoundingClientRect();
          return !document.getElementById('tip').hidden && t.left < l.right && t.right > l.left && t.top < l.bottom && t.bottom > l.top;
        });
        tries++; if (o) covered++;
      }
      log(`hover card over the module page link: ${covered} of ${tries} positions`);
      if (covered) fail(`the hover card covers the module page link in ${covered} of ${tries} positions`);
      await page.mouse.move(5, 5);
    }
    await page.mouse.move(5, 5);
    await page.click(`#svg .ed[data-id="${CK.edge}"] .hit`, { force: true }).catch(async () => { await page.evaluate(e => window.SYSUI.open(e), CK.edge); });
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(SHOTS, 'system-light-1440x900-panel.png') });
    if (errors.length) fail(`${tag} once: ${errors.join(' | ')}`);
    if (urls.length) fail(`${tag} once: URLs loaded: ${urls.join(' ')}`);
    await ctx.close();
  }
  // ---------------------------------------------------------------- a link from another page; the moved-on banner
  {
    const { ctx, page, errors } = await open('dark', 1440, 900, '#' + C.module);
    await page.waitForTimeout(600);
    const c = await cur(page);
    if (c !== 'L3:' + C.module) fail(`#${C.module} opened ${c}`);
    await page.screenshot({ path: path.join(SHOTS, `system-dark-1440x900-hash-${C.module}.png`) });
    await ctx.close();
    const s = await open('dark', 1440, 900, '?stale');
    const m = await measure(s.page);
    const shown = await s.page.evaluate(() => !document.getElementById('stale').hidden);
    log(`moved-on banner: shown ${shown}; page ${m.scrollW}x${m.scrollH} in ${m.innerW}x${m.innerH}`);
    if (!shown) fail('banner not shown with ?stale');
    if (m.scrollH > m.innerH) fail('with the banner the first view scrolls');
    await s.page.screenshot({ path: path.join(SHOTS, 'system-dark-1440x900-stale.png') });
    if (errors.length || s.errors.length) fail('errors: ' + errors.concat(s.errors).join(' | '));
    await s.ctx.close();
  }
}

// ---------------------------------------------------------------------------- software page (WI-050 S2)
// Against <site>/data/software.json: every goal tile (summary goal, its children, theirs) and every procedure
// present, a goal with no flow marked "no procedure yet"; a tile opens the procedure view (S3) at #<procedure id>, for every
// procedure with a flow, and the back control and the browser back return to tab 1; tab 3 (driver index, S5): rows, "called by",
// every link target existing; the header release is the tag S5 reads; matrix labels are names (identifier on hover);
// the call matrix: one row per procedure of call_matrix with its name, one column per method, one mark per call,
// owner and non-owner cells as the data says; both tabs one screen (the matrix may scroll in its panel); no text
// under 12 px (hover cards included).
async function checkSoftware() {
  const rel = 'software.html';
  if (!fs.existsSync(path.join(OUT, rel))) { fail(`${rel} not found in ${OUT}`); return; }
  const D = JSON.parse(fs.readFileSync(path.join(OUT, 'data', 'software.json'), 'utf8'));
  const goal = [];   // [id, procedure?] down to the grandchildren of each summary goal
  for (const a of D.goal_tree) for (const sg of a.summary_goals) {
    goal.push([sg.id.v, sg.procedure]);
    for (const c of sg.children) { goal.push([c.id.v, c.procedure]); for (const g of c.children) goal.push([g.id.v, g.procedure]); }
  }
  const procs = Object.keys(D.procedures), rows = Object.keys(D.call_matrix);
  const methods = Object.keys(D.methods).concat(Object.keys(D.interface_methods));
  const ownerOf = m => (D.methods[m] && D.methods[m].owner_form === 'procedure identifier') ? D.methods[m].owner.v : null;
  for (const theme of ['light', 'dark']) {
    for (const [w, h] of SIZES) {
      const tag = `software ${theme} ${w}x${h}`;
      const ctx = await browser.newContext({ viewport: { width: w, height: h } });
      await ctx.addInitScript(([k, t]) => { try { localStorage.setItem(k, t); } catch (e) { /* none */ } }, [KEY, theme]);
      const page = await ctx.newPage();
      const errors = [], urls = [];
      page.on('pageerror', e => errors.push('pageerror: ' + e.message));
      page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
      page.on('request', r => { const u = r.url().split('?')[0]; if (u !== url(rel) && !u.startsWith(ASSETS)) urls.push(r.url()); });
      await page.goto(url(rel));
      await page.waitForTimeout(250);
      const fit = () => page.evaluate(() => {
        const g = document.querySelector('.swgoals'), p = document.querySelector('.swpane:not([hidden])');
        return { theme: document.documentElement.getAttribute('data-theme'), sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight,
          iw: innerWidth, ih: innerHeight, pane: p.id, paneOver: p.id === 'pane-proc' ? Math.max(p.scrollHeight - p.clientHeight, p.scrollWidth - p.clientWidth, g.scrollHeight - g.clientHeight, g.scrollWidth - g.clientWidth) : 0,
          pid: [...document.querySelectorAll('#pane-proc [data-pid]')].map(e => [e.dataset.pid, e.classList.contains('np'), e.textContent.includes('no procedure yet'), e.matches('a.swt, a.swgh, div.swt, div.swgh')]) };
      });
      // tab 1, the default
      let m = await fit();
      const s1 = await page.evaluate(SMALL);
      await page.screenshot({ path: path.join(SHOTS, `software-${theme}-${w}x${h}-procedures.png`) });
      if (m.theme !== theme) fail(`${tag}: theme is ${m.theme}`);
      if (m.pane !== 'pane-proc') fail(`${tag}: first tab is ${m.pane}`);
      if (m.sw > m.iw || m.sh > m.ih) fail(`${tag} procedures: page scrolls (${m.sw}x${m.sh} in ${m.iw}x${m.ih})`);
      if (m.paneOver > 1) fail(`${tag} procedures: tiles cut or scrolled by ${m.paneOver}px`);
      if (s1.length) fail(`${tag} procedures: text under 12 px: ${s1.join('; ')}`);
      await page.evaluate(() => document.querySelectorAll('#pane-proc .swg.fold').forEach(g => g.classList.remove('fold')));
      const seen = new Map(); m.pid.forEach(([id, np, txt, isTile]) => { const e = seen.get(id) || { np: true, txt: false, tile: false }; e.np = e.np && np; e.txt = e.txt || txt; e.tile = e.tile || isTile; seen.set(id, e); });
      const missGoal = goal.filter(([id]) => !seen.has(id)).map(([id]) => id);
      const missProc = procs.filter(id => !(seen.get(id) || {}).tile);
      const badMark = goal.filter(([id, pr]) => seen.has(id) && (pr ? seen.get(id).np : !(seen.get(id).np && (!seen.get(id).tile || seen.get(id).txt)))).map(([id]) => id);
      if (missGoal.length) fail(`${tag}: goal tiles missing: ${[...new Set(missGoal)].join(' ')}`);
      if (missProc.length) fail(`${tag}: procedures without a tile: ${missProc.join(' ')}`);
      if (badMark.length) fail(`${tag}: "no procedure yet" wrong on: ${[...new Set(badMark)].join(' ')}`);
      // hover card and tile click (once per theme at 1440)
      let tipSmall = [], pv = '';
      if (w === 1440) {
        await page.hover(`#pane-proc a.swt[data-pid="${procs[0]}"] > .swn`);
        await page.waitForTimeout(80);
        const tip = await page.evaluate(() => { const t = document.getElementById('tip'); return t.hidden ? '' : t.textContent; });
        tipSmall = await page.evaluate(SMALL);
        if (theme === 'dark') await page.screenshot({ path: path.join(SHOTS, `software-dark-1440x900-hover.png`) });
        if (!tip.includes(D.procedures[procs[0]].name.v)) fail(`${tag}: hover card of ${procs[0]} without its name`);
        if (tipSmall.length) fail(`${tag}: hover card: text under 12 px: ${tipSmall.join('; ')}`);
        // every procedure with a flow opens its view from its tile (at 1440); back by the control, then by the browser
        let k = 0;
        for (const id of procs) {
          if (!(D.procedures[id].steps || []).length) continue;
          await page.click(`#pane-proc a[data-pid="${id}"]:not(.swch) > .swn`);
          await page.waitForTimeout(40);
          pv = await page.evaluate(i => {
            const e = document.getElementById(i), vis = e && !e.hidden && e.offsetParent !== null;
            return { hash: location.hash, view: document.body.dataset.view, vis, h2: e ? (e.querySelector('h2') || {}).textContent : '', svg: e ? !!e.querySelector('svg.seq') : false,
              back: !!document.getElementById('pv-back') && document.getElementById('pv-back').offsetParent !== null, ow: document.documentElement.scrollWidth > innerWidth,
              others: [...document.querySelectorAll('#pane-pv section.swp')].filter(x => !x.hidden).length };
          }, id);
          if (pv.hash !== '#' + id || pv.view !== 'pv' || !pv.vis || pv.h2 !== D.procedures[id].name.v || !pv.svg || !pv.back || pv.others !== 1 || pv.ow)
            fail(`${tag}: procedure view of ${id}: ${JSON.stringify(pv)}`);
          if (id === C.procedure) {
            const sp = await page.evaluate(SMALL);
            if (sp.length) fail(`${tag}: procedure view ${C.procedure}: text under 12 px: ${sp.slice(0, 4).join('; ')}`);
            await page.screenshot({ path: path.join(SHOTS, `software-${theme}-1440x900-ops37.png`) });
          }
          if (k++ % 2 === 0) await page.click('#pv-back'); else await page.goBack();
          await page.waitForTimeout(40);
          const bk = await page.evaluate(() => document.querySelector('.swpane:not([hidden])').id);
          if (bk !== 'pane-proc') fail(`${tag}: from ${id} back reaches ${bk}`);
        }
        pv = `${k} procedure views`;
      }
      // tab 2
      await page.click('#tab-matrix');
      await page.waitForTimeout(120);
      m = await fit();
      const s2 = await page.evaluate(SMALL);
      await page.screenshot({ path: path.join(SHOTS, `software-${theme}-${w}x${h}-matrix.png`) });
      const mx = await page.evaluate(() => ({
        rows: [...document.querySelectorAll('#pane-matrix tbody tr')].map(tr => [tr.dataset.pid, tr.querySelector('th').textContent,
          [...tr.querySelectorAll('td.call')].map(td => td.dataset.mid), [...tr.querySelectorAll('td.own')].map(td => td.dataset.mid),
          [...tr.querySelectorAll('td.nonown')].map(td => td.dataset.mid)]),
        cols: [...document.querySelectorAll('#pane-matrix th.mh')].map(th => [th.dataset.mid, th.textContent]),
        ns: [...document.querySelectorAll('#pane-matrix td.ow.o-ns')].map(td => [td.dataset.mid, td.textContent]),
        nsb: document.querySelectorAll('#pane-matrix tr.meta td.nsb').length }));
      if (m.pane !== 'pane-matrix') fail(`${tag}: call matrix tab not reached (${m.pane})`);
      if (m.sw > m.iw || m.sh > m.ih) fail(`${tag} matrix: page scrolls (${m.sw}x${m.sh} in ${m.iw}x${m.ih})`);
      if (s2.length) fail(`${tag} matrix: text under 12 px: ${s2.join('; ')}`);
      const rowIds = mx.rows.map(r => r[0]);
      if (rowIds.join() !== rows.join()) fail(`${tag}: matrix rows ${rowIds.join(' ')} != call_matrix ${rows.join(' ')}`);
      const colIds = mx.cols.map(c => c[0]);
      if (colIds.slice().sort().join() !== methods.slice().sort().join()) fail(`${tag}: matrix columns differ from the methods of software.json`);
      if (mx.cols.some(([id, txt]) => id.split('.').slice(1).join('.') !== txt && id !== txt)) fail(`${tag}: a column label is not the method name without its identifier prefix`);
      const gh = await page.evaluate(() => [...document.querySelectorAll('#pane-matrix th.grp')].map(th => [th.textContent, th.title]));
      if (gh.some(([txt, id]) => /^[A-Z0-9]{6}$/.test(txt) || !id)) fail(`${tag}: a column group shows an identifier or lacks its hover: ${JSON.stringify(gh.filter(([txt]) => /^[A-Z0-9]{6}$/.test(txt)))}`);
      let badCells = [];
      for (const [pid, label, calls, own, non] of mx.rows) {
        if (!D.procedures[pid] || label !== D.procedures[pid].name.v) badCells.push(`${pid}: label "${label}"`);
        const want = Object.keys(D.call_matrix[pid] || {});
        if (calls.slice().sort().join() !== want.slice().sort().join()) badCells.push(`${pid}: calls ${calls.length} != ${want.length}`);
        const wantOwn = methods.filter(mm => ownerOf(mm) === pid);
        if (own.slice().sort().join() !== wantOwn.sort().join()) badCells.push(`${pid}: owner cells ${own.join(' ')} != ${wantOwn.join(' ')}`);
        const wantNon = want.filter(mm => D.call_matrix[pid][mm].write_by_non_owner === true);
        if (non.slice().sort().join() !== wantNon.sort().join()) badCells.push(`${pid}: non-owner cells`);
      }
      // a '?' for a write method with no owner and for a method whose access is not stated, unless its whole block
      // shows one "not stated" cell (tr.meta td.nsb); a read method has no owner by rule (blank)
      const wantNs = methods.filter(mm => { const x = D.methods[mm] || D.interface_methods[mm];
        if (!x.owner || x.owner.v != null) return false;
        if (x.access && x.access.v === 'write') return true;
        return !(x.access && x.access.v === 'read') && !(mx.nsb && D.interface_methods[mm]); });
      if (mx.ns.map(x => x[0]).sort().join() !== wantNs.sort().join()) badCells.push(`owner not stated: ${mx.ns.length} marks for ${wantNs.length} methods`);
      if (badCells.length) fail(`${tag}: matrix: ${badCells.slice(0, 8).join('; ')}`);
      if (w === 1440) {
        const c = await page.$('#pane-matrix td.call.own');
        if (c) { await c.hover(); await page.waitForTimeout(80); const ts = await page.evaluate(SMALL); if (ts.length) fail(`${tag}: matrix hover card: text under 12 px: ${ts.join('; ')}`); }
        if (theme === 'dark') await page.screenshot({ path: path.join(SHOTS, `software-dark-1440x900-matrix-hover.png`) });
      }
      // tab 3: the driver index
      await page.click('#tab-drivers');
      await page.waitForTimeout(120);
      m = await fit();
      const s3 = await page.evaluate(SMALL);
      const dr = await page.evaluate(() => ({
        rows: [...document.querySelectorAll('#pane-drivers tr.swd-m')].map(tr => [tr.id, tr.cells[1].textContent, tr.cells[6].textContent.trim(), [...tr.cells[6].querySelectorAll('a')].map(a => a.getAttribute('href'))]),
        links: [...new Set([...document.querySelectorAll('#pane-drivers a[href]')].map(a => a.getAttribute('href')))],
        hasLab: !!document.querySelector('#pane-drivers .swd-lab'), hasRel: !!document.querySelector('#pane-drivers .swd-rel'),
        release: (document.querySelector('.swrev dd') || {}).textContent, sw: document.documentElement.scrollWidth, iw: innerWidth }));
      await page.screenshot({ path: path.join(SHOTS, `software-${theme}-${w}x${h}-drivers.png`) });
      if (m.pane !== 'pane-drivers') fail(`${tag}: driver index tab not reached (${m.pane})`);
      if (dr.sw > dr.iw) fail(`${tag} drivers: page scrolls sideways`);
      if (s3.length) fail(`${tag} drivers: text under 12 px: ${s3.slice(0, 4).join('; ')}`);
      if (!dr.hasLab || !dr.hasRel) fail(`${tag} drivers: lab tools or release panel missing`);
      if (dr.rows.length !== methods.length) fail(`${tag} drivers: ${dr.rows.length} rows for ${methods.length} methods`);
      if (!dr.release || dr.release === 'not stated') fail(`${tag}: header release is "${dr.release}"`);
      const callers = {};
      for (const [pid, r] of Object.entries(D.call_matrix)) for (const mm of Object.keys(r)) (callers[mm] = callers[mm] || []).push(pid);
      const badOwn = [];
      for (const [rid, acc, own, hrefs] of dr.rows) {
        const mid = rid.slice(2), x = D.methods[mid] || D.interface_methods[mid];
        if (x.access.v === 'read' && x.owner.v == null) {
          const want = (callers[mid] || []).map(q => '#' + q);
          if (!own.startsWith('called by') || hrefs.join() !== want.join()) badOwn.push(mid);
        } else if (x.access.v === 'write' && x.owner.v == null && own !== 'not stated') badOwn.push(mid);
      }
      if (badOwn.length) fail(`${tag} drivers: owner column wrong on ${badOwn.slice(0, 6).join(' ')}`);
      const badLinks = [];
      for (const href of dr.links) {
        if (href.startsWith('#')) { if (!(await page.evaluate(i => !!document.getElementById(i), href.slice(1)))) badLinks.push(href); continue; }
        const [f, a] = href.split('#'), fp = path.join(OUT, f);
        if (!fs.existsSync(fp) || (a && !fs.readFileSync(fp, 'utf8').includes(`id="${a}"`))) badLinks.push(href);
      }
      if (badLinks.length) fail(`${tag} drivers: link targets missing: ${badLinks.slice(0, 6).join(' ')}`);
      // back to tab 1 by its tab
      await page.click('#tab-procedures');
      await page.waitForTimeout(80);
      const back = await page.evaluate(() => document.querySelector('.swpane:not([hidden])').id);
      if (back !== 'pane-proc') fail(`${tag}: procedures tab not reached back (${back})`);
      if (errors.length) fail(`${tag}: ${errors.join(' | ')}`);
      if (urls.length) fail(`${tag}: URLs outside the page: ${urls.join(' ')}`);
      log(`${tag}: procedures ${m.pid ? '' : ''}tiles ${seen.size} ids (${goal.length} goal nodes, ${procs.length} procedures), page ${m.sw}x${m.sh}; ` +
        `matrix ${mx.rows.length} rows x ${mx.cols.length} columns, ${mx.rows.reduce((n, r) => n + r[2].length, 0)} calls, ` +
        `${mx.rows.reduce((n, r) => n + r[3].length, 0)} owner cells, ${mx.ns.length} owners not stated; small text ${s1.length + s2.length + tipSmall.length}` +
        (pv ? `; ${pv}` : '') + `; drivers ${dr.rows.length} rows, ${dr.links.length} link targets, release ${dr.release}`);
      await ctx.close();
    }
  }
}

(async () => {
  fs.mkdirSync(SHOTS, { recursive: true });
  for (const f of ['index.html', `modules/${C.module}.html`, 'requirements.html', 'system.html', 'assets/site.css']) {
    if (!fs.existsSync(path.join(OUT, f))) { console.log(`FAIL ${f} not found in ${OUT}`); process.exit(1); }
  }
  browser = await chromium.launch({ executablePath: process.env.AEO_BROWSER });
  // --page <home|modules|requirements|system|software>: one page kind only (WI-050, architect 2026-12-20, U39 y); home and
  // modules share one check. The report then goes to check-<page>.txt, so check.txt stays the full run.
  const only = flag('--page');
  if (only && !['home', 'modules', 'requirements', 'system', 'software'].includes(only)) { console.log(`FAIL --page ${only}: home, modules, requirements, system or software`); process.exit(2); }
  if (only) log(`ONE PAGE KIND: ${only} (not the full check)`);
  if (!only || only === 'home' || only === 'modules') await checkLifecycleAndModule();
  if (!only || only === 'requirements') await checkRequirements();
  if (!only || only === 'system') await checkSystem();
  if (!only || only === 'software') await checkSoftware();   // WI-050 S2
  await browser.close();
  out.push(failures ? `FAIL (${failures})` : 'PASS');
  fs.writeFileSync(path.join(SHOTS, only ? `check-${only}.txt` : 'check.txt'), out.join('\n') + '\n');
  console.log(out.join('\n'));
  process.exit(failures ? 1 : 0);
})();
