/* Projections (WI-050 mock-up, iteration 2): the runtime of the requirements page.
   The page embeds window.REQ (built by build.py from the work products; counts and lists by traceability.py).
   Forward view: the strip of forward-traceability stages over the requirement tree (functional areas > stated
   requirements > subrequirements as nested blocks, a squarified treemap in the order of syr/config.yaml, the mark size
   fitted to the window). A stage is a lens on the tree and opens the list it counts (#stage-<key>); issues overlay.
   Backward view (#view-back): backward traceability per kind of item and the verification cross-reference matrix.
   A short card on hover; an item opens in place, in a panel beside the view, on click or on #<id>. No library, no URL. */
(function () {
  'use strict';
  var R = window.REQ, I = R.items;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var fig = $('#fig'), back = $('#back'), panel = $('#panel'), tip = $('#tip'), body = document.body;
  var REQK = { stated: 1, sub: 1, reworded: 1 };
  var KIND = { stated: 'Stated requirement', sub: 'Subrequirement', reworded: 'Subrequirement from prose', area: 'Functional area',
    element: 'Element', tp: 'Test point', issue: 'Issue', mreq: 'Module requirement', param: 'SYR parameter' };
  function kindName(k) { return k === 'allocated' ? 'traced to SYR' : k; }
  function issNo(i) { var m = /(\d+)/.exec(i); return m ? parseInt(m[1], 10) : 0; }
  function issSort(ids) { return ids.slice().sort(function (a, b) { return issNo(a) - issNo(b) || (a < b ? -1 : a > b ? 1 : 0); }); }
  var GL = {}; R.groups.forEach(function (g) { GL[g[0]] = g[1]; });
  /* stage -> the flag of a requirement it lights on the tree, and its colour */
  var LENS = { stated: 'stated', sub: 'leaf', split: 'split', prose: 'prose', allocated: 'a', specified: 's', implemented: 'i',
    verified: 'v', validated: 'w', pl: 'g-pl', ps: 'g-ps', rfsoc: 'g-rfsoc', outside: 'g-outside', issues: 'o' };
  var LENSC = { stated: '--ink', sub: '--ink', split: '--ink', prose: '--ink', allocated: '--st-a', pl: '--st-a', ps: '--st-a',
    rfsoc: '--st-a', outside: '--st-a', specified: '--st-s', implemented: '--st-i', verified: '--st-v', validated: '--st-v', issues: '--s-open' };
  var STAGE = { stated: 'stated', sub: 'subrequirements', split: 'split', prose: 'from prose', allocated: 'allocated',
    specified: 'specified', implemented: 'implemented', verified: 'verified', validated: 'validated', issues: 'open issues',
    derived: 'derived', mreq: 'module requirements', pl: 'allocated · PL', ps: 'allocated · PS', rfsoc: 'allocated · RFSoC other',
    outside: 'allocated · outside the RFSoC' };

  function h(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function shortSid(s) { var p = window.REQ.sid_prefix || ''; return (s || '').indexOf(p) === 0 ? s.slice(p.length) : (s || ''); }
  function label(id) {     // visible names: requirement identifier, statement, name; the 6-character keys stay in the hover only
    var it = I[id];
    if (!it) return id;
    if (it.k === 'stated' && it.sid) return it.sid;
    if (it.k === 'sub' || it.k === 'reworded') return clip(stmt(it), 56);
    if ((it.k === 'element' || it.k === 'param' || it.k === 'area') && it.name) return clip(it.name, 48);
    return id;
  }
  function link(id, cls) {
    var it = I[id];
    if (!it) return '<span class="mono">' + h(id) + '</span>';
    return '<a class="id ' + (cls || '') + ' k-' + it.k + (label(id) !== id ? ' nm' : '') + '" href="#' + encodeURIComponent(id) + '" data-id="' + h(id) + '">' + h(label(id)) + '</a>';
  }
  function plainId(id, t) { return '<span class="mono pid0"' + (t ? ' data-t="' + h(t) + '"' : '') + '>' + h(id) + '</span>'; }
  function stmt(it) {
    var t = it.text || '';
    if (it.when) t = (it.text ? 'when ' + it.when + ': ' + it.text : 'when ' + it.when);
    return t;
  }
  function clip(s, n) { s = String(s || ''); return s.length <= n ? s : s.slice(0, n - 1).replace(/\s+\S*$/, '') + ' …'; }
  function flags(it) { return ' ' + (it.f || '') + ' '; }
  function has(it, f) { return flags(it).indexOf(' ' + f + ' ') >= 0; }
  function descend(id, out) { out = out || []; var it = I[id]; out.push(id); (it.subs || []).forEach(function (c) { descend(c, out); }); (it.rw || []).forEach(function (c) { out.push(c); }); return out; }
  function areaReqs(a) { var out = []; I[a].rows.forEach(function (r) { descend(r, out); }); return out; }
  // the subrequirements of an area as the strip counts them (leaves; a group is not counted): the overview's total
  function areaLeaves(a) { return areaReqs(a).filter(function (r) { return has(I[r], 'leaf'); }).length; }

  /* ------------------------------------------------------------------ figure: DOM */
  function markHTML(id) {
    var it = I[id];
    var grp = it.subs && it.subs.length;
    var cls = 'm' + (it.k === 'reworded' ? ' rw' : '') + (grp ? ' grp' : '') + (it.depth > 1 ? ' d' + Math.min(it.depth, 4) : '');
    var m = '<span class="' + cls + '" id="' + h(id) + '" data-id="' + h(id) + '" data-f="' + h(it.f || '') + '"></span>';
    if (grp) return '<span class="g">' + m + it.subs.map(markHTML).join('') + '</span>';
    return m;
  }
  function unitsOf(id) {   // the room of the marks of a tile, in units of one full-size mark
    var it = I[id], w = 0;
    function walk(c) { var x = I[c]; w += [0, 1, 0.5, 0.32, 0.24][Math.min(x.depth, 4)] + (x.subs && x.subs.length ? 0.35 : 0); (x.subs || []).forEach(walk); }
    (it.subs || []).forEach(walk);
    return w + (it.rw || []).length;
  }
  var model = [];
  R.areas.forEach(function (a) {
    var rows = I[a].rows.slice().sort(function (x, y) { return unitsOf(y) - unitsOf(x); });   // largest first: squarified tiles
    model.push({ id: a, rows: rows, units: rows.map(unitsOf) });
  });
  fig.innerHTML = model.map(function (A) {
    var it = I[A.id];
    return '<section class="ar" id="' + h(A.id) + '" data-id="' + h(A.id) + '"><header class="arh" data-id="' + h(A.id) + '">' +
      '<span class="arn">' + h(it.name === 'none' ? 'none (no functional area)' : it.name) + '</span></header><div class="arb">' +
      A.rows.map(function (r) {
        var x = I[r];
        return '<div class="st' + (x.status === 'rejected' ? ' rej' : '') + '" id="' + h(r) + '" data-id="' + h(r) + '" tabindex="0" data-f="' + h(x.f || '') + '">' +
          '<div class="sth" data-id="' + h(r) + '"><a class="sid" href="#' + h(r) + '" tabindex="-1">' + h(shortSid(x.sid) || r) + '</a></div><div class="marks">' +
          (x.subs || []).map(markHTML).join('') + (x.rw || []).map(markHTML).join('') + '</div></div>';
      }).join('') + '</div></section>';
  }).join('');

  /* the SYR parameters: one mark and one anchor per identifier; text on hover and click only */
  // WI-062 r2: a parameter allocated to an element is filled; the count of each beside the row title
  $('#parm').innerHTML = (R.params || []).map(function (id) { var a = I[id] && I[id].alloc && I[id].alloc.length; return '<span class="pm' + (a ? ' pa' : '') + '" id="' + h(id) + '" data-id="' + h(id) + '" tabindex="0"></span>'; }).join('');
  (function () { var n = (R.params || []).filter(function (id) { return I[id] && I[id].alloc && I[id].alloc.length; }).length, e = $('.rqparh');
    if (e) e.insertAdjacentHTML('beforeend', ' <span class="muted">· <span class="num">' + n + '</span> allocated</span>'); })();

  /* ------------------------------------------------------------------ figure: layout (squarified, input order kept) */
  function worst(row, side) {
    var s = 0, mx = 0, mn = Infinity;
    row.forEach(function (a) { s += a; mx = Math.max(mx, a); mn = Math.min(mn, a); });
    return Math.max(side * side * mx / (s * s), (s * s) / (side * side * mn));
  }
  function squarify(vals, x, y, w, hh) {
    var tot = vals.reduce(function (a, b) { return a + b; }, 0), sc = w * hh / tot;
    var ar = vals.map(function (v) { return v * sc; }), out = [], i = 0;
    while (i < ar.length) {
      var side = Math.min(w, hh), row = [ar[i]], best = worst(row, side), j = i + 1;
      while (j < ar.length) { var c = row.concat(ar[j]), wc = worst(c, side); if (wc <= best) { row = c; best = wc; j++; } else break; }
      var s = row.reduce(function (a, b) { return a + b; }, 0);
      if (j === ar.length) s = Math.max(s, 1e-9);
      if (w >= hh) { var cw = j === ar.length ? w : s / hh, yy = y; for (var k = i; k < j; k++) { var hk = ar[k] / s * hh; out[k] = { x: x, y: yy, w: cw, h: hk }; yy += hk; } x += cw; w -= cw; }
      else { var rh = j === ar.length ? hh : s / w, xx = x; for (var k2 = i; k2 < j; k2++) { var wk = ar[k2] / s * w; out[k2] = { x: xx, y: y, w: wk, h: rh }; xx += wk; } y += rh; hh -= rh; }
      i = j;
    }
    return out;
  }
  // fallback when squarified tiles are too narrow for their identifiers: rows (shelves) of tiles; every tile gets its
  // minimum width (need / k, in the unscaled coordinates), the rest of the row goes by weight; row heights by weight
  function shelves(ws, need, bw, bh, k) {
    var rows = [], cur = [], sum = 0, out = [], y = 0, tot = 0;
    ws.forEach(function (w, j) {
      var nj = need[j] / k;
      if (cur.length && sum + nj > bw) { rows.push(cur); cur = []; sum = 0; }
      cur.push(j); sum += nj;
    });
    if (cur.length) rows.push(cur);
    var rw = rows.map(function (r) { return r.reduce(function (a, j) { return a + ws[j]; }, 0) / r.length; });
    rw.forEach(function (v) { tot += v; });
    rows.forEach(function (r, ri) {
      var hh = bh * rw[ri] / tot, minSum = r.reduce(function (a, j) { return a + need[j] / k; }, 0), free = Math.max(0, bw - minSum),
        ws2 = r.reduce(function (a, j) { return a + ws[j]; }, 0), x = 0;
      r.forEach(function (j) { var wj = need[j] / k + free * ws[j] / ws2; out[j] = { x: x, y: y, w: wj, h: hh }; x += wj; });
      y += hh;
    });
    return out;
  }
  function place(el, r, gap) {
    el.style.left = (r.x + gap / 2) + 'px'; el.style.top = (r.y + gap / 2) + 'px';
    el.style.width = Math.max(0, r.w - gap) + 'px'; el.style.height = Math.max(0, r.h - gap) + 'px';
  }
  function overflows() {
    var marks = $$('.marks', fig);
    for (var i = 0; i < marks.length; i++) {
      var m = marks[i];
      if (m.scrollHeight > m.clientHeight + 1 || m.scrollWidth > m.clientWidth + 1) return true;
    }
    return false;
  }
  // px² a tile needs for mark size s: its marks with some slack for the wrap, its head, its padding; never too
  // narrow for its identifier. An area adds its head. The layout is redone for each s tried; the largest s that fits wins.
  // the narrowest a stated tile may get, also scaled by k when the panel is open: its identifier stays whole
  function idWidths() {
    var w = {};
    $$('#fig .st').forEach(function (st) { var a = $('a.sid', st); w[st.id] = a ? a.getBoundingClientRect().width : 0; });
    return w;
  }
  var idw = null;
  function weights(s, rem, kmin) {
    var cell = s + 2, hS = 1.2 * rem, hA = 1.5 * rem + 4;
    return model.map(function (A) {
      var ws = A.units.map(function (u, j) {
        var side = Math.sqrt(Math.max(u, 1) * cell * cell * 1.22);
        var minW = Math.max(5.2 * rem, ((idw[A.rows[j]] || 0) + 0.8 * rem) / kmin);
        return Math.max((side + 10) * (side + 10 + hS), minW * (hS + cell + 12));
      });
      var sum = ws.reduce(function (x, y) { return x + y; }, 0);
      return { ws: ws, w: sum + (hA + 6) * Math.sqrt(sum) * 1.1 };
    });
  }
  // The arrangement is computed for the full width of the main area (figure and panel), so it stays the same when the
  // panel opens: the figure is then narrowed (x and widths scaled) and only the marks reflow, smaller, in their tiles.
  var main = fig.parentElement, ref = { key: '', s: 12 }, kmin = 0.6;
  function arrange(sW, Wm, H, rem, k, kmin) {
    var wt = weights(sW, rem, kmin);
    var rects = squarify(wt.map(function (A) { return A.w; }), 0, 0, Wm, H), arEls = $$('.ar', fig);
    model.forEach(function (A, i) {
      var r = rects[i], el = arEls[i];
      place(el, { x: r.x * k, y: r.y, w: r.w * k, h: r.h }, 14);   // WI-062 r3: a clear gap between areas
      // an area title that does not fit one line wraps; its head takes the height of the lines
      el.className = el.className.replace(/ two\b/, ''); el.style.setProperty('--ah', '');
      var nm = $('.arn', el);
      if (nm.scrollWidth > nm.clientWidth + 1) { el.className += ' two'; el.style.setProperty('--ah', (Math.ceil(nm.scrollHeight) + 8) + 'px'); }
      var bd = $('.arb', el), bw = bd.clientWidth / k, wsj = wt[i].ws.slice(), rr = null, it, j2, bad;
      // a tile keeps room for its identifier, also scaled by k: a tile found too narrow gets more weight, the area is laid out again
      for (it = 0; it < 8; it++) {
        rr = squarify(wsj, 0, 0, bw, bd.clientHeight); bad = false;
        for (j2 = 0; j2 < rr.length; j2++) {
          var need = (idw[A.rows[j2]] || 0) + 0.8 * rem + 4, have = rr[j2].w * k;
          if (have < need) { wsj[j2] *= Math.min(2, need / have * 1.1); bad = true; }
        }
        if (!bad) break;
      }
      if (bad) rr = shelves(wt[i].ws, A.rows.map(function (r) { return (idw[r] || 0) + 0.8 * rem + 4; }), bw, bd.clientHeight, k);
      $$('.st', bd).forEach(function (st, j) { var q = rr[j]; place(st, { x: q.x * k, y: q.y, w: q.w * k, h: q.h }, 4); });
    });
  }
  function fits(s) { fig.style.setProperty('--s', s.toFixed(2) + 'px'); return !overflows(); }
  function layout() {
    var W = fig.clientWidth, H = fig.clientHeight, Wm = main.clientWidth;
    if (!W || !H || fig.hidden) return;
    var rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16, lo, hi, n, mid;
    var key = Wm + 'x' + H + '@' + rem;
    if (key !== ref.key) {     // the largest mark that fits at the full width, and the arrangement made for it
      idw = idw || idWidths();
      var panelW = Math.min(34 * rem, 0.4 * Wm);
      kmin = Math.max(0.4, (Wm - panelW - 0.8 * rem) / Wm);
      lo = 5; hi = 12;     // WI-062 r3: marks at most 12 px (architect: smaller shapes)
      for (n = 0; n < 9; n++) { mid = (lo + hi) / 2; arrange(mid, Wm, H, rem, 1, kmin); if (fits(mid)) lo = mid; else hi = mid; }
      ref = { key: key, s: Math.floor(lo * 4) / 4 };
    }
    var k = Math.min(1, W / Wm);
    arrange(ref.s, Wm, H, rem, k, kmin);
    if (k >= 0.999 || fits(ref.s)) { fits(ref.s); return; }
    lo = 3; hi = ref.s;
    for (n = 0; n < 8; n++) { mid = (lo + hi) / 2; if (fits(mid)) lo = mid; else hi = mid; }
    fits(Math.floor(lo * 4) / 4);
  }
  var pending = 0;
  function relayout() { cancelAnimationFrame(pending); pending = requestAnimationFrame(layout); }
  if (window.ResizeObserver) new ResizeObserver(relayout).observe(fig); else window.addEventListener('resize', relayout);
  layout();

  /* ------------------------------------------------------------------ backward view and VCRM */
  var CLS = [['req', 'to a requirement'], ['reason', 'to a rationale only (decision, issue or source passage)'], ['orphan', 'orphan, traced to nothing']];
  var VC = {};     // VCRM cell -> [module, method, module requirements]
  function backHTML() {
    var rows = Object.keys(R.back).map(function (k) {
      var b = R.back[k], n = b.req.length + b.reason.length + b.orphan.length;
      return '<tr><th scope="row" data-basis="' + h(b.basis) + '">' + h(b.label) + '</th><td class="num">' + n + '</td>' +
        CLS.map(function (c) {
          var v = b[c[0]].length;
          return '<td class="num"><a class="bn b-' + c[0] + (v ? '' : ' zero') + '" id="back-' + k + '-' + c[0] + '" href="#back-' + k + '-' + c[0] + '">' + v + '</a></td>';
        }).join('') +
        '<td class="bbar"><span class="bbw">' + CLS.map(function (c) { var v = b[c[0]].length; return v ? '<i class="bk b-' + c[0] + '" style="flex:' + v + ' 1 0"></i>' : ''; }).join('') + '</span></td></tr>';
    }).join('');
    var bt = '<section class="bsec"><h2 class="bh">Backward traceability</h2><table class="btab"><thead><tr><th>item</th><th>total</th>' +
      '<th><span class="bk b-req"></span>requirement</th><th><span class="bk b-reason"></span>rationale</th><th><span class="bk b-orphan"></span>orphan</th><th></th></tr></thead><tbody>' + rows + '</tbody></table></section>';
    // VCRM: requirement x method x level x status
    var NR = 'method not stated', M = R.methods.concat([NR]), byMod = {}, tot = {};
    M.forEach(function (m) { tot[m] = 0; });
    tot[NR] += R.leaves;    // all levels: the system level holds the leaf subrequirements without a method
    R.modules.forEach(function (m) { byMod[m] = {}; M.forEach(function (x) { byMod[m][x] = []; }); });
    Object.keys(I).forEach(function (k) {
      var it = I[k]; if (it.k !== 'mreq') return;
      var meth = M.indexOf(it.method) >= 0 ? it.method : NR;
      (byMod[it.module] = byMod[it.module] || {})[meth] = (byMod[it.module][meth] || []).concat([k]); tot[meth]++;
    });
    function vm(k) { var it = I[k]; return '<span class="vm' + (it.kind === 'derived' ? ' der' : '') + (it.tps ? ' s-tp' : ' s-none') + '" id="' + h(k) + '" data-id="' + h(k) + '"></span>'; }
    function zeroRow(lv, lab, basis, sys) {
      return '<tr class="vlv"><th scope="row" class="lv" data-basis="' + h(basis) + '">' + lab + '</th><td class="vmod muted">' + (sys ? 'leaf subrequirements' : '') + '</td>' +
        M.map(function (m) {
          if (sys && m === NR) return '<td class="vc"><a class="vn" id="vcrm-system" href="#vcrm-system">' + R.leaves + '</a></td>';
          return '<td class="vc zero"><span class="vn">0</span></td>';
        }).join('') + '<td class="vst muted">0</td><td class="vst muted">0</td></tr>';
    }
    var unit = R.modules.map(function (mod, i) {
      var all = [], ntp = 0;
      M.forEach(function (m) { all = all.concat(byMod[mod][m] || []); });
      all.forEach(function (k) { if (I[k].tps) ntp++; });
      return '<tr' + (i === 0 ? ' class="vlv"' : '') + '>' + (i === 0 ? '<th scope="row" class="lv" rowspan="' + R.modules.length + '" data-basis="RTL unit verification of each PL module: module requirements of arch/modules/*/spec.md (Requirements: Kind, Verification); test points of arch/modules/*/testplan.yaml (shows); no result file">PL module</th>' : '') +
        '<td class="vmod mono">' + h(mod) + '</td>' +
        M.map(function (m, j) { var l = byMod[mod][m] || []; VC[mod + '-' + j] = [mod, m, l]; return '<td class="vc' + (l.length ? '' : ' zero') + '">' + (l.length ? '<a class="vn vq" id="vcrm-' + h(mod) + '-' + j + '" href="#vcrm-' + h(mod) + '-' + j + '">' + l.length + '</a>' : '<span class="vn">0</span>') + '</td>'; }).join('') +
        '<td class="vst"><span class="num">' + ntp + '</span>/<span class="num">' + all.length + '</span></td><td class="vst"><span class="num">0</span></td></tr>';
    }).join('');
    var vx = '<section class="bsec vsec"><h2 class="bh">Verification cross-reference matrix</h2><table class="vxtab"><thead><tr><th>verification level</th><th></th>' +
      M.map(function (m) {
        var unitN = m === NR ? tot[m] - R.leaves : tot[m];
        return '<th data-basis="over all levels: unit ' + unitN + (m === NR ? ' · system ' + R.leaves : '') + '">' + h(m) + ' <span class="num muted">' + tot[m] + '</span></th>';
      }).join('') + '<th>with a test point</th><th>passed</th></tr></thead><tbody>' +
      unit + zeroRow('swv', 'SW unit', 'software unit verification, software unit verification (methodology §3): next effort; no work product', false) +
      zeroRow('int', 'integration', 'PL / SW integration verification, system integration verification: next effort (methodology §3); no work product', false) +
      zeroRow('sys', 'system', 'system verification (methodology §3): no verification method recorded on the system requirements (syr/graph/<area>.yaml); no work product', true) +
      zeroRow('val', 'validation', 'validation against the stakeholder needs: next effort (methodology §3); no work product', false) + '</tbody></table></section>';
    return bt + vx;
  }
  back.innerHTML = backHTML();

  /* ------------------------------------------------------------------ overview: the functional areas over the card
     The card view of the system explorer (level 1, laid out by system.py), drawn faded as a background in the same
     classes as system.js draws it; one tile per area where overview.py placed it, its nested bar: the track is the
     area's leaf subrequirements, each stage filled to its count (an empty stage: an empty track). */
  var ovw = $('#ovw'), OV = R.ovw, SVGNS = 'http://www.w3.org/2000/svg';
  var OSTAGES = [['allocated', 'a'], ['specified', 's'], ['implemented', 'i'], ['verified', 'v']];
  var OT = {}; OV.tiles.forEach(function (t) { OT[t.id] = t; });
  function sv(tag, attrs, parent, text) {
    var e = document.createElementNS(SVGNS, tag);
    Object.keys(attrs).forEach(function (k) { if (attrs[k] != null) e.setAttribute(k, attrs[k]); });
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function rounded(pts, r) {     // as system.js draws a line: corners rounded
    r = r || 7;
    if (pts.length < 2) return '';
    var d = 'M' + pts[0][0] + ' ' + pts[0][1];
    for (var i = 1; i < pts.length - 1; i++) {
      var px = pts[i - 1][0], py = pts[i - 1][1], x = pts[i][0], y = pts[i][1], nx = pts[i + 1][0], ny = pts[i + 1][1];
      var l1 = Math.hypot(x - px, y - py), l2 = Math.hypot(nx - x, ny - y);
      if (!l1 || !l2) { d += ' L' + x + ' ' + y; continue; }
      var rr = Math.min(r, l1 / 2, l2 / 2);
      d += ' L' + (x - (x - px) / l1 * rr).toFixed(1) + ' ' + (y - (y - py) / l1 * rr).toFixed(1) + ' Q' + x + ' ' + y + ' ' +
        (x + (nx - x) / l2 * rr).toFixed(1) + ' ' + (y + (ny - y) / l2 * rr).toFixed(1);
    }
    var last = pts[pts.length - 1];
    return d + ' L' + last[0] + ' ' + last[1];
  }
  function ovBackground() {
    var v = OV.view, c = OV.canvas;
    var svg = sv('svg', { 'class': 'ovbg lv1', viewBox: c.join(' '), preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true' });
    var f = v.frame;
    if (f) {
      sv('rect', { 'class': 'frame-r', x: f[0], y: f[1], width: f[2], height: f[3], rx: 4 }, svg);
      var lab = ((v.frameLabel || OV.names[OV.soi] || OV.soi) + ' · system of interest').toUpperCase();
      sv('text', { 'class': 'frame-t', x: f[0] + 14, y: f[1] + 30 }, svg, lab);     // top left: the clock row covers the bottom
    }
    var gE = sv('g', {}, svg), gC = sv('g', {}, svg), gN = sv('g', {}, svg), gP = sv('g', {}, svg);
    v.edges.forEach(function (e) { var g = sv('g', { 'class': 'ed ' + e.cat }, gE); sv('path', { 'class': 'ln', d: rounded(e.pts) }, g); });
    v.connectors.forEach(function (q) { sv('rect', { 'class': 'cn', x: q.x - 5, y: q.y - 5, width: 10, height: 10 }, gC); });
    v.nodes.forEach(function (n) {
      var g = sv('g', { 'class': 'nd' + (n.ext ? ' ext' : '') + (n.dev ? ' dev' : ''), 'data-bg': n.id }, gN);
      sv('rect', { 'class': 'bx', x: n.x, y: n.y, width: n.w, height: n.h, rx: 3 }, g);
      var lines = n.lines || [n.id], big = n.id === OV.rfsoc;
      var ty = big ? n.y + 30 : n.y + n.h / 2 - ((lines.length - 1) * 20) / 2 + 6, tx = big ? n.x + 14 : n.x + n.w / 2;
      lines.forEach(function (l, i) { sv('text', { 'class': 't', x: tx, y: ty + i * 20, 'text-anchor': big ? 'start' : 'middle' }, g, l); });
    });
    v.ports.forEach(function (p) {
      var g = sv('g', { 'class': 'pt', 'data-bg': p.far }, gP);
      sv('text', { 'class': 'tx', x: p.lx, y: p.ly, 'text-anchor': p.anchor }, g, p.text);
    });
    return svg;
  }
  function pct(n, t) { return t ? (100 * n / t).toFixed(1) + '%' : '0'; }
  var SHORT = window.REQ.short || { 'none': 'No area' };   // tile names: area_short of the presentation file
  function fullName(id) { return id === 'none' ? 'none (no functional area)' : I[id].name; }
  function tileHTML(t) {
    var n = t.total.length;
    var name = SHORT[t.id] || fullName(t.id);
    return '<a class="ot' + (t.id === 'none' ? ' none' : '') + '" id="ov-' + h(t.id) + '" href="#' + h(t.id) + '" data-id="' + h(t.id) + '" data-ov="' + h(t.id) + '">' +
      '<span class="oth"><span class="otn">' + h(name) + '</span></span>' +
      '<span class="obar">' + OSTAGES.map(function (s) {
        var k = t[s[0]].length;
        return '<span class="obl">' + s[0] + '</span><span class="obn num">' + k + '</span>' +
          '<span class="obt' + (k ? '' : ' zero') + '"><i class="ob-' + s[1] + '" style="width:' + pct(k, n) + '"></i></span>';
      }).join('') + '</span></a>';
  }
  /* the top table: one row per area (the tiles' order), the total subrequirements as a number and a bar, all bars on
     one scale (the largest area fills the column); in two columns; a row and its tile light each other */
  var omax = Math.max.apply(null, OV.tiles.map(function (t) { return t.total.length; })) || 1;
  function rowHTML(t) {
    var n = t.total.length;
    return '<tr class="orow' + (t.id === 'none' ? ' none' : '') + '" data-ov="' + h(t.id) + '" tabindex="0">' +
      '<td class="orn">' + h(fullName(t.id)) + '</td><td class="orc num">' + n + '</td>' +
      '<td class="orb"><span class="obt"><i class="ob-t" style="width:' + pct(n, omax) + '"></i></span></td></tr>';
  }
  var third = Math.ceil(OV.tiles.length / 3), otab = document.createElement('div'); otab.className = 'otab';
  [OV.tiles.slice(0, third), OV.tiles.slice(third, 2 * third), OV.tiles.slice(2 * third)].forEach(function (g) {
    otab.insertAdjacentHTML('beforeend', '<table class="otc"><thead><tr><th>Functional area</th><th class="orc">Subreq.</th><th>Scale: largest</th></tr></thead><tbody>' +
      g.map(rowHTML).join('') + '</tbody></table>');
  });
  ovw.appendChild(otab);
  var odia = document.createElement('div'); odia.className = 'odia'; ovw.appendChild(odia);
  odia.appendChild(ovBackground());
  var tl = document.createElement('div'); tl.className = 'otl';
  tl.innerHTML = OV.tiles.map(tileHTML).join('');
  odia.appendChild(tl);
  function ovLayout() {
    if (ovw.hidden) return;
    var W = odia.clientWidth, H = odia.clientHeight, c = OV.canvas;
    if (!W || !H) return;
    var rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
    var s = Math.min(W / c[2], H / c[3]), ox = (W - c[2] * s) / 2, oy = (H - c[3] * s) / 2;
    odia.firstChild.style.setProperty('--ovfs', Math.max(17, 12.2 / s).toFixed(2) + 'px');     // the drawn text stays 12 px or more
    OV.tiles.forEach(function (t) {
      var el = document.getElementById('ov-' + t.id), b = t.box;
      var w = b[2] * s - 2, hh = b[3] * s - 2;
      el.style.left = (ox + (b[0] - c[0]) * s + 1) + 'px'; el.style.top = (oy + (b[1] - c[1]) * s + 1) + 'px';
      el.style.width = w + 'px'; el.style.height = hh + 'px';
      el.classList.toggle('nar', w < 10 * rem);
      el.classList.toggle('wid', w > 3 * hh && w > 520);
    });
  }
  function ovCard(id) {
    var t = OT[id], it = { name: fullName(id), rows: I[id].rows }, n = t.total.length;
    var at = t.at.map(function (x) { return OV.names[x] || x; }).join(', ');
    return '<div class="tk"><b>' + h(it.name) + '</b></div>' +
      '<div class="tkind">Functional area · ' + it.rows.length + ' stated · ' + n + ' subrequirements</div>' +
      '<div class="ttrace">' + OSTAGES.map(function (s) { return s[0] + ' ' + t[s[0]].length; }).join(' · ') + '</div>' +
      '<div class="ttrace">placed: ' + h(t.rule) + (at ? ' · ' + h(at) : '') + '</div>';
  }
  function ovLight(id) {
    var t = id && OT[id], on = {};
    if (t) t.basis.concat(t.at).forEach(function (x) { on[x] = 1; });
    $$('#ovw [data-bg]').forEach(function (g) { g.classList.toggle('hl', !!on[g.getAttribute('data-bg')]); });
    $$('#ovw .ot').forEach(function (o) { o.classList.toggle('dim', !!t && o.dataset.ov !== id); o.classList.toggle('hot', !!t && o.dataset.ov === id); });
    $$('#ovw .orow').forEach(function (o) { o.classList.toggle('hot', !!t && o.dataset.ov === id); });
  }
  ovw.addEventListener('mouseover', function (e) { var o = e.target.closest('.ot, .orow'); ovLight(o ? o.dataset.ov : null); });
  ovw.addEventListener('focusin', function (e) { var o = e.target.closest('.orow'); if (o) ovLight(o.dataset.ov); });
  ovw.addEventListener('focusout', function () { ovLight(null); });
  ovw.addEventListener('click', function (e) { var o = e.target.closest('.orow'); if (o) location.hash = '#' + encodeURIComponent(o.dataset.ov); });
  ovw.addEventListener('keydown', function (e) { var o = e.target.closest && e.target.closest('.orow'); if (o && e.key === 'Enter') location.hash = '#' + encodeURIComponent(o.dataset.ov); });
  ovw.addEventListener('mouseleave', function () { ovLight(null); });
  var ovPending = 0;
  function ovRelayout() { cancelAnimationFrame(ovPending); ovPending = requestAnimationFrame(ovLayout); }
  if (window.ResizeObserver) new ResizeObserver(ovRelayout).observe(ovw); else window.addEventListener('resize', ovRelayout);

  /* items drawn nowhere (test points, issues, elements) get an empty anchor, so every #<id> has its target */
  var reg = document.createElement('div'); reg.id = 'anchors'; reg.hidden = true;
  Object.keys(I).forEach(function (k) { if (!document.getElementById(k)) { var a = document.createElement('i'); a.id = k; reg.appendChild(a); } });
  body.appendChild(reg);

  /* ------------------------------------------------------------------ lens (one stage) and overlay (issues) */
  var lens = null;
  function setLens(key) {
    lens = LENS[key] ? key : null;          // derived and module requirements: no lens, the tree stays as it is
    fig.setAttribute('data-lens', lens || 'none');
    fig.style.setProperty('--lc', lens ? 'var(' + LENSC[key] + ')' : 'var(--ink2)');
    var f = lens ? LENS[key] : null;
    $$('.m', fig).forEach(function (m) { m.classList.toggle('hit', !!f && (' ' + m.dataset.f + ' ').indexOf(' ' + f + ' ') >= 0); });
    $$('.st', fig).forEach(function (st) {
      var hit = !!f && ((' ' + st.dataset.f + ' ').indexOf(' ' + f + ' ') >= 0 || !!st.querySelector('.m.hit'));
      st.classList.toggle('hit', hit);
    });
    $$('.funnel [data-stage]').forEach(function (c) { c.classList.toggle('on', !!key && c.dataset.stage === key && !c.classList.contains('fl')); });
  }
  setLens(null);
  $$('.ovb').forEach(function (b) {
    b.addEventListener('click', function () {
      var on = b.getAttribute('aria-pressed') !== 'true';
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      fig.classList.toggle('ov-' + b.dataset.ov, on);
    });
  });
  function light(ids) {
    $$('.lit', fig).forEach(function (e) { e.classList.remove('lit'); });
    if (!ids || !ids.length) { fig.classList.remove('has-lit'); return; }
    fig.classList.add('has-lit');
    ids.forEach(function (id) { var e = document.getElementById(id); if (e && fig.contains(e)) e.classList.add('lit'); });
  }
  function litOf(id) {
    var it = I[id];
    if (!it) return [];
    if (REQK[it.k]) return descend(id);
    if (it.k === 'area') return areaReqs(id);
    if (it.k === 'mreq') return it.sys || [];
    return it.reqs || [];
  }

  /* ------------------------------------------------------------------ hover card */
  function traceLine(it) {
    var p = [];
    if (it.alloc) {
      var g = []; it.alloc.forEach(function (e) { var x = I[e]; if (x && x.g && g.indexOf(GL[x.g]) < 0) g.push(GL[x.g]); });
      p.push('allocated' + (g.length ? ': ' + g.join(' · ') : ''));
    }
    if (it.spec) p.push('specified in ' + it.spec.length + ' module requirement' + (it.spec.length > 1 ? 's' : ''));
    if (it.ver) p.push(it.ver.length + ' test point' + (it.ver.length > 1 ? 's' : ''));
    if (it.open) p.push(it.open + ' open issue' + (it.open > 1 ? 's' : ''));
    if (it.closed) p.push(it.closed + ' closed issue' + (it.closed > 1 ? 's' : ''));
    return p.length ? p.join(' · ') : 'not allocated · no test point · no issue';
  }
  function dash(x) { return x && x !== '—' ? x : ''; }
  function paramText(it) { return it.name + (dash(it.value) ? ': ' + it.value + (dash(it.unit) ? ' ' + it.unit : '') : ''); }
  function card(id) {
    var it = I[id];
    if (!it) return '';
    if (REQK[it.k]) {
      var row = I[it.row || id];
      var head = it.k === 'stated' ? '<b class="mono">' + h(it.sid) + '</b>'
        : '<span class="muted">in</span> <b class="mono">' + h(row.sid) + '</b>';
      var grp = it.subs && it.subs.length && it.k === 'sub';
      var kind = (grp ? 'Group of ' + it.subs.length + ' parts' : KIND[it.k]) + (it.depth > 1 ? ' · part of a group' : '') + ' · ' + h(I[it.area].name) + ' · <span class="st-' + h(it.status) + '">' + h(it.status) + '</span>';
      return '<div class="tk">' + head + '</div><div class="tkind">' + kind + '</div><div class="ttext">' + h(clip(stmt(it), 260)) + '</div>' +
        '<div class="ttrace">' + (it.k === 'stated' ? 'split into ' + (it.subs || []).length + ' subrequirements · ' + (it.rw || []).length + ' more from the surrounding prose · ' : '') + traceLine(it) + '</div>';
    }
    if (it.k === 'area') {
      return '<div class="tk"><b>' + h(it.name) + '</b></div><div class="tkind">Functional area · ' + it.rows.length + ' stated · ' + areaLeaves(id) + ' subrequirements</div><div class="ttext">' + h(clip(it.subject, 260)) + '</div>';
    }
    if (it.k === 'param') return '<div class="tk"><b>' + h(it.name) + '</b></div><div class="tkind">' + KIND.param + (it.cell ? ' · ' + h(it.cell) : '') + '</div><div class="ttext">' + h(clip(paramText(it), 220)) + '</div>';
    if (it.k === 'element') return '<div class="tk"><b>' + h(clip(it.name, 200)) + '</b></div><div class="tkind">' + h(it.kind) + (it.g ? ' · ' + h(GL[it.g]) : '') + '</div><div class="ttrace">' + (it.reqs || []).length + ' requirements allocated</div>';
    if (it.k === 'mreq') return '<div class="tk"><b class="mono">' + h(id) + '</b> <span class="mono muted">' + h(it.module) + '</span></div><div class="tkind">' + h(kindName(it.kind)) + ' · ' + h(it.method) + ' · PL module · ' + h(it.status) + '</div><div class="ttext">' + h(clip(it.text, 260)) + '</div>';
    if (it.k === 'tp') return '<div class="tk"><b class="mono">' + h(id) + '</b> <span class="mono muted">' + h(it.module) + '</span></div><div class="tkind">Test point · ' + h(it.name) + '</div><div class="ttext">' + h(clip(it.stimulus, 220)) + '</div>';
    if (it.k === 'issue') return '<div class="tk"><b class="mono">' + h(id) + '</b> <span class="badge st-' + h(it.status.split(' ')[0]) + '">' + h(it.status) + '</span></div><div class="ttext">' + h(clip(it.q, 260)) + '</div>';
    return '<div class="tk"><b class="mono">' + h(id) + '</b></div>';
  }
  var hoverId = null, hoverEl = null;
  function moveTip(e) {
    if (tip.hidden) return;
    var w = tip.offsetWidth, hh = tip.offsetHeight, x = e.clientX + 14, y = e.clientY + 16;
    if (x + w > window.innerWidth - 8) x = e.clientX - w - 14;
    if (y + hh > window.innerHeight - 8) y = e.clientY - hh - 12;
    tip.style.left = Math.max(4, x) + 'px'; tip.style.top = Math.max(4, y) + 'px';
  }
  function target(t) {
    return t.closest ? t.closest('.ot, .m, .sth, .arh, .vm, .pm, a.id[data-id], .st, [data-t], [data-basis]') : null;
  }
  document.addEventListener('mouseover', function (e) {
    var el = target(e.target);
    if (el === hoverEl) return;
    hoverEl = el;
    var id = el && el.dataset.id;
    hoverId = id || null;
    if (!el) tip.hidden = true;
    else if (id && el.classList.contains('ot')) { tip.innerHTML = ovCard(id); tip.hidden = false; }
    else if (id && I[id]) { tip.innerHTML = card(id); tip.hidden = false; }
    else if (el.dataset.t) { tip.innerHTML = '<div class="ttext">' + h(el.dataset.t) + '</div>'; tip.hidden = false; }
    else if (el.dataset.basis) { tip.innerHTML = '<div class="mono">basis: ' + h(el.dataset.basis) + '</div>'; tip.hidden = false; }
    else tip.hidden = true;
    moveTip(e);
    var it = id && I[id];
    light(it && (it.k === 'element' || it.k === 'mreq' || it.k === 'tp' || it.k === 'issue') ? litOf(id) : (current ? litOf(current) : null));
  });
  document.addEventListener('mousemove', moveTip);

  /* ------------------------------------------------------------------ the panel: an item or a list opened in place */
  function sec(title, bodyHTML) { return bodyHTML ? '<section class="ps"><h3>' + title + '</h3>' + bodyHTML + '</section>' : ''; }
  function chips(ids) { return '<div class="chips">' + ids.map(function (i) { return link(i); }).join('') + '</div>'; }
  function none() { return '<p class="muted">none</p>'; }
  function dots(it) { return '<span class="dots">' + (it.alloc ? '<i class="dt a"></i>' : '') + (it.spec ? '<i class="dt s"></i>' : '') + (it.ver ? '<i class="dt v"></i>' : '') + (it.open ? '<i class="dt o"></i>' : '') + '</span>'; }
  function subTree(ids) {
    return '<ul class="tree">' + ids.map(function (c) {
      var x = I[c];
      return '<li><a class="id nm k-' + x.k + '" href="#' + encodeURIComponent(c) + '" data-id="' + h(c) + '">' + h(clip(stmt(x), 220)) + '</a>' + dots(x) + (x.subs && x.subs.length ? subTree(x.subs) : '') + '</li>';
    }).join('') + '</ul>';
  }
  function path(it) {
    var p = [], cur = it;
    while (cur && cur.parent) { p.unshift(cur.parent); cur = I[cur.parent]; }
    return '<nav class="ppath">level system › ' + link(it.area) + (p.length ? ' › ' + p.map(function (x) { return link(x); }).join(' › ') : '') + '</nav>';
  }
  function allocHTML(ids) {
    if (!ids || !ids.length) return '';
    var g = {}, order = R.groups.map(function (x) { return x[0]; }).concat(['interface']);
    ids.forEach(function (e) { var x = I[e]; var k = !x ? 'interface' : x.kind === 'interface' ? 'interface' : x.g; (g[k] = g[k] || []).push(e); });
    return '<dl class="pdl">' + order.filter(function (k) { return g[k]; }).map(function (k) {
      return '<dt>' + h(GL[k] || 'interfaces') + '</dt><dd>' + g[k].map(function (e) { return link(e); }).join(' ') + '</dd>';
    }).join('') + '</dl>';
  }
  function src(list) {
    return (list || []).map(function (s) { return '<blockquote class="q"><span class="mono">§' + h(s.section) + '</span> ' + h(s.exact) + '</blockquote>'; }).join('');
  }
  function keyLink(k, mod) {
    return mod === R.module ? '<a class="id" href="modules/' + h(mod) + '.html#' + h(k) + '">' + h(k) + '</a>' : link(k);
  }
  function basis(files) { return '<p class="pbasis mono">basis: ' + files.map(h).join(', ') + '</p>'; }
  function render(id) {
    var it = I[id], o = [];
    var badge = it.status ? ' <span class="badge st-' + h(String(it.status).split(' ')[0]) + '">' + h(it.status) + '</span>' : '';
    if (REQK[it.k]) {
      var grp = it.k === 'sub' && it.subs && it.subs.length;
      o.push('<div class="pk">' + (grp ? 'Group of subrequirements' : KIND[it.k]) + badge + '</div>');
      o.push('<h2 class="pid">' + (it.k === 'stated' ? h(it.sid) : '<span class="muted">in</span> ' + h(I[it.row || id].sid)) + '</h2>');
      o.push(path(it));
      o.push('<p class="ptext">' + h(stmt(it)) + '</p>');
      if (it.note) o.push('<p class="pnote muted">' + h(it.note) + '</p>');
      if (it.k === 'stated') {
        o.push('<dl class="pdl">' + (it.value ? '<dt>Value</dt><dd>' + h(it.value) + '</dd>' : '') + (it.apply ? '<dt>Apply mechanism</dt><dd>' + h(it.apply) + '</dd>' : '') +
          (it.cell ? '<dt>Source cell</dt><dd>' + h(it.cell) + '</dd>' : '') + (it.tbx ? '<dt>Marker</dt><dd>' + h(it.tbx.join(', ')) + '</dd>' : '') +
          '<dt>Source</dt><dd>' + (it.src || []).map(function (s) { return '§' + h(s.section) + ', ' + h((s.role || '').replace(/-/g, ' ')); }).join('; ') + ', verbatim</dd></dl>');
        o.push(sec('Split <span class="num muted">' + (it.subs || []).length + '</span>', it.subs ? subTree(it.subs) : ''));
        o.push(sec('From prose <span class="num muted">' + (it.rw || []).length + '</span>', it.rw ? subTree(it.rw) : ''));
        if (it.notreq) o.push('<details class="ps"><summary>Not a requirement <span class="num muted">' + it.notreq.length + '</span></summary>' +
          it.notreq.map(function (n) { return '<blockquote class="q">' + h(n.exact) + '<span class="why muted"> ' + h(n.why) + '</span></blockquote>'; }).join('') + '</details>');
      } else {
        if (it.k === 'reworded') o.push(sec('Source', src(it.src)));
        if (grp) o.push(sec('Parts', subTree(it.subs)));
      }
      o.push(sec('Allocated to <span class="num muted">' + (it.alloc || []).length + '</span>', allocHTML(it.alloc) || none()));
      o.push(sec('Specified in <span class="num muted">' + (it.spec || []).length + '</span>', it.spec ? '<div class="chips">' + it.spec.map(function (k) {
        return I[k] ? link(k) : '<span class="mono">' + h(k) + '</span>'; }).join('') + '</div>' : none()));
      o.push(sec('Test points <span class="num muted">' + (it.ver || []).length + '</span>', it.ver ? '<ul class="plist">' + it.ver.map(function (v) {
        var t = I[v[0]]; return '<li>' + link(v[0]) + ' <span class="tt">' + h(t.name) + '</span> <span class="muted mono">' + h(t.module) + ' · ' + h(v[1].join(', ')) + '</span></li>';
      }).join('') + '</ul>' : none()));
      o.push(sec('Implemented · verified · validated', '<p class="muted"><span class="num">0</span> · <span class="num">0</span> · <span class="num">0</span></p>'));
      o.push(sec('Issues <span class="num muted">' + (it.iss || []).length + '</span>', it.iss ? '<ul class="plist">' + issSort(it.iss).map(function (i) {
        var x = I[i]; return '<li>' + link(i) + ' <span class="badge st-' + h(x.status.split(' ')[0]) + '">' + h(x.status) + '</span> <span class="tt">' + h(clip(x.q, 200)) + '</span></li>';
      }).join('') + '</ul>' : none()));
      o.push(basis([it.file, R.model, 'arch/modules/*/spec.md', 'arch/modules/*/testplan.yaml']));
    } else if (it.k === 'area') {
      o.push('<div class="pk">' + KIND.area + badge + '</div><h2 class="pid">' + h(it.name) + '</h2>');
      o.push('<p class="ptext">' + h(it.subject) + '</p>');
      o.push('<dl class="pdl"><dt>Stated</dt><dd class="num">' + it.rows.length + '</dd><dt>Subrequirements</dt><dd class="num">' + areaLeaves(id) + '</dd><dt>Level</dt><dd>' + h(it.level) + '</dd></dl>');
      o.push(sec('Stated requirements', chips(it.rows)));
      o.push(basis([it.file, 'syr/areas/areas.yaml']));
    } else if (it.k === 'param') {
      o.push('<div class="pk">' + KIND.param + '</div><h2 class="pid">' + h(it.name) + '</h2>');
      o.push('<dl class="pdl">' + [['Value', it.value], ['Unit', it.unit], ['Resolution', it.resolution], ['Apply mechanism', it.apply], ['Source cell', it.cell]].filter(function (x) { return dash(x[1]); })
        .map(function (x) { return '<dt>' + x[0] + '</dt><dd>' + h(x[1]) + '</dd>'; }).join('') + '</dl>');
      if (it.note) o.push('<p class="pnote muted">' + h(it.note) + '</p>');
      if (it.src) o.push(sec('Source', src(it.src)));
      o.push(sec('Allocated to <span class="num muted">' + (it.alloc || []).length + '</span>', allocHTML(it.alloc) || none()));
      o.push(basis([it.file]));
    } else if (it.k === 'element') {
      o.push('<div class="pk">' + h(it.kind) + (it.g ? ' · ' + h(GL[it.g]) : '') + '</div><h2 class="pid">' + h(it.name) + '</h2>');
      if (it.ends) o.push('<dl class="pdl"><dt>Ends</dt><dd>' + it.ends.map(function (e) { return I[e] ? link(e) : '<span class="mono">' + h(e) + '</span>'; }).join(' · ') + '</dd></dl>');
      if (id === R.module) o.push('<p><a class="out" href="modules/' + h(id) + '.html">Module page →</a></p>');
      var rq = it.reqs || [];
      o.push(sec('Requirements allocated <span class="num muted">' + rq.length + '</span>', rq.length ? chips(rq) : none()));
      o.push(basis([it.file, R.model + ' allocations']));
    } else if (it.k === 'tp') {
      o.push('<div class="pk">' + KIND.tp + '</div><h2 class="pid"><span class="mono">' + h(id) + '</span> ' + h(it.name) + '</h2>');
      o.push('<dl class="pdl"><dt>Module</dt><dd>' + link(it.module) + '</dd><dt>Test</dt><dd class="mono">' + h(it.test) + '</dd><dt>Stimulus</dt><dd>' + h(it.stimulus) + '</dd>' +
        '<dt>Shows</dt><dd>' + it.shows.map(function (k) { return I[k] ? link(k) : keyLink(k, it.module); }).join(' ') + '</dd><dt>Result</dt><dd>none</dd></dl>');
      o.push(sec('System requirements <span class="num muted">' + (it.reqs || []).length + '</span>', it.reqs ? chips(it.reqs) : none()));
      o.push(basis([it.file, 'arch/modules/' + it.module + '/spec.md']));
    } else if (it.k === 'mreq') {
      o.push('<div class="pk">' + KIND.mreq + ' <span class="badge">' + h(kindName(it.kind)) + '</span></div><h2 class="pid"><span class="mono">' + h(id) + '</span></h2>');
      o.push('<p class="ptext">' + h(it.text) + '</p>');
      o.push('<dl class="pdl"><dt>Module</dt><dd>' + link(it.module) + '</dd><dt>Method</dt><dd>' + h(it.method) + '</dd><dt>Level</dt><dd>PL module (RTL unit verification)</dd><dt>Status</dt><dd>' + h(it.status) + ' · no result</dd></dl>');
      o.push(sec('System requirements <span class="num muted">' + (it.sys || []).length + '</span>', it.sys ? chips(it.sys) : none()));
      o.push(sec('Test points <span class="num muted">' + (it.tps || []).length + '</span>', it.tps ? chips(it.tps) : none()));
      if (it.basis) o.push(sec('Other basis', '<div class="chips">' + it.basis.map(function (b) { return I[b] ? link(b) : '<span class="mono">' + h(b) + '</span>'; }).join('') + '</div>'));
      o.push(basis([it.file + ' Requirements', 'arch/modules/' + it.module + '/testplan.yaml']));
    } else if (it.k === 'issue') {
      o.push('<div class="pk">' + KIND.issue + ' <span class="badge st-' + h(it.status.split(' ')[0]) + '">' + h(it.status) + '</span></div><h2 class="pid"><span class="mono">' + h(id) + '</span></h2>');
      o.push('<p class="ptext">' + h(it.q) + '</p>');
      o.push('<dl class="pdl"><dt>Owner</dt><dd>' + h(it.owner) + '</dd>' + (it.answer ? '<dt>Answer</dt><dd>' + h(it.answer) + '</dd>' : '') + '</dl>');
      o.push(sec('Requirements <span class="num muted">' + (it.reqs || []).length + '</span>', it.reqs && it.reqs.length ? chips(it.reqs) : none()));
      o.push('<p><a class="out" href="' + h(R.src + it.file) + '#' + h(id) + '">' + h(it.file) + ' →</a></p>');
    }
    return o.join('');
  }
  // a list of requirements by area; the hashes under the stated requirement (<source id>) they belong to
  function byArea(ids) {
    var g = {};
    ids.forEach(function (i) { var a = I[i] && I[i].area; (g[a] = g[a] || []).push(i); });
    return R.areas.filter(function (a) { return g[a]; }).map(function (a) {
      var plain = [], groups = [];
      I[a].rows.forEach(function (r) {
        var m = g[a].filter(function (i) { return i !== r && I[i].row === r; });
        if (g[a].indexOf(r) >= 0) plain.push(r);
        if (m.length) groups.push('<div class="pgrp"><span class="pgh">' + link(r) + '</span>' + chips(m) + '</div>');
      });
      return '<section class="ps"><h3>' + h(I[a].name) + ' <span class="num muted">' + g[a].length + '</span></h3>' + (plain.length ? chips(plain) : '') + groups.join('') + '</section>';
    }).join('');
  }
  function byModule(ids) {
    var g = {};
    ids.forEach(function (i) { var m = I[i].module; (g[m] = g[m] || []).push(i); });
    return R.modules.filter(function (m) { return g[m]; }).map(function (m) {
      return '<section class="ps"><h3>' + h(m) + ' <span class="num muted">' + g[m].length + '</span></h3>' + chips(g[m]) + '</section>';
    }).join('');
  }
  function renderStage(key) {
    var ids = R.stages[key] || [], cell = document.getElementById('stage-' + key), o = [];
    var bc = cell && cell.closest('[data-basis]'), bas = bc && bc.dataset.basis;
    o.push('<div class="pk">' + (key === 'issues' ? 'Issues' : key === 'derived' || key === 'mreq' ? 'Module requirements' : 'Forward traceability') + '</div>');
    o.push('<h2 class="pid">' + h(STAGE[key] || key) + ' <span class="num">' + ids.length + '</span></h2>');
    if (!ids.length) o.push('<p class="muted">no work product</p>');
    else if (key === 'issues') o.push(chips(issSort(ids)));
    else if (key === 'derived' || key === 'mreq') o.push(byModule(ids));
    else {
      if (GL[key]) {
        var els = R.elements.filter(function (e) { return I[e].g === key && I[e].reqs; });
        o.push(sec('Elements <span class="num muted">' + els.length + '</span>', '<div class="chips">' + els.map(function (e) {
          return link(e) + '<span class="num muted eln">' + I[e].reqs.length + '</span>'; }).join('') + '</div>'));
      }
      o.push(byArea(ids));
    }
    if (bas) o.push(basis([bas]));
    return o.join('');
  }
  function renderBack(type, cls) {
    var b = R.back[type], ids = b[cls], lab = CLS.filter(function (c) { return c[0] === cls; })[0][1];
    return '<div class="pk">Backward traceability</div><h2 class="pid">' + h(b.label) + ' · ' + h(lab) + ' <span class="num">' + ids.length + '</span></h2>' +
      (ids.length ? '<div class="chips">' + ids.map(function (i) { return I[i] ? link(i) : plainId(i, b.names[i]); }).join('') + '</div>' : '<p class="muted">none</p>') +
      basis([b.basis]);
  }
  function renderVcrmCell(key) {
    var c = VC[key];
    return '<div class="pk">Verification cross-reference matrix</div><h2 class="pid">' + h(c[0]) + ' · ' + h(c[1]) + ' <span class="num">' + c[2].length + '</span></h2>' +
      '<dl class="pdl"><dt>Level</dt><dd>PL module (RTL unit verification)</dd><dt>With a test point</dt><dd class="num">' + c[2].filter(function (k) { return I[k].tps; }).length + '</dd><dt>Passed</dt><dd class="num">0</dd></dl>' +
      chips(c[2]) + basis(['arch/modules/' + c[0] + '/spec.md Requirements', 'arch/modules/' + c[0] + '/testplan.yaml']);
  }
  function renderVcrmSystem() {
    return '<div class="pk">Verification cross-reference matrix</div><h2 class="pid">system · method not stated <span class="num">' + R.leaves + '</span></h2>' +
      '<dl class="pdl"><dt>Method</dt><dd>not stated</dd><dt>Level</dt><dd>system verification</dd><dt>Status</dt><dd>verified 0</dd></dl>' +
      byArea(R.stages.sub) + basis(['syr/graph/<area>.yaml', 'methodology §3']);
  }

  var current = null, currentList = null;
  function show(html, id, list) {
    current = id; currentList = list || null;
    panel.innerHTML = '<div class="pbar"><button type="button" class="pback" title="Back">←</button><button type="button" class="pclose" title="Close (Esc)">×</button></div><div class="pbody">' + html + '</div>';
    panel.hidden = false;
    body.classList.add('panel-open');
    panel.scrollTop = 0;
    $$('.sel').forEach(function (e) { e.classList.remove('sel'); });
    if (id) { var t = document.getElementById(id); if (t) t.classList.add('sel'); }
    light(id ? litOf(id) : null);
    relayout();
  }
  function closePanel(keepHash) {
    current = null; currentList = null;
    panel.hidden = true; panel.innerHTML = '';
    body.classList.remove('panel-open');
    $$('.sel').forEach(function (e) { e.classList.remove('sel'); });
    light(null);
    setLens(null);
    if (!keepHash && location.hash) history.pushState(null, '', location.pathname + location.search);
    relayout();
  }
  var view = 'ovw';
  function setView(v) {
    view = v;
    body.classList.toggle('view-back', v === 'back');
    body.classList.toggle('view-ovw', v === 'ovw');
    fig.hidden = v !== 'fwd'; back.hidden = v !== 'back'; ovw.hidden = v !== 'ovw';
    $$('.vtab').forEach(function (t) { var on = t.dataset.view === v; t.classList.toggle('on', on); t.setAttribute('aria-current', on ? 'page' : 'false'); });
    if (v !== 'ovw') ovLight(null);
    relayout(); ovRelayout();
  }
  panel.addEventListener('click', function (e) {
    if (e.target.closest('.pclose')) closePanel();
    else if (e.target.closest('.pback')) history.back();
  });
  function clickId(e) {
    var el = target(e.target), id = el && el.dataset.id;
    if (id && I[id] && !e.target.closest('a[href]:not(.sid)')) { e.preventDefault(); location.hash = '#' + encodeURIComponent(id); }
  }
  fig.addEventListener('click', clickId);
  $('#parm').addEventListener('click', clickId);
  $('#parm').addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target.dataset && e.target.dataset.id) location.hash = '#' + encodeURIComponent(e.target.dataset.id); });
  back.addEventListener('click', clickId);
  fig.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && e.target.dataset && e.target.dataset.id) location.hash = '#' + encodeURIComponent(e.target.dataset.id);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !panel.hidden) closePanel(); });
  function route() {
    var id = decodeURIComponent(location.hash.slice(1)), m;
    if (!id) { if (!panel.hidden) closePanel(true); if (first) setView('ovw'); return; }
    if (id === 'view-ovw' || id === 'view-fwd' || id === 'view-back') { setView(id.slice(5)); if (!panel.hidden) closePanel(true); return; }
    if ((m = /^stage-(\w+)$/.exec(id)) && R.stages[m[1]]) {
      var k = m[1];
      if (k !== 'derived' && k !== 'mreq') setView('fwd');
      setLens(k);
      show(renderStage(k), null, k);
      return;
    }
    if ((m = /^back-(\w+)-(req|reason|orphan)$/.exec(id)) && R.back[m[1]]) { setView('back'); setLens(null); show(renderBack(m[1], m[2]), null, id); return; }
    if ((m = /^vcrm-(\w+-\d+)$/.exec(id)) && VC[m[1]]) { setView('back'); show(renderVcrmCell(m[1]), null, id); return; }
    if (id === 'vcrm-system') { setView('back'); show(renderVcrmSystem(), null, id); return; }
    var it = I[id];
    if (!it) { closePanel(true); return; }
    if (REQK[it.k] || it.k === 'area') setView('fwd');
    else if (it.k === 'mreq') setView('back');
    else if (view === 'ovw') setView('fwd');      // an element, test point, issue or parameter: its requirements lit on the tree
    show(render(id), id);
  }
  var first = false;      // a hash emptied by the browser's back button: the first view again
  window.addEventListener('hashchange', function () { first = !location.hash; route(); first = false; });
  setView('ovw');         // the overview is the first and default view; a hash routes from it
  route();

  /* ------------------------------------------------------------------ freshness: assets/latest-rev.js names the newest revision */
  var stale = $('#stale'), head = window.VIEWS_HEAD;
  if (stale && ((head && head.rev && head.rev !== body.dataset.rev) || /[?&]stale\b/.test(location.search))) {
    stale.hidden = false;
    $('#stale-detail').textContent = head && head.rev !== body.dataset.rev
      ? 'Built from ' + body.dataset.rev.slice(0, 7) + '; the project is now at ' + head.rev.slice(0, 7) + ' (' + (head.date || '') + ').'
      : 'Preview of the banner (?stale in the address).';
    relayout();
  }
  window.VIEWS_REQ = { open: function (id) { location.hash = '#' + encodeURIComponent(id); }, close: closePanel, layout: layout,
    current: function () { return current || currentList; }, lens: function () { return lens; }, view: function () { return view; } };
})();
