/* Projections (WI-050 iteration 2): the system explorer runtime.
   Draws the views that build.py laid out and routed (geometry.py of system-views), one per zoom level:
   context -> card -> RFSoC (PS and PL inside it) -> one element. Zoom in place, hover card, details panel, the flows
   of system architecture played step by step over the RFSoC beside a compact sequence diagram, the thread shown as a lens
   (today, or as released in v1). No library, no URL loaded. */
(function () {
  'use strict';
  const D = window.SYS, I = D.items, V = D.views, R = D.req, ISS = D.iss, M = D.meta;
  const L2 = M.l2, SOI = M.soi;
  const NS = 'http://www.w3.org/2000/svg';
  const svg = document.getElementById('svg');
  const tip = document.getElementById('tip');
  const $ = s => document.querySelector(s);
  let cur = 'CONTEXT', vb = [0, 0, 100, 100], busy = false, sel = null, cool = 0;
  let play = null;          // {s: scenario, i: step index, timer}
  let lens = 'today';       // today | v1 | all

  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const el = (tag, attrs = {}, parent = null, text = null) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) e.setAttribute(k, v);
    if (text !== null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  };
  const KIND = { 'pl-module': 'PL module', 'ps-component': 'PS component', device: 'device', block: 'RFSoC block', ip: 'IP',
    'pl-firmware': 'PL firmware', 'ps-software': 'PS software' };
  const CAT = { data: 'data', signal: 'signal', clock: 'clock', control: 'control', energy: 'energy', material: 'material',
    tcall: 'call, PS to PS', tctl: 'control, PS to PL or device', tpath: 'PL to PL, RF tiles', tside: 'to a card part or outside', bundle: 'several kinds' };
  const STW = { released: 'released', approved: 'approved', candidate: 'candidate', planned: 'planned', decision: 'by decision', none: 'no work product' };
  const short = id => { const it = I[id]; if (!it) return id; return it.short || it.id; };
  const nm = id => { const it = I[id]; return it ? (it.name || it.id) : id; };
  const isEl = id => I[id] && (I[id].k === 'el' || I[id].l1);
  const BASEN = { ps: 'PS hardware', pl: 'PL fabric' };      // the two base blocks of the RFSoC regions
  const label = id => BASEN[id] || ((I[id] && I[id].k === 'el') ? id : short(id));
  const glyph = s => `<span class="glyph st-${esc(s)}"></span>`;

  /* ------------------------------------------------------------------ links */
  function idl(id, text) {
    if (I[id]) return `<a class="id" href="#${esc(id)}" data-go="${esc(id)}">${esc(text ?? id)}</a>`;
    if (R[id]) return `<a class="id k-req" href="requirements.html#${esc(id)}" title="${esc(id + ' · ' + R[id].kind + ': ' + R[id].text)}">${esc(text ?? id)}</a>`;
    return `<span class="mono">${esc(text ?? id)}</span>`;
  }
  const modLink = (m, a) => `<a class="out" href="modules/${esc(m)}.html${a ? '#' + esc(a) : ''}">module page ${esc(m)}</a>`;
  function xref(t) { return esc(t).replace(/\b(ISS-\d+|SD-\d+|OPS-\d+|WSF-\d+)\b/g, m => I[m] ? idl(m) : m); }

  /* ------------------------------------------------------------------ geometry */
  function aspect() { const r = svg.getBoundingClientRect(); return (r.width || 1000) / (r.height || 600); }
  function fitRect(r, pad = 0.03) {
    let [x, y, w, h] = r; const p = Math.max(w, h) * pad; x -= p; y -= p; w += 2 * p; h += 2 * p;
    const A = aspect();
    if (w / h > A) { const nh = w / A; y -= (nh - h) / 2; h = nh; } else { const nw = h * A; x -= (nw - w) / 2; w = nw; }
    return [x, y, w, h];
  }
  const viewFit = id => fitRect(V[id].bounds, 0.005);
  function setVB(r) { vb = r.slice(); svg.setAttribute('viewBox', r.map(n => n.toFixed(2)).join(' ')); }
  const ease = t => (t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
  const reduce = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches || document.documentElement.dataset.still === '1';
  function animVB(from, to, ms, done) {
    if (reduce()) { setVB(to); done && done(); return; }
    const t0 = performance.now();
    const fc = [from[0] + from[2] / 2, from[1] + from[3] / 2], tc = [to[0] + to[2] / 2, to[1] + to[3] / 2];
    const step = now => {
      const t = Math.min(1, (now - t0) / ms), k = ease(t);
      const w = from[2] * Math.pow(to[2] / from[2], k), h = from[3] * Math.pow(to[3] / from[3], k);
      setVB([fc[0] + (tc[0] - fc[0]) * k - w / 2, fc[1] + (tc[1] - fc[1]) * k - h / 2, w, h]);
      if (t < 1) requestAnimationFrame(step); else { setVB(to); done && done(); }
    };
    requestAnimationFrame(step);
  }
  function rounded(pts, r = 7) {
    if (pts.length < 2) return '';
    let d = `M${pts[0][0]} ${pts[0][1]}`;
    for (let i = 1; i < pts.length - 1; i++) {
      const [px, py] = pts[i - 1], [x, y] = pts[i], [nx, ny] = pts[i + 1];
      const l1 = Math.hypot(x - px, y - py), l2 = Math.hypot(nx - x, ny - y);
      if (!l1 || !l2) { d += ` L${x} ${y}`; continue; }
      const rr = Math.min(r, l1 / 2, l2 / 2);
      d += ` L${(x - (x - px) / l1 * rr).toFixed(1)} ${(y - (y - py) / l1 * rr).toFixed(1)} Q${x} ${y} ${(x + (nx - x) / l2 * rr).toFixed(1)} ${(y + (ny - y) / l2 * rr).toFixed(1)}`;
    }
    const last = pts[pts.length - 1];
    return d + ` L${last[0]} ${last[1]}`;
  }

  /* ------------------------------------------------------------------ drawing */
  // which block of a view stands for an element: itself, the block it is folded into, or the block that holds it
  function drawnIn(v, id) {
    const ids = new Set(v.nodes.map(n => n.id));
    let x = id, guard = 0;
    while (x && guard++ < 12) {
      if (ids.has(x)) return x;
      const it = I[x];
      if (!it) return null;
      if (it.drawn && it.drawn !== x) { x = it.drawn; continue; }
      if (it.alloc && ids.has(it.alloc)) return it.alloc;
      x = it.parent;
    }
    return null;
  }
  const hatched = n => (lens === 'today' && n.thr === false) || (lens === 'v1' && n.v1 === false);
  function render(id) {
    cur = id;
    const v = V[id];
    svg.innerHTML = '';
    hideTip();
    svg.setAttribute('class', 'lv' + v.level);
    const defs = el('defs', {}, svg);
    const pat = el('pattern', { id: 'nth', width: 8, height: 8, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' }, defs);
    el('line', { x1: 0, y1: 0, x2: 0, y2: 8, class: 'nthl' }, pat);
    const gF = el('g', { class: 'fr' }, svg);
    for (const g of v.groups || []) {
      const [x, y, w, h] = g.rect;
      const gg = el('g', { class: 'grp', 'data-id': g.id }, gF);
      el('rect', { x, y, width: w, height: h, rx: 3 }, gg);
      gg.dataset.lx = x + 12; gg.dataset.ly = y + 30;
      gg.addEventListener('mouseenter', ev => showTip(ev, tipNode(g.id)));
      gg.addEventListener('mousemove', moveTip);
      gg.addEventListener('mouseleave', hideTip);
      gg.addEventListener('click', ev => { ev.stopPropagation(); select(g.id); });
    }
    if (v.frame) {
      const [x, y, w, h] = v.frame;
      el('rect', { class: 'frame-r' + (id === SOI ? ' soi' : ''), x, y, width: w, height: h, rx: 4 }, gF);
      const lab = (v.frameLabel || short(SOI)) + (v.tabSfx !== undefined ? v.tabSfx : id === SOI ? ' · system of interest' : ' · part of the card');
      const lw = lab.length * 11.6 + 26, ty = v.level === 2 ? y + 10 : y + h - 38;   // level 2: on top, clear of the lines
      v._tab = [x + 14, ty, lw, lab.toUpperCase()];
    }
    const gE = el('g', {}, svg), gT = el('g', { class: 'fr ovl' }, svg), gC = el('g', {}, svg), gP = el('g', {}, svg), gN = el('g', {}, svg), gL = el('g', {}, svg), gS = el('g', { class: 'stubs' }, svg);
    // over the lines: the name of the frame and the labels of the PS and PL groups stay readable
    if (v._tab) {
      const [tx, ty, tw, tl] = v._tab;
      el('rect', { class: 'frame-tab', x: tx, y: ty, width: tw, height: 28 }, gT);
      el('text', { class: 'frame-t', x: tx + 13, y: ty + 20 }, gT, tl);
    }
    for (const g of v.groups || []) {
      const [x, y] = g.rect;
      el('text', { class: 'grp-t halo-t', x: x + 12, y: y + 30 }, gT, g.label);
      el('text', { class: 'grp-s halo-t', x: x + 12 + g.label.length * 18 + 10, y: y + 28 }, gT, g.name);
    }
    if (v.level === 2 && v.frame) sideBuses(v, gE);
    for (const e of v.edges) {
      const B = I[e.id];
      const g = el('g', { class: `ed ${e.cat} ${e.kind}${B && B.k === 'bundle' ? ' bun' : ''}${e.rule ? ' r-' + e.rule : ''}`, 'data-id': e.id }, gE);
      const d = rounded(e.pts);
      el('path', { class: 'halo', d }, g);
      el('path', { class: 'ln', d }, g);
      el('path', { class: 'hit', d }, g);
      g.addEventListener('mouseenter', ev => { focus({ edge: e.id }); showTip(ev, tipEdge(e.id)); });
      g.addEventListener('mousemove', moveTip);
      g.addEventListener('mouseleave', () => { unfocus(); hideTip(); });
      g.addEventListener('click', ev => { ev.stopPropagation(); select(e.id); });
      if (B && B.k === 'bundle') {
        let best = 0, bl = -1;
        for (let i = 0; i < e.pts.length - 1; i++) { const l = Math.abs(e.pts[i][0] - e.pts[i + 1][0]) + Math.abs(e.pts[i][1] - e.pts[i + 1][1]); if (l > bl) { bl = l; best = i; } }
        const mx = (e.pts[best][0] + e.pts[best + 1][0]) / 2, my = (e.pts[best][1] + e.pts[best + 1][1]) / 2;
        const lg = el('g', { class: `cnt ${e.cat}`, 'data-id': e.id }, gL);
        el('circle', { cx: mx, cy: my, r: 12 }, lg);
        el('text', { x: mx, y: my + 5, 'text-anchor': 'middle' }, lg, String(B.members.length));
        lg.addEventListener('mouseenter', ev => { focus({ edge: e.id }); showTip(ev, tipEdge(e.id)); });
        lg.addEventListener('mouseleave', () => { unfocus(); hideTip(); });
        lg.addEventListener('click', ev => { ev.stopPropagation(); select(e.id); });
      } else if (e.label) {
        const l = e.label, lg = el('g', { class: 'lb', 'data-id': e.id }, gL);
        const [bx, by, bw, bh] = l.box;
        el('rect', { x: bx, y: by, width: bw, height: bh, rx: 2 }, lg);
        const ls = l.lines || [l.text], lh = (l.size || 16.5) + 4;
        ls.forEach((t, i) => el('text', { x: l.x, y: l.y + (i - (ls.length - 1) / 2) * lh + 0.5, 'text-anchor': 'middle', 'dominant-baseline': 'middle' }, lg, t));
        lg.addEventListener('mouseenter', ev => { focus({ edge: e.id }); showTip(ev, tipEdge(e.id)); });
        lg.addEventListener('mouseleave', () => { unfocus(); hideTip(); });
        lg.addEventListener('click', ev => { ev.stopPropagation(); select(e.id); });
      }
    }
    for (const c of v.connectors) el('rect', { class: 'cn', x: c.x - 5, y: c.y - 5, width: 10, height: 10, 'data-id': c.id }, gC);
    for (const p of v.ports) {
      const g = el('g', { class: 'pt', 'data-ids': p.ids.join(' '), 'data-far': p.far, 'data-id': p.far }, gP);
      const [fx, fy, fw, fh] = v.frame;
      if (p.row && (p.side === 'top' || p.side === 'bottom')) {
        const y0 = p.side === 'top' ? fy - 6 : fy + fh + 6, y1 = p.side === 'top' ? p.ly + 4 : p.ly - 18;
        el('path', { class: 'ar', d: `M${p.lx} ${y0}V${y1}` }, g);
      }
      const far = I[p.far] || {};
      const nt = (lens === 'today' && far.thr === false) || (lens === 'v1' && far.v1 === false);
      el('text', { class: 'tx' + (nt ? ' nth' : ''), x: p.lx, y: p.ly, 'text-anchor': p.anchor }, g, p.text);
      g.addEventListener('click', ev => { ev.stopPropagation(); select(p.far); });
      g.addEventListener('mouseenter', ev => { focus({ edges: p.ids, node: p.far }); showTip(ev, tipNode(p.far, `outside this view · ${p.ids.length} line${p.ids.length > 1 ? 's' : ''}`)); });
      g.addEventListener('mousemove', moveTip);
      g.addEventListener('mouseleave', () => { unfocus(); hideTip(); });
    }
    for (const n of v.nodes) drawNode(n, gN, v);
    if (v.stubs && v.stubs.length) drawStubs(v, gS);
    svg.onclick = () => select(null);
    chrome();
    markSel();
    if (play) light();
  }

  // the lines to the outside, grouped per side: one bus along each side of the frame that more than one port leaves by;
  // the lines themselves show on hover or selection of a block, a port or a line
  function sideBuses(v, parent) {
    const [fx, fy, fw, fh] = v.frame, off = 14;
    for (const side of ['top', 'bottom', 'left', 'right']) {
      const ps = v.ports.filter(p => p.side === side);
      if (ps.length < 2) continue;
      const pts = ps.flatMap(p => p.span);
      const horiz = side === 'top' || side === 'bottom';
      const c = horiz ? (side === 'top' ? fy - off : fy + fh + off) : (side === 'left' ? fx - off : fx + fw + off);
      const lo = Math.min(...pts.map(q => horiz ? q[0] : q[1])), hi = Math.max(...pts.map(q => horiz ? q[0] : q[1]));
      const g = el('g', { class: 'sbus', 'data-side': side }, parent);
      el('path', { class: 'ln', d: horiz ? `M${lo} ${c}H${hi}` : `M${c} ${lo}V${hi}` }, g);
      const n = ps.reduce((a, p) => a + p.ids.length, 0);
      g.addEventListener('mouseenter', ev => { focus({ edges: ps.flatMap(p => p.ids) }); showTip(ev, `<div class="tk"><b>${n} lines to the outside</b></div><div class="tkind">${esc(side)} side of the frame</div><div class="ttext">${ps.map(p => esc(p.text)).join(', ')}</div>`); });
      g.addEventListener('mousemove', moveTip);
      g.addEventListener('mouseleave', () => { unfocus(); hideTip(); });
    }
  }

  function drawNode(n, parent, v) {
    const it = I[n.id] || {};
    const focusEl = v.focus === n.id;
    const cls = ['nd', n.dev ? 'dev' : '', n.ext ? 'ext' : '', n.to ? 'zoom' : '', hatched(n) ? 'nothr' : '', n.soi ? 'soi' : '',
      focusEl ? 'focusel' : '', it.module ? 'hasmod' : ''].join(' ');
    const g = el('g', { class: cls, 'data-id': n.id, tabindex: 0, role: 'button', 'aria-label': nm(n.id) + (n.to ? ', open' : '') }, parent);
    el('rect', { class: 'bx', x: n.x, y: n.y, width: n.w, height: n.h, rx: 3 }, g);
    if (hatched(n)) el('rect', { class: 'hatch', x: n.x, y: n.y, width: n.w, height: n.h, rx: 3 }, g);
    if (n.st) el('rect', { class: 'stb st-' + n.st, x: n.x + 1, y: n.y + 1, width: focusEl ? 7 : 5, height: n.h - 2 }, g);
    if (n.thumb) drawThumb(n, g);
    const big = focusEl;
    const sub = n.sub && !/^[0-9A-Z]{6}$/.test(n.sub) ? n.sub : '';   // WI-062: 6-character product-tree keys only in the hover
    const lh = big ? 28 : 19, subH = sub ? 17 : 0;
    const lines = n.lines;
    const blockH = lines.length * lh + subH;
    let ty = n.thumb ? n.y + 30 : n.y + n.h / 2 - blockH / 2 + (big ? 20 : 14);
    if (big) ty -= 16;
    for (const line of lines) {
      el('text', { class: 't' + (n.mono ? ' m' : '') + (big ? ' big' : ''), x: n.thumb ? n.x + 16 : n.x + n.w / 2 + 2, y: ty, 'text-anchor': n.thumb ? 'start' : 'middle' }, g, line);
      ty += lh;
    }
    if (sub) el('text', { class: 's', x: n.thumb ? n.x + 16 : n.x + n.w / 2 + 2, y: ty - 2, 'text-anchor': n.thumb ? 'start' : 'middle' }, g, sub);
    if (big) {
      const kinds = (KIND[it.tk] || (it.k === 'pt-ext' ? 'external element' : '')) + (it.origin ? ' · ' + it.origin : '');
      el('text', { class: 's big', x: n.x + n.w / 2, y: ty + 8, 'text-anchor': 'middle' }, g, kinds);
      if (it.st) el('text', { class: 's big st-' + it.st, x: n.x + n.w / 2, y: ty + 30, 'text-anchor': 'middle' }, g, 'element file ' + (STW[it.st] || it.st));
      if (it.module) {
        const a = el('a', { href: `modules/${n.id}.html`, class: 'modl' }, g);
        el('text', { class: 's big lnk', x: n.x + n.w / 2, y: ty + 56, 'text-anchor': 'middle' }, a, 'white box: module page ›');
        a.addEventListener('click', ev => ev.stopPropagation());
      } else if (it.tk === 'pl-module') {
        el('text', { class: 's big', x: n.x + n.w / 2, y: ty + 56, 'text-anchor': 'middle' }, g, 'no module specification');
      }
    }
    if (n.to) {
      const s = n.h < 40 ? 3.5 : 6, gx = n.x + n.w - s - 5, gy = n.y + s + 5;
      el('path', { class: 'zg', d: `M${gx - s} ${gy - s / 3}V${gy - s}H${gx - s / 3} M${gx + s / 3} ${gy - s}H${gx + s}V${gy - s / 3} M${gx + s} ${gy + s / 3}V${gy + s}H${gx + s / 3} M${gx - s / 3} ${gy + s}H${gx - s}V${gy + s / 3}` }, g);
    }
    if (it.module && !focusEl && v.level >= 2) {   // a module page exists: a small page mark at the bottom right
      const px = n.x + n.w - 13, py = n.y + n.h - 15;
      el('path', { class: 'pgm', d: `M${px} ${py}h6l3 3v8h-9z` }, g);
    }
    g.addEventListener('mouseenter', ev => { focus({ node: n.id }); showTip(ev, tipNode(n.id, null, n)); });
    g.addEventListener('mousemove', moveTip);
    g.addEventListener('mouseleave', () => { unfocus(); hideTip(); });
    g.addEventListener('click', ev => { ev.stopPropagation(); hideTip(); activate(n); });
    g.addEventListener('keydown', ev => { if (ev.key === 'Enter') activate(n); });
  }
  function activate(n) {
    if (n.to && cur.startsWith('L3:') && n.to.startsWith('L3:')) lateral(n.to);
    else if (n.to && n.to !== cur) zoomIn(n.id, n.to, n);
    else select(n.id);
  }

  function drawThumb(n, g) {
    const c = V[n.thumb.view], [rx, ry, rw, rh] = n.thumb.rect;
    const pad = 10, top = 40;
    const bw = n.w - 2 * pad, bh = n.h - pad - top;
    const s = Math.min(bw / rw, bh / rh);
    const ox = n.x + pad + (bw - rw * s) / 2 - rx * s, oy = n.y + top + (bh - rh * s) / 2 - ry * s;
    const t = el('g', { class: 'thumb', transform: `translate(${ox} ${oy}) scale(${s})`, 'pointer-events': 'none' }, g);
    const inside = r => r[0] >= rx - 1 && r[1] >= ry - 1 && r[0] + r[2] <= rx + rw + 1 && r[1] + r[3] <= ry + rh + 1;
    for (const gr of c.groups || []) if (inside(gr.rect)) el('rect', { class: 'tg', x: gr.rect[0], y: gr.rect[1], width: gr.rect[2], height: gr.rect[3], 'vector-effect': 'non-scaling-stroke' }, t);
    for (const e of c.edges) if (e.kind === 'internal' && e.pts.every(p => p[0] >= rx && p[0] <= rx + rw && p[1] >= ry && p[1] <= ry + rh))
      el('path', { d: 'M' + e.pts.map(p => p.join(' ')).join(' L'), 'vector-effect': 'non-scaling-stroke', class: e.cat }, t);
    for (const m of c.nodes) if (inside([m.x, m.y, m.w, m.h])) el('rect', { x: m.x, y: m.y, width: m.w, height: m.h, 'vector-effect': 'non-scaling-stroke' }, t);
    for (const gr of c.groups || []) if (inside(gr.rect)) el('text', { class: 'tgl', x: gr.rect[0] + 10, y: gr.rect[1] + 30, 'font-size': 30 / s > 30 ? 30 : 30 }, t, gr.label);
  }

  function drawStubs(v, g) {   // clocks, resets and syncs of the element in focus, under its box
    const [x, y, w, h] = v.stubBox;
    const per = 3, cw = 260;
    const x0 = x + w / 2 - (Math.min(per, v.stubs.length) * cw) / 2;
    el('text', { class: 'stubh', x: x + w / 2, y: y + h + 34, 'text-anchor': 'middle' }, g, 'clocks, resets and syncs');
    v.stubs.forEach((s, i) => {
      const r = Math.floor(i / per), c = i % per;
      const sx = x0 + c * cw + 8, sy = y + h + 60 + r * 26;
      const sg = el('g', { class: 'stub ' + s.k, 'data-id': s.id }, g);
      el('line', { x1: sx, y1: sy - 5, x2: sx + 24, y2: sy - 5 }, sg);
      el('text', { x: sx + 30, y: sy, class: 'm' }, sg, s.id);
      el('text', { x: sx + 30 + s.id.length * 9.8 + 6, y: sy, class: 'src' }, sg, s.out ? 'out' : '← ' + label(s.src));
      sg.addEventListener('mouseenter', ev => showTip(ev, tipNode(s.id)));
      sg.addEventListener('mousemove', moveTip);
      sg.addEventListener('mouseleave', hideTip);
      sg.addEventListener('click', ev => { ev.stopPropagation(); select(s.id); });
    });
  }

  /* ------------------------------------------------------------------ focus and hover cards */
  function focus(f) {
    if (busy) return;
    const v = V[cur];
    const edges = new Set(f.edges || (f.edge ? [f.edge] : []));
    const nodes = new Set();
    if (f.node) {
      nodes.add(f.node);
      for (const e of v.edges) if (e.a === f.node || e.b === f.node || e.far === f.node) edges.add(e.id);
    }
    for (const e of v.edges) if (edges.has(e.id)) { if (e.a) nodes.add(e.a); if (e.b) nodes.add(e.b); }
    svg.classList.add('focus');
    svg.querySelectorAll('.nd').forEach(x => x.classList.toggle('lit', nodes.has(x.dataset.id)));
    svg.querySelectorAll('.ed,.lb,.cn,.cnt').forEach(x => x.classList.toggle('lit', edges.has(x.dataset.id)));
    svg.querySelectorAll('.pt').forEach(x => x.classList.toggle('lit', x.dataset.ids.split(' ').some(i => edges.has(i))));
  }
  function unfocus() { svg.classList.remove('focus'); svg.querySelectorAll('.lit').forEach(x => x.classList.remove('lit')); }
  function showTip(ev, html) { tip.innerHTML = html; tip.hidden = false; moveTip(ev); }
  // the card never covers a "module page" link: it takes the first of its places beside the pointer that misses them
  function moveTip(ev) {
    if (tip.hidden) return;
    // WI-062: in the RFSoC and element views the card docks over the right rail, off the diagram
    const railR = document.getElementById('rail');
    if (V[cur] && V[cur].level >= 2 && railR && svg.contains(ev.target)) {
      const r = railR.getBoundingClientRect();
      tip.style.maxWidth = (r.width - 16) + 'px';
      tip.style.left = (r.left + 8) + 'px'; tip.style.top = (r.top + 40) + 'px';
      return;
    }
    tip.style.maxWidth = '';
    const w = tip.offsetWidth, h = tip.offsetHeight, W = window.innerWidth, H = window.innerHeight, m = 6;
    const links = [...document.querySelectorAll('a.out, a.modl text, a.modl')].map(a => a.getBoundingClientRect()).filter(r => r.width > 0 && r.height > 0);
    const hits = (x, y) => links.some(r => x - m < r.right && x + w + m > r.left && y - m < r.bottom && y + h + m > r.top);
    const fits = (x, y) => x >= 4 && y >= 4 && x + w <= W - 4 && y + h <= H - 4;
    const cx = ev.clientX, cy = ev.clientY;
    const cand = [[cx + 14, cy + 16], [cx - w - 14, cy + 16], [cx + 14, cy - h - 12], [cx - w - 14, cy - h - 12]];
    for (const r of links) cand.push([cx + 14, r.bottom + m + 2], [cx + 14, r.top - h - m - 2], [r.right + m + 2, cy], [r.left - w - m - 2, cy]);
    let pos = cand.find(([x, y]) => fits(x, y) && !hits(x, y));
    if (!pos) pos = cand.find(([x, y]) => !hits(x, y)) || cand[0];
    tip.style.left = Math.max(4, Math.min(W - w - 4, pos[0])) + 'px'; tip.style.top = Math.max(4, Math.min(H - h - 4, pos[1])) + 'px';
  }
  function hideTip() { tip.hidden = true; }
  function kindOf(it) {
    if (!it) return '';
    switch (it.k) {
      case 'pt-ext': return 'external element';
      case 'pt-el': return it.soi ? 'system of interest' : (KIND[it.tk] || 'system element') + ' · ' + (it.origin || '');
      case 'el': return (KIND[it.tk] || it.tk) + ' · ' + (it.origin || '');
      case 'pt-if': return 'interface · product tree · ' + (it.flow || []).map(f => f.kind).join(', ');
      case 'if': return 'interface · system architecture' + (it.bus ? ' · on the PS-to-PL bus' : '');
      case 'bundle': return it.members.length + ' interfaces between the same two blocks';
      case 'clock': return 'clock'; case 'reset': return 'reset'; case 'sync': return 'sync';
      case 'method': return 'driver method'; case 'sd': return 'system decision';
      case 'v1': return 'released thread v1 only: ' + it.what;
      default: return '';
    }
  }
  function marks(it) {
    const m = [];
    if (it.st) m.push(`${glyph(it.st)} ${esc(STW[it.st] || it.st)}`);
    if (it.thr === false) m.push('not in thread ' + esc(M.thread));

    return m.join(' · ');
  }
  function tipNode(id, extra, n) {
    const it = I[id] || {};
    let s = `<div class="tk"><b class="mono">${esc(id)}</b> ${esc(nm(id))}</div><div class="tkind">${esc(kindOf(it))}</div>`;
    const mk = marks(it);
    if (mk) s += `<div class="tmk">${mk}</div>`;
    if (it.k === 'el' || it.l1) {
      const ifs = (it.l1ifs || it.ifs || []).length;
      s += `<div class="ttrace">${ifs} interfaces · ${(it.methods || []).length} methods · ${(it.reqs || []).length} requirements allocated · ${(it.flows || []).length} flows${it.module ? ' · module page' : ''}${it.inside && it.inside.length ? ' · holds ' + it.inside.join(', ') : ''}</div>`;
    } else if (it.ifs) s += `<div class="ttrace">${it.ifs.length} interfaces${it.children && it.children.length ? ' · ' + it.children.length + ' parts' : ''}</div>`;
    else if (it.k === 'clock' || it.k === 'reset' || it.k === 'sync') s += `<div class="ttext">${esc(it.note)}</div>`;
    if (extra) s += `<div class="tcl muted">${esc(extra)}</div>`;
    s += `<div class="tcl muted">${n && n.to ? 'click or scroll up: open' : 'click: details'}</div>`;
    return s;
  }
  function tipEdge(id) {
    const it = I[id] || {};
    if (it.k === 'bundle') {
      return `<div class="tk"><b>${it.members.length} interfaces</b></div><div class="tkind">between the same two blocks</div><ul class="tl">` +
        it.members.map(m => `<li><span class="mono">${esc(m)}</span> ${I[m] && I[m].k === 'pt-if' ? esc(I[m].name) : ''}</li>`).join('') + '</ul><div class="tcl muted">click: details</div>';
    }
    const ends = (it.ends || []).map(e => esc(label(e))).join(' — ');
    const what = it.k === 'pt-if' ? esc(it.name) : esc((it.items || [])[0] || '');
    return `<div class="tk"><b class="mono">${esc(id)}</b> ${it.k === 'pt-if' ? what : ''}</div><div class="tkind">${esc(kindOf(it))}</div><div class="ttext">${ends}</div>${it.k === 'if' ? `<div class="ttrace">${what}</div>` : ''}<div class="tcl muted">click: details</div>`;
  }

  /* ------------------------------------------------------------------ zoom in place */
  function zoomIn(nodeId, to, n) {
    if (busy || !V[to]) return;
    n = n || V[cur].nodes.find(x => x.id === nodeId);
    busy = true; hideTip(); unfocus(); cool = performance.now();
    const nodeEl = svg.querySelector(`.nd[data-id="${CSS.escape(nodeId)}"]`);
    if (nodeEl) nodeEl.classList.add('target');
    svg.classList.add('fading');
    animVB(vb, fitRect([n.x, n.y, n.w, n.h], 0.0), 460, () => {
      render(to); setVB(fitRect(n.anchor || V[to].bounds, 0.0));
      svg.classList.add('entering'); void svg.getBoundingClientRect();
      svg.classList.replace('entering', 'entered');
      animVB(vb, viewFit(to), 440, () => {
        busy = false; svg.classList.remove('entered');
        select(to.startsWith('L3:') ? V[to].element : to, true);
      });
    });
  }
  function zoomOut(then) {
    const v = V[cur];
    if (busy || !v.parent) return;
    const child = cur, p = v.parent;
    busy = true; hideTip(); unfocus(); cool = performance.now();
    svg.classList.add('fading');
    animVB(vb, fitRect(v.back.here, 0.0), 400, () => {
      render(p); setVB(fitRect(v.back.there, 0.0));
      svg.classList.add('entering'); void svg.getBoundingClientRect();
      svg.classList.replace('entering', 'entered');
      animVB(vb, viewFit(p), 460, () => {
        busy = false; svg.classList.remove('entered');
        select(child.startsWith('L3:') ? V[child].element : child, true);
        then && then();
      });
    });
  }
  function lateral(to) {
    if (busy) return;
    busy = true; svg.style.transition = 'opacity .18s'; svg.style.opacity = 0;
    setTimeout(() => { render(to); setVB(viewFit(to)); svg.style.opacity = 1; busy = false; select(V[to].element, true); }, 180);
  }
  function goView(id, then) {
    if (busy) { setTimeout(() => goView(id, then), 120); return; }
    if (id === cur) { then && then(); return; }
    svg.style.transition = 'opacity .18s'; svg.style.opacity = 0;
    setTimeout(() => { render(id); setVB(viewFit(id)); svg.style.opacity = 1; then && then(); }, 180);
  }
  function defaultIn() { return V[cur].nodes.find(n => n.to && (n.soi || n.id === L2)); }
  svg.addEventListener('wheel', ev => {
    ev.preventDefault();
    if (busy || performance.now() - cool < 650 || Math.abs(ev.deltaY) < 2) return;
    if (ev.deltaY > 0) { zoomOut(); return; }
    const t = ev.target.closest && ev.target.closest('.nd');
    let n = t ? V[cur].nodes.find(x => x.id === t.dataset.id) : null;
    if (!n || !n.to) n = defaultIn();
    if (n && n.to && !cur.startsWith('L3:')) zoomIn(n.id, n.to, n);
  }, { passive: false });
  document.getElementById('zout').onclick = () => zoomOut();
  document.getElementById('zin').onclick = () => { const n = (sel && V[cur].nodes.find(x => x.id === sel && x.to)) || defaultIn(); if (n && !cur.startsWith('L3:')) zoomIn(n.id, n.to, n); };
  window.addEventListener('resize', () => { if (!busy) setVB(viewFit(cur)); });
  window.addEventListener('keydown', ev => {
    if (ev.target.tagName === 'INPUT') return;
    if (ev.key === 'Escape') { if (sel) select(null); else zoomOut(); }
    if (ev.key === ' ' && play) { ev.preventDefault(); toggle(); }
    if (ev.key === 'ArrowRight' && play) { stopTimer(); stepTo(play.i + 1); }
    if (ev.key === 'ArrowLeft' && play) { stopTimer(); stepTo(play.i - 1); }
  });

  /* ------------------------------------------------------------------ chrome: crumbs, level, lens, legend */
  const LEVEL = ['context', 'card', 'RFSoC', 'element'];
  function chain(id) { const p = []; for (let x = id; x; x = V[x].parent) p.unshift(x); return p; }
  function chrome() {
    const crumbs = document.getElementById('crumbs');
    crumbs.innerHTML = '';
    const path = chain(cur);
    path.forEach((x, i) => {
      const li = document.createElement('li');
      const a = document.createElement('a');
      a.textContent = x === 'CONTEXT' ? 'System context' : x === L2 ? 'RFSoC' : x.startsWith('L3:') ? (BASEN[x.slice(3)] || x.slice(3)) : V[x].title;
      if (x.startsWith('L3:') && !BASEN[x.slice(3)]) a.className = 'mono';
      if (i < path.length - 1) { a.href = '#'; a.onclick = ev => { ev.preventDefault(); upTo(x); }; } else a.setAttribute('aria-current', 'location');
      li.appendChild(a); crumbs.appendChild(li);
    });
    const lv = V[cur].level;
    document.getElementById('lvl').innerHTML = LEVEL.map((l, i) => `<span class="lv${i === lv ? ' on' : ''}">${i} ${esc(l)}</span>`).join('');
    document.querySelector('.sxbar-fill').textContent = V[cur].level === 2 ? 'lines: hover, select' : '';
    document.getElementById('zout').disabled = !V[cur].parent;
    document.getElementById('zin').disabled = cur.startsWith('L3:');
    legend();
  }
  function lensBar() {
    const opts = [['today', 'CW thread'], ['all', 'whole system']];   // WI-062 U106 a: the v1 comparison dropped
    const b = document.getElementById('lens');
    b.innerHTML = '<span class="lensh">show</span>' + opts.map(([k, t]) => `<button type="button" data-lens="${k}" class="${k === lens ? 'on' : ''}" aria-pressed="${k === lens}">${esc(t)}</button>`).join('');
    b.querySelectorAll('button').forEach(x => x.onclick = () => { lens = x.dataset.lens; lensBar(); render(cur); setVB(vb); });
  }
  function upTo(x) { if (x === cur || busy) return; zoomOut(() => { if (cur !== x) upTo(x); }); }
  function sw(cat) { return `<svg width="28" height="10" viewBox="0 0 28 10"><g class="ed ${cat}"><path class="ln" d="M1 5H27"/></g></svg>`; }
  function legend() {
    const v = V[cur];
    const cats = [...new Set(v.edges.map(e => e.cat))];
    const order = ['data', 'signal', 'clock', 'control', 'energy', 'material', 'tcall', 'tctl', 'tpath', 'tside', 'bundle'];
    const bl = [];
    bl.push('<span class="lg"><span class="lgb"></span>given</span>', '<span class="lg"><span class="lgb dev"></span>developed</span>');
    if (v.nodes.some(n => n.ext) || v.ports.length) bl.push('<span class="lg"><span class="lgb ext"></span>external</span>');
    const sts = [...new Set(v.nodes.map(n => n.st).filter(Boolean))];
    if (sts.length) bl.push('<span class="lg"><span class="lgs"></span>element file:</span>' + ['released', 'approved', 'candidate'].filter(s => sts.includes(s)).map(s => `<span class="lg">${glyph(s)}${STW[s]}</span>`).join(''));
    if (v.nodes.some(hatched)) bl.push(`<span class="lg"><span class="lgb nothr"></span>${lens === 'v1' ? 'not in v1' : 'not in the thread'}</span>`);
    if (v.nodes.some(n => n.to)) bl.push('<span class="lg"><svg width="14" height="14" viewBox="0 0 14 14"><path class="zgl" d="M1 5V1H5M9 1H13V5M13 9V13H9M5 13H1V9"/></svg>opens</span>');
    if (v.nodes.some(n => I[n.id] && I[n.id].module)) bl.push('<span class="lg"><svg width="12" height="14" viewBox="0 0 12 14"><path class="pgm" d="M1 1h6l4 4v8H1z"/></svg>module page</span>');
    const lines = order.filter(c => cats.includes(c)).map(c => `<span class="lg">${sw(c)}${esc(CAT[c])}</span>`);
    if (v.edges.some(e => e.rule === 'bus')) lines.push('<span class="lg muted">PS to PL drawn as one bus</span>');
    if (v.edges.some(e => I[e.id] && I[e.id].k === 'bundle')) lines.push('<span class="lg"><span class="lgc">3</span>lines in one</span>');
    document.getElementById('legend').innerHTML = bl.join('') + '<span class="lgsep"></span>' + lines.join('');
  }

  /* ------------------------------------------------------------------ details panel */
  const rail = { scen: $('#r-scen'), det: $('#r-det'), ts: $('#t-scen'), td: $('#t-det') };
  function tab(which) {
    rail.scen.hidden = which !== 'scen'; rail.det.hidden = which !== 'det';
    rail.ts.classList.toggle('on', which === 'scen'); rail.td.classList.toggle('on', which === 'det');
  }
  rail.ts.onclick = () => tab('scen');
  rail.td.onclick = () => { if (!rail.td.disabled) tab('det'); };
  function markSel() {
    svg.querySelectorAll('.sel,.shown').forEach(x => x.classList.remove('sel', 'shown'));
    if (!sel) return;
    svg.querySelectorAll(`[data-id="${CSS.escape(sel)}"]`).forEach(x => x.classList.add('sel'));
    const d = drawnIn(V[cur], sel);
    if (d && d !== sel) svg.querySelectorAll(`.nd[data-id="${CSS.escape(d)}"]`).forEach(x => x.classList.add('sel'));
    if (V[cur].level === 2) {                  // the lines of the selected block, port or line (hidden otherwise)
      const me = d || sel;
      for (const e of V[cur].edges) if (e.id === sel || e.a === me || e.b === me || e.far === sel) {
        const x = svg.querySelector(`.ed[data-id="${CSS.escape(e.id)}"]`); if (x) x.classList.add('shown');
      }
    }
  }
  function select(id, quiet) {
    sel = id || null;
    markSel();
    if (!id || !I[id]) return;
    rail.td.disabled = false;
    rail.det.innerHTML = panel(id);
    rail.det.scrollTop = 0;
    tab('det');
    if (!quiet && location.hash.slice(1) !== id) history.replaceState(null, '', '#' + id);
  }
  // the two lists of an element that come from the current model, not from its element file: labelled with the state of that model
  const curm = `<span class="curm" title="${esc(M.l1basis)}">current model ${glyph(M.l1state)} ${esc(M.l1state)}</span>`;
  const sec = (title, body, n, lab) => body ? `<section class="ps"><h3>${esc(title)}${n !== undefined ? ` <span class="num">${n}</span>` : ''}${lab ? ' ' + lab : ''}</h3>${body}</section>` : '';
  const chips = (ids, f) => ids && ids.length ? `<div class="chips">${ids.map(f || (x => idl(x))).join('')}</div>` : '';
  function reqList(ids) {
    if (!ids || !ids.length) return '';
    const short = t => t.length > 90 ? t.slice(0, 88).replace(/\s+\S*$/, '') + ' …' : t;
    return '<ul class="plist rql">' + [...new Set(ids)].map(r => `<li>${R[r] ? idl(r, short(R[r].text)) : `<span class="muted">${esc(r)} (not found)</span>`}</li>`).join('') + '</ul>';
  }
  function ifRows(ids, me) {
    if (!ids || !ids.length) return '';
    return '<ul class="plist ifl">' + [...new Set(ids)].map(i => {
      const it = I[i]; if (!it) return '';
      const other = (it.ends || []).filter(e => e !== me);
      const flows = it.k === 'pt-if' ? it.flow.map(f => `<span class="fk ${esc(f.kind)}">${esc(f.kind)}</span> ${esc(f.item)}`).join('<br>') : esc((it.items || [])[0] || '');
      return `<li><span class="sw">${sw(it.cat)}</span><span>${idl(i)} ${it.k === 'pt-if' ? esc(it.name) : ''} <span class="muted">${other.length ? '— ' + other.map(o => idl(o, label(o))).join(', ') : ''}</span><span class="flows">${flows}</span></span></li>`;
    }).join('') + '</ul>';
  }
  function srcList(srcs) {
    if (!srcs || !srcs.length) return '';
    const docs = M.docs || {};
    return srcs.map(s => {
      const doc = docs[s.doc] || {};
      const where = s.doc === 'issues' || s.doc === 'issues-pre' ? `${(doc.file || s.doc)} · ${s.issue}` : `${(doc.file || s.doc).split('/').pop()}${s.section ? ' · §' + s.section : ''}${s.page ? ' · p. ' + s.page : ''}`;
      return `<blockquote class="q">“${esc(s.quote)}”<span class="why mono">${esc(where)}</span></blockquote>`;
    }).join('');
  }
  const dl = rows => '<dl class="pdl">' + rows.filter(r => r[1]).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join('') + '</dl>';
  function stateRow(it) {
    if (!it.st) return '';
    const tag = it.st === 'released' ? `tag ${esc(it.sttag)}` : (M.l1Tag ? `not as at tag ${esc(M.l1Tag)}` : 'no release tag');
    return `<p class="pstate" title="${esc(it.stb || '')}">${glyph(it.st)} element file <b>${esc(STW[it.st] || it.st)}</b> <span class="mono muted">${tag}</span></p><p class="pfile mono muted">${esc(it.file || '')}</p>`;
  }
  function threadRow(it) {
    if (it.thr === undefined) return '';
    return `<p class="pthr">${it.thr ? 'in thread ' + esc(M.thread) : '<span class="muted">not in thread ' + esc(M.thread) + '</span>'}</p>`;
  }
  function panel(id) {
    const it = I[id];
    let h = '';
    const keyId = id => /^[0-9A-Z]{6}$/.test(id) ? '' : `<span class="mono">${esc(id)}</span> `;   // WI-062: product-tree keys only in hovers
    const head = (k, title, badges = '') => `<div class="pk">${esc(k)}${badges}</div><h2 class="pid">${title}</h2>`;
    if (!it) return head('unknown', esc(id));
    if (it.k === 'el' || it.l1) {
      h += head(kindOf(it), `${keyId(id)}${esc(it.name)}`);
      const where = [];
      if (it.parent && I[it.parent]) where.push('part of ' + idl(it.parent, label(it.parent)));
      if (it.alloc) where.push('allocated to ' + idl(it.alloc));
      if (it.drawn && it.drawn !== id) where.push('drawn in ' + idl(it.drawn));
      if (where.length) h += `<p class="ppath">${where.join(' · ')}</p>`;
      h += stateRow(it) + threadRow(it);
      if (it.module) h += `<p class="plink">${modLink(id)}</p>`;
      else if (it.drives) h += `<p class="plink">driver of ${idl(it.drives)} · ${modLink(it.drives)}</p>`;
      else if (it.tk === 'pl-module') h += `<p class="plink muted">${glyph('none')} no module specification</p>`;
      h += sec('Function', it.function ? `<p class="ptext">${xref(it.function)}</p>` : '');
      h += sec('Interfaces', ifRows(it.l1ifs || it.ifs, id), [...new Set(it.l1ifs || it.ifs || [])].length);
      if (it.inside && it.inside.length) h += sec('Holds', chips(it.inside), it.inside.length);
      if (it.children && it.children.length && it.k !== 'el') h += sec('Parts', chips(it.children, c => idl(c, label(c))), it.children.length);
      else if (it.children && it.children.length) h += sec('Parts', chips(it.children), it.children.length);
      const cr = (it.clocks || []).concat(it.resets || [], it.syncs || []);
      h += sec('Clocks, resets, syncs', chips(cr), cr.length || undefined);
      if (it.methods && it.methods.length) h += sec('Driver methods', chips(it.methods, m => idl(m, m.split('.').slice(1).join('.') || m)), it.methods.length);
      if (it.values && it.values.length) h += sec('Values', dl(it.values.map(v => [v.profile, esc(v.value + (v.unit ? ' ' + v.unit : ''))])), it.values.length);
      h += sec('Flows', chips(it.flows), (it.flows || []).length || undefined, curm);
      h += sec('Allocated requirements', reqList(it.reqs), (it.reqs || []).length || undefined, curm);
      if (it.sources) h += sec('Sources', srcList(it.sources), it.sources.length || undefined);
      h += `<p class="pbasis">${esc(it.file || '')}${it.k === 'pt-el' ? ' · ' + esc(M.files.tree) : ''}</p>`;
    } else if (it.k === 'pt-el' || it.k === 'pt-ext') {
      h += head(kindOf(it), esc(it.name));
      h += `<p class="ppath"><span class="mono">${esc(id)}</span>${it.parent ? ' · part of ' + idl(it.parent, label(it.parent)) : ''}${it.owner ? ' · owner ' + esc(it.owner) : ''}</p>`;
      h += threadRow(it);
      if (it.note) h += `<p class="ptext">${xref(it.note)}</p>`;
      if (it.children && it.children.length) h += sec('Parts', chips(it.children, c => idl(c, label(c))), it.children.length);
      h += sec('Interfaces', ifRows(it.ifs, id), it.ifs.length);
      h += sec('Sources', srcList(it.sources), it.sources.length || undefined);
      h += `<p class="pbasis">${esc(M.files.tree)} · ${esc(id)}</p>`;
    } else if (it.k === 'pt-if' || it.k === 'if') {
      h += head(kindOf(it), it.k === 'pt-if' ? `${keyId(id)}${esc(it.name)}` : `<span class="mono">${esc(id)}</span>`);
      h += dl([['ends', it.ends.map(e => idl(e, label(e))).join(' — ')], ['delegated to', (it.deleg || []).map(e => idl(e, label(e))).join(', ')],
        ['drawn as', it.k === 'if' ? esc(CAT[it.cat] || it.cat) : '']]);
      if (it.k === 'pt-if') h += sec('Flow items', '<ul class="plist">' + it.flow.map(f => `<li><span class="fk ${esc(f.kind)}">${esc(f.kind)}</span> ${esc(f.item)}</li>`).join('') + '</ul>', it.flow.length);
      else h += sec('Flow items', '<ul class="plist">' + it.items.map(f => `<li>${xref(f)}</li>`).join('') + '</ul>', it.items.length);
      if (it.methods && it.methods.length) h += sec('Methods carried', chips(it.methods, m => idl(m)), it.methods.length);
      if (it.reqs) h += sec('Allocated requirements', reqList(it.reqs), it.reqs.length || undefined);
      const os = D.scen.filter(s => JSON.stringify(s.steps).includes('"' + id + '"')).map(s => s.id);
      h += sec('Crossed in flows', chips(os), os.length || undefined);
      if (it.sources) h += sec('Sources', srcList(it.sources), it.sources.length || undefined);
      h += `<p class="pbasis">${esc(it.k === 'pt-if' ? M.files.tree : it.file)} · ${esc(id)}</p>`;
    } else if (it.k === 'bundle') {
      h += head('interfaces drawn as one line', `${it.members.length} interfaces`);
      h += ifRows(it.members, null);
    } else if (it.k === 'clock' || it.k === 'reset' || it.k === 'sync') {
      h += head(it.k, `<span class="mono">${esc(id)}</span>`);
      h += dl([['source', idl(it.source, label(it.source))], ['consumers', it.consumers.map(c => { const b = c.split('.')[0]; return idl(b, c); }).join(', ')],
        ['frequency', it.freq ? esc(it.freq + (it.unit ? ' ' + it.unit : '')) : '']]);
      h += `<p class="ptext">${xref(it.note)}</p><p class="pbasis">${esc(it.file)} · ${it.k}s · ${esc(id)}</p>`;
    } else if (it.k === 'method') {
      h += head('driver method', `<span class="mono">${esc(id)}</span>`);
      h += `<p class="ppath">of ${idl(it.element)}${M.modules.includes(it.element) ? ' · ' + modLink(it.element, id) : ''}${it.via ? ' · over ' + idl(it.via) : ''}</p><p class="ptext">${esc(it.purpose)}</p>`;
      h += dl(it.params.map(p => [p.name, xref(p.range || '')]).concat([['precondition', xref(it.pre)], ['completion', xref(it.done)]]));
      h += `<p class="pbasis">${esc(it.file)} · methods · ${esc(id)}</p>`;
    } else if (it.k === 'sd') {
      h += head('system decision · ' + it.status, `<span class="mono">${esc(id)}</span>`);
      h += dl([['question', esc(it.q)], ['choice', xref(it.choice)]]);
      h += `<p class="pbasis">${esc(it.file)} · decisions · ${esc(id)}</p>`;
    } else if (it.k === 'iss') {
      const q = ISS[id];
      h += head('issue', `<span class="mono">${esc(id)}</span>`, ` <span class="badge st-${esc(q.status.split(' ')[0])}">${esc(q.status)}</span>`);
      h += `<p class="ptext">${esc(q.q)}</p><p class="pbasis">${esc(q.file)} · ${esc(id)}</p>`;
    } else if (it.k === 'os') {
      const s = D.scen.find(x => x.id === id);
      h += head((s.level || 'flow') + ' · ' + (s.thread ? 'thread ' + M.thread : 'other flows, not in the thread'), `<span class="mono">${esc(id)}</span> ${esc(s.name)}`);
      h += `<p class="pstate">${glyph(s.state)} flow <b>${esc(STW[s.state])}</b></p>`;
      h += dl([['actor', s.actor ? idl(s.actor, label(s.actor)) : ''], ['trigger', esc(s.trigger)], ['outcome', esc(s.outcome)],
        ['invoked by', s.invokedBy.map(x => idl(x)).join(' ')], ['on a failed call', esc(s.fail || '')]]);
      h += `<p><button type="button" class="pplay" data-play="${esc(id)}">Play ${esc(id)} · ${s.steps.length} steps</button></p>`;
      h += sec('Satisfies', reqList(s.satisfies), s.satisfies.length || undefined);
      h += `<p class="pbasis">${esc(M.files.l1)} · ${s.level === 'subfunction' ? 'subfunctions' : 'flows'} · ${esc(id)}; name: ${esc(M.files.opscon)}</p>`;
    } else if (it.k === 'nos') {
      h += head('operational scenario · thread ' + M.thread, `<span class="mono">${esc(id)}</span> ${esc(it.name)}`);
      h += `<p class="pstate">${glyph('none')} <b>no flow in system architecture</b></p><p class="pbasis">${esc(M.files.thread)} selects it; ${esc(M.files.l1)} holds no flow ${esc(id)}</p>`;
    } else if (it.k === 'v1') {
      h += head('released thread v1 · ' + it.what, `<span class="mono">${esc(id)}</span> ${esc(it.name)}`);
      h += `<p class="pstate">${glyph('released')}<span class="obk"></span> released, older baseline: ${esc(M.relTag)}, ${M.relSince} commits changed ${esc(M.basePath)}/ since</p>`;
      h += dl([['system architecture today', it.now ? idl(it.now) : (it.what === 'operational scenario' ? '' : '<span class="muted">not in system architecture</span>')],
        ['steps', it.steps ? String(it.steps) : ''], ['items', (it.items || []).map(esc).join('<br>')]]);
      h += `<p class="pbasis">${esc(it.what === 'operational scenario' ? M.files.relScen : M.files.rel)} · ${esc(id)}</p>`;
    }
    return `<div class="pbody">${h}</div>`;
  }
  // #<id> opens the item where it is drawn
  function viewOf(id) {
    const it = I[id];
    if (!it) return null;
    if (V['L3:' + id]) return 'L3:' + id;
    if (it.k === 'pt-ext' || id === SOI) return 'CONTEXT';
    if (it.k === 'pt-el' && V[SOI].nodes.some(n => n.id === id)) return SOI;
    if (it.k === 'el' && it.drawn && V['L3:' + it.drawn]) return 'L3:' + it.drawn;
    if (it.k === 'el' && it.group) return L2;
    if (it.k === 'pt-if' || it.k === 'bundle') return Object.keys(V).find(v => V[v].edges.some(e => e.id === id)) || null;
    if (it.k === 'if') return [L2].concat(Object.keys(V)).find(v => V[v].edges.some(e => e.id === id)) || null;
    return null;
  }
  function open(id) {
    const it = I[id];
    if (!it) return;
    if (it.k === 'os') { loadScenario(id, false); select(id, true); return; }
    const target = viewOf(id);
    if (target && target !== cur) goView(target, () => select(id, true));
    else select(id, true);
  }
  document.addEventListener('click', ev => {
    const a = ev.target.closest && ev.target.closest('a[data-go]');
    if (a) { ev.preventDefault(); history.replaceState(null, '', '#' + a.dataset.go); open(a.dataset.go); return; }
    const b = ev.target.closest && ev.target.closest('[data-play]');
    if (b) loadScenario(b.dataset.play, true);
  });
  window.addEventListener('hashchange', () => open(decodeURIComponent(location.hash.slice(1))));
  document.addEventListener('mouseover', ev => {
    const a = ev.target.closest && ev.target.closest('.rail a.id[data-go]');
    if (!a) return;
    const id = a.dataset.go, v = V[cur];
    const d = drawnIn(v, id);
    if (d) focus({ node: d }); else if (v.edges.some(e => e.id === id)) focus({ edge: id });
  });
  document.addEventListener('mouseout', ev => { if (ev.target.closest && ev.target.closest('.rail a.id[data-go]')) unfocus(); });

  /* ------------------------------------------------------------------ flows */
  function scenList() {
    const row = s => `<li><button type="button" data-play="${esc(s.id)}" title="${esc(s.id)} · ${esc(s.name)} · ${s.steps.length} steps">${glyph(s.state)}<span class="osn">${esc(s.name)}</span></button></li>`;   // WI-062: name only; identifier and steps in the hover
    const inT = M.threadSel.map(x => D.scen.find(s => s.id === x) || { id: x, missing: true });
    const out = D.scen.filter(s => !s.thread);
    // WI-062: grouped by the summary goal of level 0 that first calls the flow, subfunctions last; not an execution order
    const GLx = (D.l0 && D.l0.goals) || {}, sums = Object.values(GLx).filter(g => g.level === 'summary');
    const users = sums.flatMap(g => g.invokes.filter(x => GLx[x] && GLx[x].level !== 'subfunction'));
    const subOrder = [...new Set(users.flatMap(x => (GLx[x] || {}).invokes || []))];
    const groupOf = id => {
      const g = GLx[id];
      if (!g || g.level === 'subfunction') return ['subfunctions (called by the goals above)', 1e6 + (subOrder.indexOf(id) + 1 || 999)];
      const k = sums.findIndex(x => x.invokes.includes(id));
      return k < 0 ? ['other', 2e6] : [sums[k].name, k * 1000 + sums[k].invokes.indexOf(id)];
    };
    const ordered = inT.map(s => [s, ...groupOf(s.id)]).sort((a, b) => a[2] - b[2]);
    let h = `<div class="pbody"><div class="pk">thread ${esc(M.thread)} ${glyph(M.threadState)} ${esc(M.threadState)}</div>` +
      `<p class="pnote muted">Grouped by goal, not in order of execution.</p>`;
    let grp = null;
    for (const [s, g] of ordered) {
      if (g !== grp) { h += (grp === null ? '' : '</ol>') + `<div class="osg">${esc(g)}</div><ol class="oslist">`; grp = g; }
      h += s.missing ? `<li><button type="button" data-go="${esc(s.id)}" class="nofl" title="${esc(s.id)} · ${esc(M.opsName[s.id] || '')} · no flow">${glyph('none')}<span class="osn">${esc(M.opsName[s.id] || '')}</span></button></li>` : row(s);
    }
    h += `</ol><div class="pk">other flows, not in the thread</div><ol class="oslist">`;
    for (const s of out) h += row(s);
    h += `</ol><div class="legend sm">${['approved', 'candidate', 'none'].map(s => `<span class="lg">${glyph(s)}${STW[s]}</span>`).join('')}</div>` +
      `<p class="pbasis">${esc(M.files.l1)} flows and subfunctions · ${esc(M.files.thread)} · v1: ${esc(M.files.relScen)}</p></div>`;
    rail.scen.innerHTML = h;
    rail.scen.querySelectorAll('button.nofl').forEach(b => b.onclick = () => select(b.dataset.go));
  }
  const ic = d => `<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="${d}"/></svg>`;
  const ICON = { first: ic('M2 2h2v10H2zM13 2v10L5 7z'), prev: ic('M11 2v10L3 7z'), play: ic('M3 2v10l9-5z'), pause: ic('M3 2h3v10H3zM8 2h3v10H8z'), next: ic('M3 2v10l8-5z M11 2h2v10h-2z') };
  function loadScenario(id, autoplay) {
    stopTimer();
    const s = D.scen.find(x => x.id === id);
    if (!s) return;
    play = { s, i: -1, timer: null };
    tab('scen');
    rail.scen.classList.add('isplayer');
    rail.scen.innerHTML = `<div class="pbody player">
      <div class="phead"><button type="button" class="pback" id="osback" title="All flows">‹</button>
        <div><div class="pk">${glyph(s.state)} ${esc(STW[s.state])} · ${esc(s.level)}</div><h2 class="pid"><span class="mono">${esc(s.id)}</span> ${esc(s.name)}</h2></div></div>
      <div class="ctrl" role="group" aria-label="Player">
        <button type="button" id="p-first" title="First step" aria-label="First step">${ICON.first}</button>
        <button type="button" id="p-prev" title="Previous step (←)" aria-label="Previous step">${ICON.prev}</button>
        <button type="button" id="p-play" title="Play or pause (space)" aria-label="Play">${ICON.play}</button>
        <button type="button" id="p-next" title="Next step (→)" aria-label="Next step">${ICON.next}</button>
        <span class="pos mono" id="p-pos"></span></div>
      <div class="seqwrap" id="seqwrap"></div>
      <div class="stepcap" id="stepcap"></div>
    </div>`;
    $('#osback').onclick = () => { stopTimer(); play = null; clearLight(); rail.scen.classList.remove('isplayer'); scenList(); };
    $('#p-first').onclick = () => { stopTimer(); stepTo(0); };
    $('#p-prev').onclick = () => { stopTimer(); stepTo(play.i - 1); };
    $('#p-next').onclick = () => { stopTimer(); stepTo(play.i + 1); };
    $('#p-play').onclick = toggle;
    seq(s);
    const go = () => { stepTo(0); if (autoplay) start(); };
    if (cur !== L2) goView(L2, go); else go();
  }
  function start() { if (!play) return; stopTimer(); $('#p-play').innerHTML = ICON.pause; $('#p-play').setAttribute('aria-label', 'Pause');
    if (play.i >= play.s.steps.length - 1) stepTo(0);
    play.timer = setInterval(() => { if (play.i >= play.s.steps.length - 1) { stopTimer(); return; } stepTo(play.i + 1); }, 1700); }
  function stopTimer() { if (play && play.timer) { clearInterval(play.timer); play.timer = null; } const b = $('#p-play'); if (b) { b.innerHTML = ICON.play; b.setAttribute('aria-label', 'Play'); } }
  function toggle() { if (!play) return; if (play.timer) stopTimer(); else start(); }
  function stepTo(i) {
    if (!play) return;
    const n = play.s.steps.length;
    i = Math.max(0, Math.min(n - 1, i));
    play.i = i;
    $('#p-pos').textContent = `${i + 1} / ${n}`;
    document.querySelectorAll('#seqwrap .srow').forEach(r => r.classList.toggle('on', +r.dataset.i === i));
    const row = document.querySelector(`#seqwrap .srow[data-i="${i}"]`);
    if (row) {
      const w = $('#seqwrap'), rr = row.getBoundingClientRect(), wr = w.getBoundingClientRect();
      if (rr.top < wr.top || rr.bottom > wr.bottom) w.scrollTop += rr.top - wr.top - wr.height / 3;
      const st = play.s.steps[i], xs = [st.from, st.to].filter(Boolean).map(x => seqX[x]).filter(x => x !== undefined);
      if (xs.length) {            // the least scroll that shows the whole message (the arrow and its label); to the left end when it fits there
        const lo = Math.min(...xs) - 60, hi = Math.max(...xs) + 60;
        if (hi - w.clientWidth <= 0) w.scrollLeft = 0;
        else if (lo < w.scrollLeft || hi > w.scrollLeft + w.clientWidth) w.scrollLeft = Math.max(0, Math.min(lo, hi - w.clientWidth));
      }
    }
    caption(play.s.steps[i], i);
    light(true);
  }
  function caption(st, i) {
    const what = st.k === 'call' ? idl(st.t, st.t) : st.k === 'invoke' ? 'invokes ' + idl(st.t) : st.k === 'wait' ? 'waits: ' + xref(st.t) : esc(st.t);
    const args = st.args ? ' <span class="mono args">(' + Object.entries(st.args).map(([k, v]) => `${esc(k)}: ${esc(v)}`).join(', ') + ')</span>' : '';
    const via = st.legs && st.legs.length ? `<div class="via">via ${st.legs.map((x, k) => x ? idl(x) : `<span class="muted">${esc(st.hops[k])} runs on ${esc(st.hops[k + 1])}</span>`).join(' → ')}${st.how === 'stated' ? ' <span class="muted">(the interface lists the method)</span>' : st.how === 'path' || st.how === 'method' ? ' <span class="muted">(path from the model)</span>' : ''}</div>` : st.how === 'unstated' ? '<div class="via muted">path not stated</div>' : '';
    const via2 = st.how === 'partial' ? `<div class="via">via ${idl(st.legs[1])} <span class="muted">(the interface lists the method)</span>; <span class="muted">${esc(label(st.hops[0]))} to ${esc(label(st.hops[1]))}: path not stated</span></div>` : via;
    const alts = (st.alt || []).map(a => `<div class="when">alt · ${esc(a.when)}</div>`).join('');
    const rq = st.traces.filter(t => R[t]), other = st.traces.filter(t => !R[t]);   // WI-062: requirements by text, keys in the hover
    const tr = st.traces.length ? (rq.length ? reqList(rq) : '') + (other.length ? `<div class="chips trc">${other.map(t => I[t] ? idl(t) : `<span class="mono muted">${esc(t)}</span>`).join('')}</div>` : '') : '';
    $('#stepcap').innerHTML = `<div class="sc-h"><span class="stepbig mono">${i + 1}</span><span class="sc-who">${idl(st.from, label(st.from))}${st.to ? ' → ' + idl(st.to, label(st.to)) : ''}</span></div><div class="sc-act">${what}${args}</div>${via2}${alts}${tr}`;
  }
  function clearLight() { svg.classList.remove('play'); svg.querySelectorAll('.on').forEach(x => x.classList.remove('on')); svg.querySelectorAll('.pulse').forEach(x => x.remove()); }
  function light(pulse) {
    clearLight();
    if (!play || play.i < 0) return;
    const st = play.s.steps[play.i], v = V[cur];
    svg.classList.add('play');
    const nodes = new Set(), edges = new Set(st.via || []), fars = new Set();
    for (const h of st.hops || []) { const d = drawnIn(v, h); if (d) nodes.add(d); else fars.add(h); }
    for (const e of v.edges) { const B = I[e.id]; if (B && B.k === 'bundle' && B.members.some(m => edges.has(m))) edges.add(e.id); }
    svg.querySelectorAll('.nd').forEach(x => x.classList.toggle('on', nodes.has(x.dataset.id)));
    svg.querySelectorAll('.ed,.cn,.cnt,.lb').forEach(x => x.classList.toggle('on', edges.has(x.dataset.id)));
    svg.querySelectorAll('.pt').forEach(x => x.classList.toggle('on', fars.has(x.dataset.far) || x.dataset.ids.split(' ').some(i => edges.has(i))));
    if (pulse && !reduce()) runPulse(st, v);
  }
  function runPulse(st, v) {   // a dot runs along the interfaces of the step, from the sender to the receiver
    let pts = [];
    const hops = st.hops || [];
    for (let k = 0; k < (st.legs || []).length; k++) {
      const f = st.legs[k];
      if (!f) continue;
      const e = v.edges.find(x => x.id === f); if (!e) continue;
      const from = drawnIn(v, hops[k]);
      let p = e.pts.slice();
      if (e.a !== from && (e.b === from || (e.far && e.a))) p.reverse();
      if (pts.length) { const a = pts[pts.length - 1], b = p[0]; if (Math.hypot(a[0] - b[0], a[1] - b[1]) > 1) pts.push(b); }
      pts = pts.concat(p);
    }
    if (pts.length < 2) return;
    const c = el('circle', { class: 'pulse', r: 7, cx: pts[0][0], cy: pts[0][1] }, svg);
    const L = []; let tot = 0;
    for (let i = 0; i < pts.length - 1; i++) { const l = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]); L.push(l); tot += l; }
    const t0 = performance.now(), ms = Math.min(1200, 350 + tot * 0.45);
    const tick = now => {
      if (!c.isConnected) return;
      let d = Math.min(1, (now - t0) / ms) * tot, i = 0;
      while (i < L.length - 1 && d > L[i]) { d -= L[i]; i++; }
      const k = L[i] ? Math.min(1, d / L[i]) : 0;
      c.setAttribute('cx', pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k); c.setAttribute('cy', pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k);
      if (now - t0 < ms) requestAnimationFrame(tick); else c.classList.add('done');
    };
    requestAnimationFrame(tick);
  }
  // the sequence diagram: one lane per lifeline, wide enough for the longest lifeline name on two staggered rows; the rail
  // does not widen (the diagram beside it keeps its size), so with many lifelines the diagram scrolls sideways, follows
  // the active message, and shows that message in full over the others
  let seqX = {};
  const CW = 7.3;                                       // width of a character of the 12 px mono text
  function seq(s) {
    const wrap = $('#seqwrap');
    const L = s.lifelines.slice();
    for (const st of s.steps) for (const x of [st.from, st.to]) if (x && !L.includes(x)) L.push(x);
    const n = L.length, names = L.map(label);
    const need = Math.max(...names.map(t => t.length)) * CW + 14;
    // as wide as the rail allows, never narrower than the longest name needs (two staggered rows): beyond that it scrolls
    const lane = Math.max(need / 2 + 4, (wrap.clientWidth - 32) / n), W = 8 + lane * n, X = i => 4 + lane * (i + 0.5);
    seqX = {}; L.forEach((l, i) => seqX[l] = X(i));
    const head = 52, rh = 28;
    const H = head + s.steps.length * rh + 12;
    const o = [`<svg class="seq" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Sequence diagram of ${esc(s.id)}">`];
    L.forEach((l, i) => {
      const y = i % 2 ? 38 : 16, t = names[i], tw = t.length * CW;
      const tx = Math.max(4 + tw / 2, Math.min(W - 4 - tw / 2, X(i)));
      o.push(`<g class="lane"><line x1="${X(i)}" y1="${y + 4}" x2="${X(i)}" y2="${H - 4}"/><a href="#${esc(l)}" data-go="${esc(l)}"><title>${esc(l)}</title><text class="mono ll" x="${tx}" y="${y}" text-anchor="middle">${esc(t)}</text></a></g>`);
    });
    s.steps.forEach((st, i) => {
      const y = head + i * rh + rh / 2 + 4;
      const a = L.indexOf(st.from), b = st.to ? L.indexOf(st.to) : -1;
      const full = st.k === 'wait' ? 'wait: ' + st.t : st.t;
      const t = st.k === 'call' ? st.t.split('.').slice(-1)[0] : st.k === 'invoke' ? st.t : st.k === 'wait' ? 'wait' : st.t;
      const span = b >= 0 ? Math.abs(b - a) * lane : lane * 2;
      const mx = Math.floor(Math.max(span, lane) / CW);
      const tt = t.length > mx ? t.slice(0, mx - 1) + '…' : t;
      const fw = full.length * CW + 12, flen = Math.min(fw, W - 4);
      o.push(`<g class="srow" data-i="${i}"><rect class="hit" x="0" y="${y - rh / 2 - 2}" width="${W}" height="${rh}"/>`);
      let cxm, lblY, anchor = 'middle';
      if (b >= 0 && b !== a) {
        const x1 = X(a), x2 = X(b), dir = x2 > x1 ? 1 : -1;
        o.push(`<line class="msg${st.k === 'reply' ? ' reply' : ''}" x1="${x1}" y1="${y + 3}" x2="${x2 - dir * 6}" y2="${y + 3}"/><path class="ah" d="M${x2} ${y + 3} l${-dir * 7} -4 v8 z"/>`);
        cxm = (x1 + x2) / 2; lblY = y - 3;
        o.push(`<text class="lbl short${st.k === 'call' ? ' mono' : ''}" x="${cxm}" y="${lblY}" text-anchor="middle">${esc(tt)}</text>`);
      } else {
        const x1 = X(Math.max(a, 0));
        o.push(`<rect class="${st.k === 'invoke' ? 'ref' : 'wait'}" x="${x1 - 6}" y="${y - 6}" width="12" height="14"/><text class="lbl short it" x="${x1 + 12}" y="${y + 5}">${esc(tt)}</text>`);
        cxm = x1 + 12; lblY = y + 5; anchor = 'start';
      }
      // the same text in full, shown only on the active row, over a plate, kept inside the diagram
      let fx = cxm;
      if (anchor === 'middle') fx = Math.max(4 + flen / 2, Math.min(W - 4 - flen / 2, cxm));
      else fx = Math.min(cxm, W - 4 - flen);
      const px = anchor === 'middle' ? fx - flen / 2 : fx - 4;
      o.push(`<rect class="fullp" x="${px}" y="${lblY - 14}" width="${flen}" height="19"/><text class="lbl full mono" x="${anchor === 'middle' ? fx : fx + 2}" y="${lblY}" text-anchor="${anchor === 'middle' ? 'middle' : 'start'}">${esc(full)}</text>`);
      o.push(`<text class="stepno" x="2" y="${y + 6}">${i + 1}</text>${st.alt ? `<text class="altm" x="${W - 4}" y="${y + 6}" text-anchor="end">alt</text>` : ''}</g>`);
    });
    o.push('</svg>');
    wrap.innerHTML = o.join('');
    wrap.querySelectorAll('.srow').forEach(r => {
      r.addEventListener('click', () => { stopTimer(); stepTo(+r.dataset.i); });
      r.addEventListener('mouseenter', ev => { const st = s.steps[+r.dataset.i]; showTip(ev, `<div class="tk"><b class="mono">${+r.dataset.i + 1}</b> ${esc(label(st.from))}${st.to ? ' → ' + esc(label(st.to)) : ''}</div><div class="ttext">${esc(st.k === 'wait' ? 'wait: ' + st.t : st.t)}</div>${(st.alt || []).map(a => `<div class="ttrace">alt · ${esc(a.when)}</div>`).join('')}`); });
      r.addEventListener('mousemove', moveTip);
      r.addEventListener('mouseleave', hideTip);
    });
  }

  /* ------------------------------------------------------------------ freshness, basis tooltips */
  const stale = $('#stale'), headRev = window.VIEWS_HEAD;
  if (stale && ((headRev && headRev.rev && headRev.rev !== document.body.dataset.rev) || /[?&]stale\b/.test(location.search))) {
    stale.hidden = false;
    $('#stale-detail').textContent = headRev && headRev.rev !== document.body.dataset.rev
      ? 'Built from ' + document.body.dataset.rev.slice(0, 7) + '; the project is now at ' + headRev.rev.slice(0, 7) + '.'
      : 'Preview of the banner (?stale in the address).';
  }
  document.querySelectorAll('[data-basis]').forEach(e => {
    e.addEventListener('mouseenter', ev => showTip(ev, `<div class="mono">${esc(e.dataset.basis)}</div>`));
    e.addEventListener('mousemove', moveTip); e.addEventListener('mouseleave', hideTip);
  });

  /* ------------------------------------------------------------------ start */
  lensBar();
  scenList();
  render('CONTEXT');
  setVB(viewFit('CONTEXT'));
  if (location.hash.length > 1) open(decodeURIComponent(location.hash.slice(1)));
  window.SYSUI = { go: v => goView(v), cur: () => cur, zoomIn: id => { const n = V[cur].nodes.find(x => x.id === id); if (n && n.to) zoomIn(n.id, n.to, n); }, zoomOut: () => zoomOut(),
    busy: () => busy, play: () => play && { id: play.s.id, i: play.i, n: play.s.steps.length, running: !!play.timer }, open, stepTo: i => stepTo(i), lens: k => { lens = k; lensBar(); render(cur); setVB(vb); } };
  /* ------------------------------------------------------------------ level 0: the operational concept (WI-050 A1.1)
     The system of interest as a black box with its actors (markup laid out by opscon.py); an actor opens its goal tree; a goal with a
     flow links to it. Level 0 is the first view; the context view below it is system architecture. */
  (function level0() {
    const L0 = D.l0, box = document.getElementById('l0');
    if (!L0 || !box) return;
    const GL = L0.goals, LVW = { summary: 'summary goal', 'user-goal': 'user goal', subfunction: 'subfunction' };
    const LEVEL5 = ['operational concept', 'context', 'card', 'RFSoC', 'element'];
    let on = false, tree = null;
    function paint() {
      box.hidden = !on;
      box.querySelector('#l0ctx').hidden = !!tree;
      box.querySelectorAll('.l0tree').forEach(t => { t.hidden = t.dataset.tree !== tree; });
      chrome();
    }
    function show(actor) {
      hideTip();
      if (!on && cur !== 'CONTEXT') { goView('CONTEXT', () => { on = true; tree = actor || null; paint(); }); return; }
      on = true; tree = actor || null; paint();
    }
    function hide() { if (!on) return; on = false; tree = null; hideTip(); paint(); }
    const chrome1 = chrome;
    chrome = function () {
      chrome1();
      const crumbs = document.getElementById('crumbs');
      const li = document.createElement('li'), a = document.createElement('a');
      a.textContent = 'Operational concept';
      if (on) a.setAttribute('aria-current', 'location');
      else { a.href = '#'; a.onclick = ev => { ev.preventDefault(); show(); }; }
      li.appendChild(a);
      if (on) {
        crumbs.innerHTML = ''; crumbs.appendChild(li);
      } else crumbs.insertBefore(li, crumbs.firstChild);
      const lv = on ? 0 : V[cur].level + 1;
      document.getElementById('lvl').innerHTML = LEVEL5.map((l, i) => `<button type="button" class="lv${i === lv ? ' on' : ''}" data-lv="${i}"${i === 4 && lv < 3 ? ' disabled title="select an element at level 3 first"' : ''}>${i} ${esc(l)}</button>`).join('');
      document.getElementById('zout').disabled = on ? true : (!V[cur].parent && cur !== 'CONTEXT');
      const here = crumbs.querySelector('[aria-current]'), h1 = document.getElementById('sxh1');   // A1.2: the heading names the view shown
      if (h1 && here) h1.textContent = here.textContent;
      const DESC = [   // WI-062: what the view shows, in SE terms (one line per level)
        'Operational concept (ISO/IEC/IEEE 29148): the card as a black box, the actors that use it and the goals each actor has, with the flows that realize them.',
        'System context: the card (system of interest) and every external element it connects to, with the interfaces between them.',
        'System architecture, first level: the parts of the card and the interfaces between them.',
        'Inside the RFSoC: the software components on the processing system (PS) and the blocks of the programmable logic (PL).',
        'One system element: its interfaces, its methods and the flows that use it; a PL module opens its module page.'];
      const de = document.getElementById('sxdesc'); if (de) de.textContent = DESC[lv] || '';
      if (on) {
        document.getElementById('zin').disabled = false;
        document.querySelector('.sxbar-fill').textContent = tree ? 'goals: hover' : 'actors: click';
        document.getElementById('legend').innerHTML = '<span class="lg"><span class="lgb ext"></span>actor</span><span class="lg"><span class="lgb soi"></span>system of interest, black box</span>' +
          `<span class="lgsep"></span><span class="lg muted" data-basis="${esc(L0.basis)}">operational concept</span>`;
      }
    };
    const zo = document.getElementById('zout'), zi = document.getElementById('zin');
    const zo1 = zo.onclick, zi1 = zi.onclick;
    zo.onclick = () => { if (!on && cur === 'CONTEXT' && !busy) show(); else zo1(); };
    zi.onclick = () => { if (on) { if (tree) { tree = null; paint(); } else hide(); } else zi1(); };
    // WI-062: the level names are buttons: zoom out or in, one level at a time, until the level clicked
    const lvNow = () => on ? 0 : V[cur].level + 1;
    function goLevel(k, n = 0) {
      const lv = lvNow();
      if (lv === k || n > 5) return;
      if (busy) { setTimeout(() => goLevel(k, n), 150); return; }
      (k < lv ? zo : zi).onclick();
      let t = 0;
      const wait = () => { if (lvNow() !== lv && !busy) goLevel(k, n + 1); else if ((t += 100) < 3000) setTimeout(wait, 100); };
      setTimeout(wait, 100);
    }
    document.getElementById('lvl').addEventListener('click', ev => {
      const b = ev.target.closest('button[data-lv]');
      if (b && !b.disabled) goLevel(+b.dataset.lv);
    });
    box.addEventListener('wheel', ev => {
      ev.preventDefault();
      if (performance.now() - cool < 650 || Math.abs(ev.deltaY) < 2) return;
      cool = performance.now();
      if (ev.deltaY < 0 && !tree) hide();
    }, { passive: false });
    svg.addEventListener('wheel', ev => {
      if (on || busy || cur !== 'CONTEXT' || ev.deltaY <= 0 || performance.now() - cool < 650) return;
      cool = performance.now(); show();
    });
    box.addEventListener('click', ev => {
      const t = ev.target.closest('[data-actor]');
      if (t) { tree = t.dataset.actor; hideTip(); paint(); return; }
      if (ev.target.closest('.l0back')) { tree = null; hideTip(); paint(); return; }
      const f = ev.target.closest('a.l0fl[data-l0go]');
      if (f && f.getAttribute('href').startsWith('system.html#')) {
        ev.preventDefault(); const id = f.dataset.l0go;
        hide(); history.replaceState(null, '', '#' + id); open(id);
      }
    });
    document.addEventListener('click', ev => {
      if (on && !box.contains(ev.target) && ev.target.closest && ev.target.closest('a[data-go], [data-play]')) hide();
    }, true);
    window.addEventListener('hashchange', () => { if (I[decodeURIComponent(location.hash.slice(1))]) hide(); });
    window.addEventListener('keydown', ev => { if (on && tree && ev.key === 'Escape') { tree = null; paint(); } });
    // hover: the goal's card; what it calls and what calls it are lit
    const lines = (k, v) => `<div class="ttext"><span class="muted">${esc(k)}</span> ${esc(v)}</div>`;
    function goalTip(id) {
      const g = GL[id]; if (!g) return '';
      const calls = g.invokes.map(x => (GL[x] || {}).name || 'not stated');
      const by = Object.values(GL).filter(x => x.invokes.includes(id)).map(x => x.name);
      const fl = g.link ? (g.link.startsWith('system.html') ? 'played on this page (▶)' : 'on the software page (▶)') : 'no flow in system architecture';
      return `<div class="tk"><b>${esc(g.name)}</b></div><div class="tkind">${esc(LVW[g.level] || g.level)} · ${esc(g.actor)}</div>` +
        lines('trigger', g.trigger) + lines('outcome', g.outcome) +
        (g.situations.length ? lines('situations', g.situations.join(', ')) : '') +
        (calls.length ? lines('calls', calls.join('; ')) : '') + (by.length ? lines('called by', by.join('; ')) : '') +
        `<div class="ttrace">flow: ${esc(fl)}</div>`;
    }
    function actorTip(id) {
      const a = L0.actors.find(x => x.id === id); if (!a) return '';
      return `<div class="tk"><b>${esc(a.name)}</b></div><div class="tkind">actor</div>` +
        a.contexts.map(c => lines(c.situation, c.modes.join('; '))).join('') + '<div class="ttrace">click: its goals</div>';
    }
    function lit(id, onoff) {
      const down = new Set(), up = new Set();
      const walk = x => (GL[x] ? GL[x].invokes : []).forEach(y => { if (!down.has(y)) { down.add(y); walk(y); } });
      walk(id);
      Object.values(GL).forEach(x => { if (x.invokes.includes(id)) up.add(x.id); });
      box.querySelectorAll('.l0tree:not([hidden]) .l0g').forEach(e => {
        e.classList.toggle('l0hi', onoff && down.has(e.dataset.g));
        e.classList.toggle('l0up', onoff && up.has(e.dataset.g));
        e.classList.toggle('l0me', onoff && e.dataset.g === id);
      });
    }
    box.addEventListener('mouseover', ev => {
      const g = ev.target.closest('.l0g[data-g]'), a = ev.target.closest('.l0act');
      if (g) { showTip(ev, goalTip(g.dataset.g)); lit(g.dataset.g, true); }
      else if (a) showTip(ev, actorTip(a.dataset.actor));
    });
    box.addEventListener('mousemove', moveTip);
    box.addEventListener('mouseout', ev => {
      const g = ev.target.closest('.l0g[data-g], .l0act');
      if (g && !g.contains(ev.relatedTarget)) { hideTip(); lit('', false); }
    });
    window.SYSUI.l0 = { on: () => on, tree: () => tree, show, hide, open: a => { on = true; tree = a; paint(); } };
    if (location.hash.length > 1 && I[decodeURIComponent(location.hash.slice(1))]) { on = false; paint(); } else show();
  })();
})();
