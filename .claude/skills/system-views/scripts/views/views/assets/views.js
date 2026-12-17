(() => {
  "use strict";
  const D = DATA, I = D.items, V = D.views;
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.getElementById("svg");
  const canvasEl = document.getElementById("canvas");
  const tip = document.getElementById("tip");
  const panel = document.getElementById("panel");
  let cur = D.root, sel = null, vb = [0, 0, 100, 100], busy = false, userZoom = false;
  const hidden = new Set();
  const A = D.areas, AI = A ? Object.fromEntries(A.items.map(a => [a.id, a])) : {};
  let litArea = null;
  const R = D.requirements ? D.requirements.items : null, RI = R ? Object.fromEntries(R.map(r => [r.id, r])) : {};
  const S = D.subreqs;
  const thumbMaps = {};
  const SID = R ? Object.fromEntries(R.filter(r => r.kind === "requirement").map(r => [r.name, r.id])) : {};
  const hist = []; let curPanel = null, replaying = false;
  function remember(st) {
    const k = JSON.stringify(st);
    if (!replaying && curPanel && JSON.stringify(curPanel) !== k) hist.push(curPanel);
    if (hist.length > 50) hist.shift();
    curPanel = st;
  }
  function goBack() {
    const st = hist.pop(); if (!st) return;
    replaying = true;
    try {
      const [t, a] = st;
      if (t === "el") { if (litArea) { litArea = null; applyLit(); markAreaRows(); } sel = a; markSelection(); renderPanel(a); }
      else if (t === "area") { litArea = a; sel = null; markSelection(); applyLit(); markAreaRows(); areaPanel(); }
      else if (t === "list") listPanel(a); else if (t === "req") reqPanel(a); else if (t === "iss") issuePanel(a); else if (t === "find") searchPanel(a);
    } finally { replaying = false; }
  }
  function paint(html) {
    panel.innerHTML = (hist.length ? `<button class="back" id="pback" title="Back to the previous details">← Back</button>` : "") + html;
    panel.scrollTop = 0; wirePanel();
    const b = document.getElementById("pback"); if (b) b.onclick = goBack;
  }
  // references in a text: SFU row identifiers and issue numbers become links when the page holds them
  function xref(t) {
    return esc(t).replace(/\b(SFU-[A-Z]{2,4}-\d+)\b/g, (m, x) => SID[x] ? `<span class="lnk" data-req="${SID[x]}">${x}</span>` : m)
      .replace(/\bISS-\d+\b/g, m => (S && S.issues[m]) || (R && R.some(r => r.kind === "issue-item" && r.name === m)) ? `<span class="lnk" data-iss="${m}">${m}</span>` : m);
  }

  const el = (tag, attrs = {}, parent = null, text = null) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) e.setAttribute(k, v);
    if (text !== null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  };
  const h = (tag, attrs = {}, html = "") => { const e = document.createElement(tag); Object.assign(e, attrs); if (html) e.innerHTML = html; return e; };
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const name = id => (I[id] ? I[id].name : id);
  const short = id => (I[id] ? (I[id].alias || I[id].name) : id);
  const isContainer = id => id === D.root || !!V[id];
  const parentOf = id => (id === D.root ? null : (I[id].parent || D.root));
  const depth = id => { let d = 0, x = id; while (x !== D.root) { x = parentOf(x); d++; } return d; };
  const viewOf = id => (isContainer(id) && id !== sel ? id : parentOf(id));
  const zoomName = d => ["zoom 0 · system context", "zoom 1 · elements of the system of interest", "zoom 2 · inside an element"][Math.min(d, 2)] + (d > 2 ? ` · level ${d}` : "");

  function wrapText(s, n) { const out = []; let cur = ""; for (const w of s.split(" ")) { if ((cur + " " + w).trim().length > n && cur) { out.push(cur); cur = w; } else cur = (cur + " " + w).trim(); } if (cur) out.push(cur); return out; }
  // ------------------------------------------------------------ geometry helpers
  function screenAspect() { const r = svg.getBoundingClientRect(); return (r.width || 1200) / (r.height || 700); }
  function fitRect(r, pad = 0.04) {
    let [x, y, w, hh] = r; const p = Math.max(w, hh) * pad; x -= p; y -= p; w += 2 * p; hh += 2 * p;
    const A = screenAspect();
    if (w / hh > A) { const nh = w / A; y -= (nh - hh) / 2; hh = nh; } else { const nw = hh * A; x -= (nw - w) / 2; w = nw; }
    return [x, y, w, hh];
  }
  function viewFit(id) { return fitRect(V[id].bounds, 0.0); }
  function setVB(r) { vb = r.slice(); svg.setAttribute("viewBox", r.map(n => n.toFixed(2)).join(" ")); }
  const ease = t => (t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
  function animVB(from, to, ms, done) {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) { setVB(to); done && done(); return; }
    const t0 = performance.now();
    const fc = [from[0] + from[2] / 2, from[1] + from[3] / 2], tc = [to[0] + to[2] / 2, to[1] + to[3] / 2];
    const step = now => {
      const t = Math.min(1, (now - t0) / ms), k = ease(t);
      const w = from[2] * Math.pow(to[2] / from[2], k), hh = from[3] * Math.pow(to[3] / from[3], k);
      const cx = fc[0] + (tc[0] - fc[0]) * k, cy = fc[1] + (tc[1] - fc[1]) * k;
      setVB([cx - w / 2, cy - hh / 2, w, hh]);
      if (t < 1) requestAnimationFrame(step); else { setVB(to); done && done(); }
    };
    requestAnimationFrame(step);
  }
  function rounded(pts, r = 8) {
    if (pts.length < 2) return "";
    let d = `M${pts[0][0]} ${pts[0][1]}`;
    for (let i = 1; i < pts.length - 1; i++) {
      const [px, py] = pts[i - 1], [x, y] = pts[i], [nx, ny] = pts[i + 1];
      const l1 = Math.hypot(x - px, y - py), l2 = Math.hypot(nx - x, ny - y);
      const rr = Math.min(r, l1 / 2, l2 / 2);
      const ax = x - (x - px) / l1 * rr, ay = y - (y - py) / l1 * rr;
      const bx = x + (nx - x) / l2 * rr, by = y + (ny - y) / l2 * rr;
      d += ` L${ax.toFixed(1)} ${ay.toFixed(1)} Q${x} ${y} ${bx.toFixed(1)} ${by.toFixed(1)}`;
    }
    const last = pts[pts.length - 1];
    return d + ` L${last[0]} ${last[1]}`;
  }

  // ------------------------------------------------------------ rendering
  function render(id) {
    cur = id;
    const v = V[id];
    svg.innerHTML = "";
    hideTip();
    svg.classList.remove("focus", "fading", "entering", "entered");
    const notes = [];
    if (v.noLinks) notes.push("The product-tree file states no interface between the parts of this view.");
    if (id !== D.root && I[id].note) notes.push("Agent’s note in the product-tree file: " + String(I[id].note).replace(/^Agent's note:\s*/, ""));
    const vn = document.getElementById("vnote");
    vn.innerHTML = `<button class="vn-h" type="button">Note on this view${notes.length > 1 ? "s (" + notes.length + ")" : ""}</button><div class="vn-b">${notes.map(n => `<p>${esc(n)}</p>`).join("")}</div>`;
    vn.querySelector(".vn-h").onclick = () => vn.classList.toggle("open");
    vn.hidden = !notes.length;
    const gFrame = el("g", { class: "fr" }, svg);
    if (v.frame) {
      const [x, y, w, hh] = v.frame;
      el("rect", { class: "frame-r", x, y, width: w, height: hh, rx: 16 }, gFrame);
      const it = I[id];
      const label = (it.soi ? `${short(id)} · system of interest` : name(id)).toUpperCase();
      const lw = label.length * 14 * 0.72 + 28;
      el("rect", { class: "frame-tab", x: x + 14, y: y + 12, width: lw, height: 26, rx: 4 }, gFrame);
      el("text", { class: "frame-t", x: x + 27, y: y + 30 }, gFrame, label);
    } else {
      el("text", { class: "frame-t", x: 40, y: 50 }, gFrame, "System context");
      el("text", { class: "frame-s", x: 40, y: 68 }, gFrame, "the system of interest as one block, with the external systems it connects to");
    }
    const gE = el("g", {}, svg), gC = el("g", {}, svg), gP = el("g", {}, svg), gN = el("g", {}, svg), gL = el("g", {}, svg);
    for (const e of v.edges) {
      const g = el("g", { class: `ed ${e.cat} ${e.kind}`, "data-id": e.id }, gE);
      const d = rounded(e.pts);
      el("path", { class: "halo", d }, g);
      el("path", { class: "ln", d }, g);
      el("path", { class: "hit", d }, g);
      if (hidden.has(e.cat)) g.classList.add("hidecat");
      g.addEventListener("mouseenter", ev => { focus({ edge: e.id }); showTip(ev, tipEdge(e)); });
      g.addEventListener("mousemove", moveTip);
      g.addEventListener("mouseleave", () => { unfocus(); hideTip(); });
      g.addEventListener("click", ev => { ev.stopPropagation(); select(e.id); });
      if (e.label) {
        const l = e.label, lg = el("g", { class: "lb" + (v.dense ? "" : " full"), "data-id": e.id }, gL);
        const [bx, by, bw, bh] = l.box;
        el("rect", { x: bx, y: by, width: bw, height: bh, rx: 3 }, lg);
        el("text", { x: l.x, y: l.y + 0.5, "text-anchor": "middle", "dominant-baseline": "middle" }, lg, l.text);
        if (hidden.has(e.cat)) lg.classList.add("hidecat");
        lg.addEventListener("click", ev => { ev.stopPropagation(); select(e.id); });
        lg.addEventListener("mouseenter", ev => { focus({ edge: e.id }); showTip(ev, tipEdge(e)); });
        lg.addEventListener("mouseleave", () => { unfocus(); hideTip(); });
      }
    }
    for (const c of v.connectors) {
      const cat = I[c.id].cat;
      el("rect", { class: "cn" + (hidden.has(cat) ? " hidecat" : ""), x: c.x - 5, y: c.y - 5, width: 10, height: 10, rx: 1.5, "data-id": c.id }, gC);
    }
    for (const p of v.ports) {
      const g = el("g", { class: "pt", "data-ids": p.ids.join(" "), "data-far": p.far }, gP);
      const [fx, fy, fw, fh] = v.frame;
      if (p.row && (p.side === "top" || p.side === "bottom")) {
        const y0 = p.side === "top" ? fy - 6 : fy + fh + 6, y1 = p.side === "top" ? p.ly + 4 : p.ly - 16;
        el("path", { class: "ar", d: `M${p.lx} ${y0}V${y1}` }, g);
      }
      el("text", { class: "tx far", x: p.lx, y: p.ly, "text-anchor": p.anchor }, g, p.text);
      g.style.cursor = "pointer";
      g.addEventListener("click", ev => { ev.stopPropagation(); select(p.far); });
      g.addEventListener("mouseenter", ev => { focus({ edges: p.ids }); showTip(ev, `<b>${esc(name(p.far))}</b><span class="t">outside this view · ${p.ids.length} interface${p.ids.length > 1 ? "s" : ""}</span>`); });
      g.addEventListener("mousemove", moveTip);
      g.addEventListener("mouseleave", () => { unfocus(); hideTip(); });
    }
    for (const n of v.nodes) drawNode(n, gN);
    svg.onclick = () => { if (!dragMoved) select(null); };
    updateChrome();
    markSelection();
    applyLit();
    if (litArea) areaPanel(); else if (!sel) renderPanel(cur === D.root ? null : cur);
  }

  function drawNode(n, parent) {
    const it = I[n.id];
    const cls = ["nd", n.dev ? "dev" : "", n.ghost ? "ghost" : "", n.ext ? "ext" : "", n.zoom ? "zoom" : ""].join(" ");
    const g = el("g", { class: cls, "data-id": n.id, tabindex: 0, role: "button", "aria-label": it.name + (n.zoom ? `, ${n.parts} parts, open` : "") }, parent);
    el("rect", { class: "bx", x: n.x, y: n.y, width: n.w, height: n.h, rx: 7 }, g);
    if (n.zoom && V[n.id]) drawThumb(n, g);
    const lh = 20, subH = n.sub ? 16 : 0;
    const blockH = n.lines.length * lh + subH;
    let ty = n.y + n.h / 2 - blockH / 2 + 15;
    if (n.zoom) ty -= 7;
    for (const line of n.lines) { el("text", { class: "t", x: n.x + n.w / 2, y: ty, "text-anchor": "middle" }, g, line); ty += lh; }
    if (n.sub) el("text", { class: "s", x: n.x + n.w / 2, y: ty - 2, "text-anchor": "middle" }, g, n.sub);
    if (n.zoom) {
      const gx = n.x + n.w - 15, gy = n.y + n.h - 14;
      el("path", { class: "zg", d: `M${gx - 6} ${gy - 2}V${gy - 6}H${gx - 2} M${gx + 2} ${gy - 6}H${gx + 6}V${gy - 2} M${gx + 6} ${gy + 2}V${gy + 6}H${gx + 2} M${gx - 2} ${gy + 6}H${gx - 6}V${gy + 2}` }, g);
      el("text", { class: "parts", x: gx - 12, y: gy + 4, "text-anchor": "end" }, g, n.parts === 1 ? "1 part" : `${n.parts} parts`);
    }
    g.addEventListener("mouseenter", ev => { focus({ node: n.id }); showTip(ev, tipNode(n)); });
    g.addEventListener("mousemove", moveTip);
    g.addEventListener("mouseleave", () => { unfocus(); hideTip(); });
    g.addEventListener("click", ev => {
      ev.stopPropagation(); hideTip();
      if (n.zoom) zoomIn(n.id); else select(n.id);
    });
    g.addEventListener("keydown", ev => { if (ev.key === "Enter") { n.zoom ? zoomIn(n.id) : select(n.id); } });
  }

  function drawThumb(n, g) {
    const c = V[n.id];
    const pad = 8;
    const bw = n.w - 2 * pad, bh = n.h - 2 * pad;
    const s = Math.min(bw / c.canvas[0], bh / c.canvas[1]);
    const ox = n.x + pad + (bw - c.canvas[0] * s) / 2, oy = n.y + pad + (bh - c.canvas[1] * s) / 2;
    thumbMaps[n.id] = { s, ox, oy };
    const small = n.h < 120 || n.w < 170;
    const t = el("g", { class: "thumb" + (small ? " tuck" : ""), transform: `translate(${ox} ${oy}) scale(${s})`, "pointer-events": "none" }, g);
    for (const e of c.edges) if (e.kind === "internal") el("path", { d: "M" + e.pts.map(p => p.join(" ")).join(" L"), "vector-effect": "non-scaling-stroke" }, t);
    for (const m of c.nodes) if (!m.ghost) el("rect", { x: m.x, y: m.y, width: m.w, height: m.h, rx: 7, "vector-effect": "non-scaling-stroke" }, t);
  }

  // ------------------------------------------------------------ focus, tooltips
  function focus(f) {
    if (busy) return;
    const v = V[cur];
    const edges = new Set(f.edges || (f.edge ? [f.edge] : []));
    const nodes = new Set();
    if (f.node) {
      nodes.add(f.node);
      for (const e of v.edges) if (e.a === f.node || e.b === f.node) edges.add(e.id);
    }
    for (const e of v.edges) if (edges.has(e.id)) { if (e.a) nodes.add(e.a); if (e.b) nodes.add(e.b); }
    svg.classList.add("focus");
    svg.querySelectorAll(".nd").forEach(x => x.classList.toggle("lit", nodes.has(x.dataset.id)));
    svg.querySelectorAll(".ed,.lb,.cn").forEach(x => x.classList.toggle("lit", edges.has(x.dataset.id)));
    svg.querySelectorAll(".pt").forEach(x => x.classList.toggle("lit", x.dataset.ids.split(" ").some(i => edges.has(i))));
  }
  function unfocus() { svg.classList.remove("focus"); svg.querySelectorAll(".lit").forEach(x => x.classList.remove("lit")); }
  function showTip(ev, html) { tip.innerHTML = html; tip.hidden = false; moveTip(ev); }
  function moveTip(ev) {
    const r = canvasEl.getBoundingClientRect();
    let x = ev.clientX - r.left + 14, y = ev.clientY - r.top + 14;
    if (x + 340 > r.width) x = ev.clientX - r.left - 14 - Math.min(340, tip.offsetWidth);
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  function hideTip() { tip.hidden = true; }
  function tipNode(n) {
    const it = I[n.id];
    const kind = it.kind === "external" ? "external system" : (it.origin || "element");
    return `<b>${esc(it.name)}</b><span class="t">${esc(kind)}${n.zoom ? ` · ${n.parts} parts · click to open` : " · click for details"}</span>`;
  }
  function tipEdge(e) {
    const it = I[e.id];
    return `<b>${esc(it.name)}</b><span class="t">${esc(D.cats[e.cat])} · ${esc(name(it.ends[0]))} — ${esc(name(it.ends[1]))}</span>`;
  }

  // ------------------------------------------------------------ zoom
  function zoomIn(id) {
    if (busy || !V[id]) return;
    const v = V[cur], n = v.nodes.find(x => x.id === id);
    if (!n) { goView(id); return; }
    busy = true; hideTip(); unfocus();
    const node = svg.querySelector(`.nd[data-id="${CSS.escape(id)}"]`);
    node.classList.add("target");
    svg.classList.add("fading");
    const target = fitRect([n.x, n.y, n.w, n.h], 0.0);
    animVB(vb, target, 520, () => {
      const tm = thumbMaps[id];
      const start = [(target[0] - tm.ox) / tm.s, (target[1] - tm.oy) / tm.s, target[2] / tm.s, target[3] / tm.s];
      sel = null; document.querySelectorAll("#tree .row.sel").forEach(r => r.classList.remove("sel"));
      render(id); setVB(start);
      svg.classList.add("entering"); void svg.getBoundingClientRect();
      svg.classList.replace("entering", "entered");
      animVB(start, viewFit(id), 480, () => { busy = false; userZoom = false; svg.classList.remove("entered"); });
    });
  }
  function zoomOut() {
    if (busy || cur === D.root) return;
    const child = cur, p = parentOf(child), pv = V[p], n = pv.nodes.find(x => x.id === child);
    busy = true; hideTip(); unfocus();
    const target = fitRect([n.x, n.y, n.w, n.h], 0.0);
    // the thumbnail mapping of the child inside its box in the parent view
    const c = V[child], pad = 8, bw = n.w - 2 * pad, bh = n.h - 2 * pad;
    const s = Math.min(bw / c.canvas[0], bh / c.canvas[1]);
    const ox = n.x + pad + (bw - c.canvas[0] * s) / 2, oy = n.y + pad + (bh - c.canvas[1] * s) / 2;
    const end = [(target[0] - ox) / s, (target[1] - oy) / s, target[2] / s, target[3] / s];
    svg.classList.add("fading");
    animVB(vb, end, 460, () => {
      render(p); setVB(target);
      svg.classList.add("entering"); void svg.getBoundingClientRect();
      svg.classList.replace("entering", "entered");
      animVB(target, viewFit(p), 520, () => { busy = false; userZoom = false; svg.classList.remove("entered"); select(child, true); });
    });
  }
  function goView(id, then) {
    if (busy) return;
    if (id === cur) { then && then(); return; }
    if (parentOf(id) === cur) { zoomIn(id); setTimeout(() => then && then(), 1100); return; }
    if (parentOf(cur) === id) { zoomOut(); setTimeout(() => then && then(), 1100); return; }
    svg.style.transition = "opacity .2s"; svg.style.opacity = 0;
    setTimeout(() => { render(id); setVB(viewFit(id)); userZoom = false; svg.style.opacity = 1; then && then(); }, 200);
  }
  function navigate(id) {
    if (id === D.root || (V[id] && !I[id]?.ext)) {
      // a container opens its own view; its selection shows its details
      goView(id, () => select(id, true));
    } else {
      goView(parentOf(id), () => select(id, true));
    }
  }

  // pan and wheel zoom
  let drag = null, dragMoved = false;
  svg.addEventListener("mousedown", ev => { if (ev.button !== 0) return; drag = { x: ev.clientX, y: ev.clientY, vb: vb.slice() }; dragMoved = false; });
  window.addEventListener("mousemove", ev => {
    if (!drag) return;
    const r = svg.getBoundingClientRect(), k = drag.vb[2] / r.width * (screenAspect() > drag.vb[2] / drag.vb[3] ? drag.vb[3] / drag.vb[2] * screenAspect() : 1);
    const dx = (ev.clientX - drag.x), dy = (ev.clientY - drag.y);
    if (Math.abs(dx) + Math.abs(dy) > 4) { dragMoved = true; svg.classList.add("panning"); }
    if (dragMoved) { setVB([drag.vb[0] - dx * k, drag.vb[1] - dy * k, drag.vb[2], drag.vb[3]]); userZoom = true; }
  });
  window.addEventListener("mouseup", () => { drag = null; svg.classList.remove("panning"); setTimeout(() => (dragMoved = false), 0); });
  svg.addEventListener("wheel", ev => {
    if (busy) return;
    ev.preventDefault();
    const r = svg.getBoundingClientRect();
    const px = vb[0] + (ev.clientX - r.left) / r.width * vb[2], py = vb[1] + (ev.clientY - r.top) / r.height * vb[3];
    const f = Math.exp(ev.deltaY * 0.0015), full = viewFit(cur);
    let w = Math.min(full[2] * 1.4, Math.max(full[2] / 6, vb[2] * f)), hh = w * vb[3] / vb[2];
    const k = w / vb[2];
    setVB([px - (px - vb[0]) * k, py - (py - vb[1]) * k, w, hh]); userZoom = true;
  }, { passive: false });
  window.addEventListener("resize", () => { if (!busy && !userZoom) setVB(viewFit(cur)); });
  window.addEventListener("keydown", ev => {
    if (ev.target.tagName === "INPUT") return;
    if (ev.key === "Escape") { if (sel) select(null); else zoomOut(); }
    if (ev.key === "0") { setVB(viewFit(cur)); userZoom = false; }
    if (ev.key === "Backspace") zoomOut();
  });
  document.getElementById("out").onclick = zoomOut;
  const shell = document.querySelector(".shell");
  for (const [bid, cls] of [["tgl-tree", "no-tree"], ["tgl-panel", "no-panel"]]) {
    const b = document.getElementById(bid);
    b.onclick = () => { shell.classList.toggle(cls); b.setAttribute("aria-pressed", shell.classList.contains(cls) ? "false" : "true");
      setTimeout(() => { if (!userZoom) setVB(viewFit(cur)); }, 30); };
  }
  document.getElementById("fit").onclick = () => { setVB(viewFit(cur)); userZoom = false; };

  // ------------------------------------------------------------ chrome: crumbs, outline, categories, legend
  function updateChrome() {
    const crumbs = document.getElementById("crumbs");
    crumbs.innerHTML = "";
    const path = [];
    for (let x = cur; x; x = parentOf(x)) path.unshift(x);
    path.forEach((x, i) => {
      const li = h("li");
      const a = h("a", { textContent: x === D.root ? "System context" : short(x) });
      a.onclick = () => goView(x);
      li.appendChild(a);
      if (i === path.length - 1) li.appendChild(h("span", { className: "lvl", textContent: zoomName(depth(x)) }));
      crumbs.appendChild(li);
    });
    document.getElementById("out").disabled = cur === D.root;
    document.querySelectorAll("#tree .row").forEach(r => r.classList.toggle("here", r.dataset.id === cur));
    for (let x = cur; x && x !== D.root; x = parentOf(x)) {
      const li = document.querySelector(`#tree li[data-id="${CSS.escape(x)}"]`);
      if (li) li.classList.remove("closed");
    }
    const v = V[cur];
    document.getElementById("hint").textContent = `${v.nodes.filter(n => !n.ghost).length} blocks · ${v.edges.length} interfaces in this view · click a block marked “parts” to open it · Esc to go back · wheel to zoom`;
  }

  function buildTree() {
    const root = document.getElementById("tree");
    const ul = h("ul");
    const add = (id, d, parentUl) => {
      const it = I[id];
      const li = h("li"); li.dataset.id = id;
      const kids = it.children || [];
      if (kids.length && d > 0) li.classList.add("closed");
      const row = h("div", { className: "row " + (it.origin === "developed" ? "dev " : "") + (it.kind === "external" ? "ext" : "") });
      row.dataset.id = id; row.style.setProperty("--d", d);
      const tw = h("span", { className: "tw", textContent: kids.length ? "▸" : "" });
      tw.onclick = ev => { ev.stopPropagation(); li.classList.toggle("closed"); tw.textContent = li.classList.contains("closed") ? "▸" : "▾"; };
      if (kids.length && !li.classList.contains("closed")) tw.textContent = "▾";
      row.append(tw, h("span", { className: "nm", textContent: it.name, title: it.name }));
      if (kids.length) row.append(h("span", { className: "k", textContent: kids.length }));
      row.onclick = () => navigate(id);
      li.appendChild(row);
      parentUl.appendChild(li);
      if (kids.length) { const sub = h("ul"); li.appendChild(sub); kids.forEach(k => add(k, d + 1, sub)); }
    };
    const top = h("li"); top.dataset.id = D.root;
    const trow = h("div", { className: "row" }); trow.dataset.id = D.root; trow.style.setProperty("--d", 0);
    trow.append(h("span", { className: "tw", textContent: "" }), h("span", { className: "nm", textContent: "System context" }));
    trow.onclick = () => goView(D.root);
    top.appendChild(trow); ul.appendChild(top);
    D.contextChildren.forEach(k => add(k, 0, ul));
    root.appendChild(ul);
    const find = document.getElementById("find");
    let ft = null;
    if (R) {
      find.placeholder = "Find an element, a requirement, any text";
      find.addEventListener("keydown", ev => { if (ev.key === "Enter" && find.value.trim().length >= 2) { clearTimeout(ft); clearLit(); searchPanel(find.value.trim()); } });
      find.addEventListener("input", () => { clearTimeout(ft); const q = find.value.trim(); if (q.length >= 3) ft = setTimeout(() => { clearLit(); searchPanel(q); }, 350); });
    }
    find.addEventListener("input", () => {
      const q = find.value.trim().toLowerCase();
      document.querySelectorAll("#tree li").forEach(li => {
        if (!q) { li.classList.remove("hide"); return; }
        const it = I[li.dataset.id];
        const hit = it && (it.name.toLowerCase().includes(q) || (it.alias || "").toLowerCase().includes(q) || it.id.toLowerCase() === q);
        li.dataset.hit = hit ? "1" : "";
      });
      if (!q) return;
      document.querySelectorAll("#tree li").forEach(li => {
        const any = li.dataset.hit === "1" || li.querySelector('li[data-hit="1"]');
        li.classList.toggle("hide", !any);
        if (any && li.querySelector('li[data-hit="1"]')) li.classList.remove("closed");
      });
    });
  }

  function swatch(cat, w = 26) {
    const s = el("svg", { width: w, height: 10, viewBox: `0 0 ${w} 10` });
    const g = el("g", { class: `ed ${cat}` }, s);
    el("path", { class: "ln", d: `M1 5H${w - 1}` }, g);
    return s;
  }
  function buildCats() {
    const box = document.getElementById("cats");
    const count = {};
    for (const it of Object.values(I)) if (it.kind === "interface") count[it.cat] = (count[it.cat] || 0) + 1;
    for (const [k, label] of Object.entries(D.cats)) {
      const b = h("button", { className: "cat", type: "button", title: "Show or hide this category of interfaces" });
      b.dataset.cat = k;
      b.setAttribute("aria-pressed", "true");
      b.append(swatch(k), h("span", { textContent: label }), h("span", { className: "n", textContent: count[k] || 0 }));
      b.onclick = () => {
        const on = b.getAttribute("aria-pressed") === "true";
        b.setAttribute("aria-pressed", on ? "false" : "true");
        on ? hidden.add(k) : hidden.delete(k);
        svg.querySelectorAll(".ed,.lb,.cn").forEach(x => { const c = I[x.dataset.id]?.cat; if (c) x.classList.toggle("hidecat", hidden.has(c)); });
      };
      box.appendChild(b);
    }
  }
  const PRESETS = [["All interfaces", null]];
  function buildPresets() {
    const box = document.getElementById("presets");
    PRESETS.forEach(([label, cats], i) => {
      const b = h("button", { type: "button", textContent: label });
      b.setAttribute("aria-pressed", i === 0 ? "true" : "false");
      b.onclick = () => {
        box.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
        hidden.clear();
        if (cats) Object.keys(D.cats).forEach(k => { if (!cats.includes(k)) hidden.add(k); });
        document.querySelectorAll("#cats .cat").forEach(c => c.setAttribute("aria-pressed", hidden.has(c.dataset.cat) ? "false" : "true"));
        svg.querySelectorAll(".ed,.lb,.cn").forEach(x => { const c = I[x.dataset.id]?.cat; if (c) x.classList.toggle("hidecat", hidden.has(c)); });
      };
      box.appendChild(b);
    });
  }
  function buildLegend() {
    const lg = document.getElementById("legend");
    const item = (svgHtml, text) => { const s = h("span", { className: "sw" }); s.innerHTML = svgHtml + `<span>${text}</span>`; lg.appendChild(s); };
    item('<svg width="30" height="16"><rect x="1" y="1" width="28" height="14" rx="3" fill="#fff" stroke="oklch(0.55 0.02 255)" stroke-width="1.4"/></svg>', "off-the-shelf element");
    item('<svg width="30" height="16"><rect x="1" y="1" width="28" height="14" rx="3" fill="oklch(0.955 0.03 265)" stroke="oklch(0.48 0.12 265)" stroke-width="1.4"/></svg>', "developed element");
    item('<svg width="30" height="16"><rect x="1" y="1" width="28" height="14" rx="3" fill="oklch(0.97 0.004 250)" stroke="oklch(0.55 0.02 255)" stroke-width="1.4" stroke-dasharray="4 3"/></svg>', "external system");
    item('<svg width="16" height="16"><path d="M2 6V2H6M10 2H14V6M14 10V14H10M6 14H2V10" fill="none" stroke="oklch(0.5 0.02 255)" stroke-width="1.4"/></svg>', "has parts: click to open");
    item('<svg width="14" height="14"><rect x="2" y="2" width="10" height="10" rx="1.5" fill="#fff" stroke="oklch(0.22 0.02 255)" stroke-width="1.4"/></svg>', "interface crossing the boundary");
    item("", "Lines carry no direction: the product-tree file names the two ends of an interface only.");
  }

  // ------------------------------------------------------------ panel
  function select(id, keepView = false) {
    if (id && AI[id]) { selectArea(id); return; }
    if (litArea) { litArea = null; applyLit(); markAreaRows(); }
    sel = id;
    markSelection();
    renderPanel(id || (cur === D.root ? null : cur));
    document.querySelectorAll("#tree .row").forEach(r => r.classList.toggle("sel", r.dataset.id === id));
  }
  function markSelection() {
    svg.querySelectorAll(".sel").forEach(x => x.classList.remove("sel"));
    if (!sel) return;
    svg.querySelectorAll(`[data-id="${CSS.escape(sel)}"]`).forEach(x => x.classList.add("sel"));
  }
  const link = (id, text) => `<span class="lnk" data-go="${esc(id)}">${esc(text ?? name(id))}</span>`;
  function pathOf(id) { const p = []; for (let x = parentOf(id); x && x !== D.root; x = parentOf(x)) p.unshift(x); return p; }
  function srcHtml(s) {
    const docs = D.meta.documents || {};
    const doc = docs[s.doc] || {};
    const base = D.meta.srcBase;
    let where = esc(s.doc), href = null;
    if (s.doc === "issues") { where = `issues list · ${esc(s.issue)}`; href = base + (doc.file || ""); }
    else if (doc.form === "pdf") { where = `${esc(doc.file.split("/").pop())} · §${esc(s.section)} · p. ${esc(s.page)}`; href = `${base}${doc.file}#page=${s.page}`; }
    else if (doc.form === "html") { where = `${esc(doc.file.split("/").pop())} · §${esc(s.section)}`; href = `${base}${doc.file}#:~:text=${encodeURIComponent((s.quote || "").slice(0, 80))}`; }
    return `<div class="src"><q>${esc(s.quote)}</q><span class="where">${href ? `<a href="${esc(href)}" target="_blank" rel="noopener">${where}</a>` : where}</span></div>`;
  }
  function noteHtml(n) {
    if (!n) return "";
    const t = String(n).replace(/^Agent's note:\s*/, "");
    return `<div class="note"><span class="caps">Agent's note in the product-tree file</span>${esc(t)}</div>`;
  }
  function renderPanel(id) {
    remember(["el", id || null]);
    if (!id) { paint(overviewHtml()); return; }
    const it = I[id];
    let html = "";
    if (it.kind === "interface") {
      html += `<div class="kind"><span class="chip">interface</span><span class="chip">${esc(D.cats[it.cat])}</span></div>`;
      html += `<h2>${esc(it.name)}</h2><span class="idl">${esc(id)}</span>`;
      html += `<h3>Between</h3><ul class="iflist">` + it.ends.map(e => `<li><span></span><span>${link(e)}<span class="other">${pathOf(e).map(short).map(esc).join(" › ") || "outside the system of interest"}</span></span></li>`).join("") + `</ul>`;
      const fl = it.flow_items || [];
      html += `<h3>Flow items (${fl.length})</h3><ul class="flows">` + fl.map(f => `<li><span class="chip">${esc(f.kind)}</span>${esc(f.item)}</li>`).join("") + `</ul>`;
      if ((it.delegated_to || []).length) html += `<h3>Delegated to</h3><p>${it.delegated_to.map(x => link(x)).join(" · ")}</p><p class="lead">The interface enters the system of interest at its boundary and is delegated to these elements; the drawing ends the line on the first.</p>`;
      html += `<p class="lead" style="margin-top:8px">The product tree names the two ends and the flow items; it states no direction. The line is drawn by the kind of its first flow item.</p>`;
      const views = Object.values(V).filter(v => v.edges.some(e => e.id === id)).map(v => v.id);
      html += `<h3>Drawn in</h3><p>${views.map(v => `<span class="lnk" data-view="${esc(v)}">${esc(v === D.root ? "System context" : short(v))}</span>`).join(" · ")}</p>`;
    } else {
      const chips = [it.soi ? `<span class="chip soi">system of interest</span>` : "",
        it.kind === "external" ? `<span class="chip ext">external system</span>` : `<span class="chip ${it.origin === "developed" ? "dev" : ""}">${esc(it.origin || "element")}</span>`,
        it.owner ? `<span class="chip">owner ${esc(it.owner)}</span>` : ""].join("");
      html += `<div class="kind">${chips}</div><h2>${esc(it.name)}</h2><span class="idl">${esc(id)}</span>`;
      html += `<dl class="kv" style="margin-top:10px">`;
      const pp = pathOf(id);
      html += `<dt>Part of</dt><dd>${pp.length ? pp.map(x => link(x, short(x))).join(" › ") : (it.kind === "external" ? "outside the system of interest" : "—")}</dd>`;
      if (it.constraint) html += `<dt>Constraint</dt><dd>${esc(it.constraint)}</dd>`;
      if (it.children.length) html += `<dt>Parts</dt><dd>${it.children.length} · <span class="lnk" data-view="${esc(id)}">open its inside</span></dd>`;
      html += `</dl>`;
      if (it.children.length) html += `<ul class="parts-list" style="margin-top:6px">` + it.children.map(k => `<li>${link(k)}</li>`).join("") + `</ul>`;
      const direct = it.ifaces.map(f => I[f]);
      const crossing = V[id] ? V[id].edges.filter(e => e.kind !== "internal").map(e => I[e.id]) : [];
      const list = V[id] ? crossing : direct;
      html += `<h3>${V[id] ? "Interfaces at its boundary" : "Interfaces"} (${list.length})</h3>`;
      if (!list.length) html += `<p class="empty">The product-tree file names no interface of this ${it.kind === "external" ? "system" : "element"}.</p>`;
      html += `<ul class="iflist">` + list.map(f => {
        const other = f.ends.find(e => e !== id && !(I[id].children.length && isInside(e, id))) || f.ends[1];
        return `<li><span class="sw"></span><span>${link(f.id)}<span class="other">to ${esc(name(other))}</span></span></li>`;
      }).join("") + `</ul>`;
    }
    html += areasOfHtml(id);
    html += reqsForHtml(id);
    if (it.sources && it.sources.length) html += `<h3>Sources (${it.sources.length})</h3>` + it.sources.map(srcHtml).join("");
    html += noteHtml(it.note);
    paint(html);
    if (it.kind !== "interface") {
      panel.querySelectorAll(".iflist .sw").forEach((s, i) => {
        const lst = V[id] ? V[id].edges.filter(e => e.kind !== "internal").map(e => I[e.id]) : it.ifaces.map(f => I[f]);
        if (lst[i]) s.appendChild(swatch(lst[i].cat, 18));
      });
    }
  }
  function isInside(x, c) { for (let p = parentOf(x); p; p = parentOf(p)) if (p === c) return true; return false; }
  function wirePanel() {
    panel.querySelectorAll("[data-go]").forEach(a => a.onclick = () => { const id = a.dataset.go; if (I[id].kind === "interface") { select(id); showEdgeView(id); } else navigate(id); });
    panel.querySelectorAll("[data-area]").forEach(a => a.onclick = () => { if (litArea === a.dataset.area) areaPanel(); else selectArea(a.dataset.area); });
    panel.querySelectorAll("[data-req]").forEach(a => a.onclick = () => reqPanel(a.dataset.req));
    panel.querySelectorAll("[data-iss]").forEach(a => a.onclick = () => issuePanel(a.dataset.iss));
    panel.querySelectorAll("[data-list]").forEach(a => a.onclick = () => listPanel(a.dataset.list));
    panel.querySelectorAll("[data-view]").forEach(a => a.onclick = () => { const id = a.dataset.view; goView(id, () => select(sel, true)); });
  }
  function showEdgeView(id) {
    if (V[cur].edges.some(e => e.id === id)) { markSelection(); return; }
    const views = Object.values(V).filter(v => v.edges.some(e => e.id === id && e.kind === "internal"));
    const v = views[0] || Object.values(V).find(v => v.edges.some(e => e.id === id));
    if (v) goView(v.id, () => { sel = id; markSelection(); });
  }
  // ------------------------------------------------------------ layer 2: functional areas
  function areasOfHtml(id) {
    if (!A) return "";
    const hits = A.items.filter(a => a.anchors.includes(id));
    if (!hits.length) return "";
    return `<h3>Functional areas (${hits.length})</h3><p>${hits.map(a => `<span class="lnk" data-area="${esc(a.id)}">${esc(a.name)}</span>`).join(" · ")}</p>`;
  }
  function visibleOf(id) {            // the block or line of the current view that shows item id, or null
    const v = V[cur];
    if (!I[id]) return null;
    if (I[id].kind === "interface") return v.edges.some(e => e.id === id) ? id : null;
    for (let x = id; x; x = parentOf(x)) if (v.nodes.some(n => n.id === x)) return x;
    return null;
  }
  function applyLit() {
    svg.classList.toggle("lit", !!litArea);
    svg.querySelectorAll(".on").forEach(x => x.classList.remove("on"));
    if (!litArea) return;
    const ids = new Set(AI[litArea].anchors.map(visibleOf).filter(Boolean));
    ids.forEach(i => svg.querySelectorAll(`[data-id="${CSS.escape(i)}"]`).forEach(x => x.classList.add("on")));
    svg.querySelectorAll(".pt").forEach(p => { if (p.dataset.ids.split(" ").some(i => ids.has(i))) p.classList.add("on"); });
  }
  function markAreaRows() { document.querySelectorAll("#areas .row").forEach(r => r.classList.toggle("sel", r.dataset.area === litArea)); }
  function selectArea(id) {
    litArea = id === litArea ? null : id;
    sel = null; markSelection(); applyLit(); markAreaRows();
    if (!litArea) { renderPanel(cur === D.root ? null : cur); return; }
    areaPanel();
  }
  function areaPanel() {
    const id = litArea, a = AI[id];
    remember(["area", id]);
    const secs = A.sections.filter(s => s.area === id);
    const notes = A.sections.filter(s => s.area !== id && (s.note || "").includes(id));
    const shown = a.anchors.filter(visibleOf).length;
    let html = `<div class="kind"><span class="chip area">functional area</span></div><h2>${esc(a.name)}</h2><span class="idl">${esc(a.id)}</span>`;
    html += `<p class="lead" style="margin-top:8px">${esc(a.subject)}</p>`;
    html += reqHtml(id);
    html += `<h3>Basis in the product tree (${a.anchors.length})</h3><p class="lead">${shown} of ${a.anchors.length} shown in this view; the others are inside a block or in another view.</p><ul class="parts-list">` + a.anchors.map(x => `<li>${link(x)}</li>`).join("") + `</ul>`;
    html += `<h3>Sections of the source (${secs.length})</h3><ul class="secs">` + secs.map(s => `<li><b>§${esc(s.section)}</b>${s.note ? ` <span class="other">${esc(s.note)}</span>` : ""}</li>`).join("") + `</ul>`;
    if (notes.length) html += `<h3>Named in the note of another section (${notes.length})</h3><ul class="secs">` + notes.map(s => `<li><b>§${esc(s.section)}</b> <span class="other">${esc(s.area)} · ${esc(s.note)}</span></li>`).join("") + `</ul>`;
    if (R) {
      const own = secs.map(s => String(s.section));
      const cites = x => own.some(o => x === o || x.startsWith(o + "."));
      const other = R.filter(r => r.kind === "requirement" && r.area !== id && (r.sections || []).some(cites));
      if (other.length) html += `<h3>Rows of other areas citing its sections (${other.length})</h3><p class="lead">Stated requirements placed in another area whose source cites a section of this one.</p><ul class="reqs">${other.map(r => reqLi(r, true)).join("")}</ul>`;
    }
    paint(html);
  }
  function buildAreas() {
    const box = document.getElementById("areas");
    if (!A) { box.hidden = true; return; }
    const count = id => A.sections.filter(s => s.area === id).length;
    const none = A.sections.filter(s => s.area === "none").length;
    box.innerHTML = `<p class="caps">Functional areas (${A.items.length})</p>`;
    A.items.forEach(a => {
      const r = h("div", { className: "row" }); r.dataset.area = a.id;
      const k = (R ? reqsOf(a.id).filter(r => r.status !== "rejected").length + " req · " : "") + "§" + count(a.id);
      r.append(h("span", { className: "nm", textContent: a.name, title: a.subject }), h("span", { className: "k", textContent: k }));
      r.onclick = () => selectArea(a.id);
      box.appendChild(r);
    });
    if (R) [["none", "No area", reqsOf("none").length + " req"], ["parameters", "Parameters", R.filter(r => r.kind === "parameter").length + ""]].forEach(([key, nm, k]) => {
      const r = h("div", { className: "row extra" }); r.dataset.list = key;
      r.append(h("span", { className: "nm", textContent: nm }), h("span", { className: "k", textContent: k }));
      r.onclick = () => listPanel(key);
      box.appendChild(r);
    });
    box.appendChild(h("p", { className: "lead", textContent: `${none} of ${A.sections.length} sections in no area` }));
  }
  // ------------------------------------------------------------ layer 3: stated requirements
  function reqsOf(area, kind = "requirement") { return R ? R.filter(r => r.kind === kind && r.area === area) : []; }
  const clip = (t, n) => (t.length > n ? t.slice(0, n - 1) + "…" : t);
  const nSub = id => S ? S.items.filter(x => x.kind === "subrequirement" && x.anchors[0] === id).length : 0;
  const reqTag = (r, area) => {
    const t = [];
    if (r.status === "rejected") t.push("rejected");
    const n = r.kind === "requirement" ? nSub(r.id) : 0;
    if (n) t.push(n + " subreq.");
    if (area && r.area && AI[r.area]) t.push(AI[r.area].name);
    return t.length ? ` <span class="tag">${esc(t.join(" · "))}</span>` : "";
  };
  const reqLi = (r, area) => `<li><span class="lnk" data-req="${esc(r.id)}">${esc(r.name)}</span>${reqTag(r, area)} <span class="other">${esc(clip(r.text || r.value || "", 160))}</span></li>`;
  function reqsForHtml(id) {
    if (!R) return "";
    const it = I[id];
    let html = "";
    const hits = A ? A.items.filter(a => a.anchors.includes(id)) : [];
    if (hits.length) {
      html += `<h3>Requirements of its areas</h3>`;
      html += hits.map(a => { const rs = reqsOf(a.id); return `<details class="rq"><summary>${esc(a.name)} <span class="tag">${rs.length} req</span></summary><ul class="reqs">${rs.map(r => reqLi(r)).join("")}</ul></details>`; }).join("");
    }
    const names = [...new Set([it.alias, it.name, (it.name || "").split(" (")[0]].filter(x => x && x.length >= 3))];
    const rx = names.map(n => new RegExp("(^|[^A-Za-z0-9])" + n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "($|[^A-Za-z0-9])"));
    const texts = r => [r.text || ""].concat(S ? S.items.filter(x => x.anchors[0] === r.id).map(x => (x.when || "") + " " + (x.text || "")) : []);
    const named = rx.length ? R.filter(r => r.kind === "requirement" && texts(r).some(t => rx.some(re => re.test(t)))) : [];
    if (named.length) html += `<h3>Rows whose text names it (${named.length})</h3><p class="lead">Text match on “${esc(names.join("”, “"))}” in the stated text and its subrequirements; not an allocation.</p><ul class="reqs">${named.map(r => reqLi(r, true)).join("")}</ul>`;
    return html;
  }
  function reqHtml(area) {
    if (!R) return "";
    const rs = reqsOf(area), is = reqsOf(area, "issue-item");
    let html = `<h3>Stated requirements (${rs.length})</h3>` + (rs.length ? `<ul class="reqs">${rs.map(r => reqLi(r)).join("")}</ul>` : `<p class="empty">No stated requirement is placed in this area.</p>`);
    if (is.length) html += `<h3>Source gaps (${is.length})</h3><p class="lead">Places where the source document is a stub or lacks the content.</p><ul class="reqs">${is.map(r => reqLi(r)).join("")}</ul>`;
    return html;
  }
  function clearLit() { if (litArea) { litArea = null; applyLit(); markAreaRows(); } sel = null; markSelection(); }
  function listPanel(key) {
    clearLit();
    remember(["list", key]);
    document.querySelectorAll("#areas .row").forEach(r => r.classList.toggle("sel", r.dataset.list === key));
    let html;
    if (key === "parameters") {
      const ps = R.filter(r => r.kind === "parameter");
      html = `<div class="kind"><span class="chip req">parameters</span></div><h2>Parameters (${ps.length})</h2><p class="lead">The rows of the parameters index of the source, as imported; no area is given to a parameter.</p><ul class="reqs">` +
        ps.map(p => `<li><span class="lnk" data-req="${esc(p.id)}">${esc(p.name)}</span> <span class="other">${esc(clip([p.value, p.unit].filter(x => x && x !== "—").join(" "), 80))}</span></li>`).join("") + `</ul>`;
    } else {
      html = `<div class="kind"><span class="chip req">no area</span></div><h2>Rows in no functional area</h2><p class="lead">Stated requirements and source gaps placed in no functional area when the source was imported.</p>` + reqHtml("none");
    }
    paint(html);
  }
  // ------------------------------------------------------------ layer 4: subrequirements
  function subHtml(row) {
    if (!S) return "";
    const kids = p => S.items.filter(x => x.kind === "subrequirement" && x.parent === p);
    const tree = p => { const k = kids(p); return k.length ? `<ul class="subs">${k.map(x => `<li>${x.when ? `<b>${xref(x.when)}</b> ` : ""}${xref(x.text)}${x.note ? ` <span class="other">${xref(x.note)}</span>` : ""}<span class="idl"> ${esc(x.id)}</span>${tree(x.id)}</li>`).join("")}</ul>` : ""; };
    const n = S.items.filter(x => x.kind === "subrequirement" && x.anchors[0] === row).length;
    const rw = S.items.filter(x => x.kind === "reworded-subrequirement" && x.anchors[0] === row);
    const nr = S.not_requirement.filter(x => x.row === row);
    let html = n ? `<h3>Subrequirements (${n}, verbatim)</h3>${tree(row)}` : (RI[row] && RI[row].kind === "requirement" ? `<h3>Subrequirements</h3><p class="empty">Singular: kept whole.</p>` : "");
    if (rw.length) html += `<h3>Reworded subrequirements (${rw.length})</h3><p class="lead">Added by the requirements analysis for a condition or value the text states; draft until its open issue closes.</p><ul class="subs rw">` + rw.map(x => `<li>${xref(x.text)} ${S.issues[x.issue] ? `<span class="chip req lnk" data-iss="${esc(x.issue)}" title="${esc(S.issues[x.issue])}">${esc(x.issue)}</span>` : `<span class="chip req">${esc(x.issue)}</span>`}<span class="other">${x.quotes.map(q => `§${esc(q.section)} “${esc(q.exact)}”`).join(" · ")}</span></li>`).join("") + `</ul>`;
    const iss = [...new Set(rw.map(x => x.issue))].filter(i => S.issues[i]);
    if (iss.length) html += iss.map(i => `<div class="note"><span class="caps">${esc(i)}</span>${xref(S.issues[i])}</div>`).join("");
    if (nr.length) html += `<h3>Not a requirement statement (${nr.length})</h3><ul class="subs">` + nr.map(x => `<li>“${esc(x.exact)}” <span class="other">${esc(x.why)}</span></li>`).join("") + `</ul>`;
    return html;
  }
  function reqPanel(id) {
    remember(["req", id]);
    const r = RI[id], doc = Object.values(D.meta.documents || {}).find(d => d.form === "html");
    const kn = { requirement: "stated requirement", parameter: "parameter", "issue-item": "source gap" }[r.kind];
    const where = r.area ? (r.area === "none" ? `<span class="lnk" data-list="none">no area</span>` : `<span class="lnk" data-area="${esc(r.area)}">${esc((AI[r.area] || {}).name || r.area)}</span>`) : `<span class="lnk" data-list="parameters">parameters</span>`;
    let html = `<div class="kind"><span class="chip req">${kn}</span>${r.status === "rejected" ? `<span class="chip">rejected</span>` : ""}</div><h2>${esc(r.name)}</h2><span class="idl">${esc(r.id)}</span>`;
    html += `<dl class="kv" style="margin-top:10px"><dt>In</dt><dd>${where}</dd>`;
    for (const [k, lab] of [["value", "Value"], ["unit", "Unit"], ["apply", "Apply mechanism"], ["notes", "Notes"], ["source_cell", "Source cell"], ["subtype", "Subtype"], ["mark", "Mark"]])
      if (r[k]) html += `<dt>${lab}</dt><dd>${xref(r[k])}</dd>`;
    html += `</dl>`;
    if (r.text) {
      const sec = (r.sections || []).map(x => "§" + x).join(", ");
      const href = doc ? `${D.meta.srcBase}${doc.file}#:~:text=${encodeURIComponent(r.text.slice(0, 80))}` : null;
      const w = `${doc ? esc(doc.file.split("/").pop()) + " · " : ""}${esc(sec)}`;
      html += `<h3>${r.kind === "requirement" ? "Requirement, as stated" : "Source"}</h3><div class="src"><q>${xref(r.text)}</q><span class="where">${href ? `<a href="${esc(href)}" target="_blank" rel="noopener">${w}</a>` : w}</span></div>`;
    } else if ((r.sections || []).length) html += `<h3>Source</h3><p>${r.sections.map(x => "§" + esc(x)).join(", ")}</p>`;
    html += subHtml(id);
    paint(html);
  }
  function issuePanel(name) {
    remember(["iss", name]);
    const it = R && R.find(r => r.kind === "issue-item" && r.name === name);
    if (it) { replaying = true; try { reqPanel(it.id); } finally { replaying = false; } curPanel = ["iss", name]; return; }
    const rw = S ? S.items.filter(x => x.kind === "reworded-subrequirement" && x.issue === name) : [];
    const rows = [...new Set(rw.map(x => x.anchors[0]))].map(x => RI[x]).filter(Boolean);
    let html = `<div class="kind"><span class="chip req">open issue</span></div><h2>${esc(name)}</h2>`;
    html += `<div class="note" style="margin-top:10px">${xref((S && S.issues[name]) || "Not in the issues list held by this page.")}</div>`;
    if (rows.length) html += `<h3>Rows it flags (${rows.length})</h3><ul class="reqs">${rows.map(r => reqLi(r, true)).join("")}</ul>`;
    if (rw.length) html += `<h3>Reworded subrequirements it flags (${rw.length})</h3><ul class="subs rw">${rw.map(x => `<li>${xref(x.text)}<span class="idl"> ${esc(x.id)}</span></li>`).join("")}</ul>`;
    paint(html);
  }
  function searchPanel(q) {
    remember(["find", q]);
    const ql = q.toLowerCase(), has = t => (t || "").toLowerCase().includes(ql);
    const snip = t => { const i = t.toLowerCase().indexOf(ql); if (i < 0) return clip(t, 160); const a = Math.max(0, i - 60); return (a ? "…" : "") + t.slice(a, i + ql.length + 90) + (i + ql.length + 90 < t.length ? "…" : ""); };
    const rowHit = {};
    for (const r of R || []) if (r.kind === "requirement" && (has(r.name) || r.id.toLowerCase() === ql || has(r.text) || has(r.value))) rowHit[r.id] = has(r.text) ? r.text : (r.value || r.text);
    for (const x of S ? S.items : []) { const t = ((x.when || "") + " " + (x.text || "")).trim(); if (!rowHit[x.anchors[0]] && (has(t) || x.id.toLowerCase() === ql)) rowHit[x.anchors[0]] = t; }
    const ps = (R || []).filter(r => r.kind === "parameter" && (has(r.name) || has(r.value) || has(r.notes)));
    const gaps = (R || []).filter(r => r.kind === "issue-item" && (has(r.name) || has(r.text)));
    const iss = S ? Object.entries(S.issues).filter(([k, v]) => has(k) || has(v)) : [];
    const els = Object.values(I).filter(it => it.name && (has(it.name) || has(it.alias)));
    let html = `<div class="kind"><span class="chip req">search</span></div><h2>“${esc(q)}”</h2>`;
    const rows = Object.keys(rowHit).map(k => RI[k]).filter(Boolean);
    html += `<h3>Requirements (${rows.length})</h3>` + (rows.length ? `<ul class="reqs">${rows.map(r => `<li><span class="lnk" data-req="${esc(r.id)}">${esc(r.name)}</span>${reqTag(r, true)} <span class="other">${esc(snip(rowHit[r.id] || ""))}</span></li>`).join("")}</ul>` : `<p class="empty">None.</p>`);
    if (els.length) html += `<h3>Elements and interfaces (${els.length})</h3><ul class="reqs">${els.map(it => `<li>${link(it.id)}</li>`).join("")}</ul>`;
    if (ps.length) html += `<h3>Parameters (${ps.length})</h3><ul class="reqs">${ps.map(p => `<li><span class="lnk" data-req="${esc(p.id)}">${esc(p.name)}</span> <span class="other">${esc(clip([p.value, p.unit].filter(x => x && x !== "—").join(" "), 80))}</span></li>`).join("")}</ul>`;
    if (iss.length) html += `<h3>Open issues (${iss.length})</h3><ul class="reqs">${iss.map(([k, v]) => `<li><span class="lnk" data-iss="${esc(k)}">${esc(k)}</span> <span class="other">${esc(snip(v))}</span></li>`).join("")}</ul>`;
    if (gaps.length) html += `<h3>Source gaps (${gaps.length})</h3><ul class="reqs">${gaps.map(r => reqLi(r)).join("")}</ul>`;
    paint(html);
  }
  function overviewHtml() {
    const c = D.meta.counts;
    const ex = (D.meta.exclusions || []).map(x => `<li><b>${esc(x.name)}</b> — ${esc(x.reason)}</li>`).join("");
    return `<p class="caps">How to read this page</p>
      <h2>One drawing, opened level by level</h2>
      <p class="lead">The context shows the system of interest as one block with the systems it connects to. A block marked “parts” opens in place: its inside fills the view, and the lines that leave it end on its frame, labelled with the block they go to.</p>
      <dl class="kv" style="margin-top:12px">
        <dt>External</dt><dd>${c.external} systems</dd>
        <dt>Elements</dt><dd>${c.element}: ${c.off_the_shelf} off-the-shelf, ${c.developed} developed</dd>
        <dt>Interfaces</dt><dd>${c.interface}</dd>
        <dt>Source</dt><dd>${esc(D.meta.source)}<br><span class="idl">${esc(D.meta.revision)}</span></dd>
      </dl>
      <h3>Reading the drawing</h3>
      <p class="lead">Hover a block or a line to trace its interfaces. Click a line or a block without parts to see its sources here, each with its quote and a link to the page of the document. The categories at the top show or hide lines; each line takes the kind of the first flow item of its interface (data, signal, clock, control, energy, material).</p>
      <h3>Layers</h3><ul class="excl">${(D.meta.layers || []).map(l => `<li><b>${l.layer} · ${esc(l.name)}</b> — ${esc(l.process)} activity ${esc(l.activity)} · ${esc(Object.entries(l.built_from).map(([f, r]) => f + " " + r).join("; "))}</li>`).join("")}</ul>
      <h3>Left out of the product tree (${(D.meta.exclusions || []).length})</h3><ul class="excl">${ex}</ul>`;
  }

  // ------------------------------------------------------------ start
  document.getElementById("meta").innerHTML =
    `Generated from the product tree · <b>${D.meta.counts.external}</b> external systems · <b>${D.meta.counts.element}</b> elements · <b>${D.meta.counts.interface}</b> interfaces · ${esc(D.meta.revision)}`;
  document.getElementById("h1").textContent = (D.meta.layers || []).map(l => l.name).join(" · ") || "Views of the work products";
  buildTree(); buildAreas(); buildCats(); buildPresets(); buildLegend();
  (() => {            // drag the left edge of the details panel to widen it
    const shell = panel.parentElement, hd = h("div", { className: "pw-handle", title: "Drag to resize the details" });
    shell.appendChild(hd);
    hd.addEventListener("pointerdown", ev => {
      ev.preventDefault(); hd.setPointerCapture(ev.pointerId);
      const mv = e => { const w = Math.max(300, Math.min(window.innerWidth * 0.6, shell.getBoundingClientRect().right - e.clientX)); shell.style.setProperty("--pw", w + "px"); };
      const up = () => { hd.removeEventListener("pointermove", mv); hd.removeEventListener("pointerup", up); window.dispatchEvent(new Event("resize")); };
      hd.addEventListener("pointermove", mv); hd.addEventListener("pointerup", up);
    });
  })();
  render(D.root); setVB(viewFit(D.root));
  select(null);
  window.__views = { zoomIn, zoomOut, goView, navigate, select, selectArea, reqPanel, listPanel, issuePanel, searchPanel, goBack, get lit() { return litArea; }, get cur() { return cur; }, get busy() { return busy; }, get sel() { return sel; } };
})();
