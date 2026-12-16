// Block diagram of the explorer (EXP.R7, EXP.R36, EXP.R37): one view per container of the product tree, drawn from
// the geometry that `diagram.py` computes. Taken from the WI-020 explorer (REUSE.md): rendering of boxes, lines,
// frame ports and thumbnails, focus on hover, wheel zoom and pan; the zoom animation and the interface-category
// filter left out; a path of the thread (a direction) marked on boxes and lines.
function makeDiagram(svg, D, on) {
  "use strict";
  const I = D.items, V = D.views, NS = "http://www.w3.org/2000/svg";
  let cur = D.root, sel = null, vb = [0, 0, 100, 100], path = null, drag = null, dragMoved = false;
  const el = (tag, attrs = {}, parent = null, text = null) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) e.setAttribute(k, v);
    if (text !== null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  };
  const name = id => (I[id] ? (I[id].name || I[id].lab) : id);
  const parentOf = id => (id === D.root ? null : (I[id] && I[id].parent && V[I[id].parent] ? I[id].parent : D.root));
  function screenAspect() { const r = svg.getBoundingClientRect(); return (r.width || 1200) / (r.height || 700); }
  function fitRect(r, pad = 0.03) {
    let [x, y, w, hh] = r; const p = Math.max(w, hh) * pad; x -= p; y -= p; w += 2 * p; hh += 2 * p;
    const A = screenAspect();
    if (w / hh > A) { const nh = w / A; y -= (nh - hh) / 2; hh = nh; } else { const nw = hh * A; x -= (nw - w) / 2; w = nw; }
    return [x, y, w, hh];
  }
  function setVB(r) { vb = r.slice(); svg.setAttribute("viewBox", r.map(n => n.toFixed(2)).join(" ")); }
  function fit() { if (V[cur]) setVB(fitRect(V[cur].bounds)); }
  function rounded(pts, r = 8) {
    if (pts.length < 2) return "";
    let d = `M${pts[0][0]} ${pts[0][1]}`;
    for (let i = 1; i < pts.length - 1; i++) {
      const [px, py] = pts[i - 1], [x, y] = pts[i], [nx, ny] = pts[i + 1];
      const l1 = Math.hypot(x - px, y - py) || 1, l2 = Math.hypot(nx - x, ny - y) || 1;
      const rr = Math.min(r, l1 / 2, l2 / 2);
      const ax = x - (x - px) / l1 * rr, ay = y - (y - py) / l1 * rr;
      const bx = x + (nx - x) / l2 * rr, by = y + (ny - y) / l2 * rr;
      d += ` L${ax.toFixed(1)} ${ay.toFixed(1)} Q${x} ${y} ${bx.toFixed(1)} ${by.toFixed(1)}`;
    }
    const last = pts[pts.length - 1];
    return d + ` L${last[0]} ${last[1]}`;
  }
  function onPathNode(id) {
    if (!path) return false;
    if (path.elements.includes(id)) return true;
    return path.elements.some(e => { for (let x = e; x && I[x]; x = I[x].parent) if (x === id) return true; return false; });
  }
  function render(id) {
    cur = id;
    const v = V[id];
    svg.innerHTML = "";
    const gFrame = el("g", { class: "fr" }, svg);
    if (v.frame) {
      const [x, y, w, hh] = v.frame;
      el("rect", { class: "frame-r", x, y, width: w, height: hh, rx: 16 }, gFrame);
      const label = String(name(id)).toUpperCase();
      const lw = label.length * 14 * 0.72 + 28;
      el("rect", { class: "frame-tab", x: x + 14, y: y + 12, width: lw, height: 26, rx: 4 }, gFrame);
      el("text", { class: "frame-t", x: x + 27, y: y + 30 }, gFrame, label);
    } else {
      el("text", { class: "frame-t", x: 40, y: 50 }, gFrame, "System context");
      el("text", { class: "frame-s", x: 40, y: 68 }, gFrame, "the system of interest as one block, with the external systems it connects to");
    }
    const gE = el("g", {}, svg), gC = el("g", {}, svg), gP = el("g", {}, svg), gN = el("g", {}, svg), gL = el("g", {}, svg);
    const cats = Object.keys(D.legend);
    for (const e of v.edges) {
      const ci = Math.max(0, cats.indexOf(e.cat)) % 7;
      const g = el("g", { class: `ed ${e.kind}${path && path.interfaces.includes(e.id) ? " onpath" : ""}${sel === e.id ? " sel" : ""}`, "data-id": e.id, style: `--pathc: var(--p${path ? path.k : 0})` }, gE);
      const d = rounded(e.pts);
      el("path", { class: "halo", d }, g);
      el("path", { class: "ln", d, style: `stroke: var(--c${ci})` }, g);
      el("path", { class: "hit", d }, g);
      g.addEventListener("mouseenter", ev => { focus({ edge: e.id }); on.tip(ev, `<b>${esc(name(e.id))}</b><span class="t">${esc(D.legend[e.cat] || e.cat)} · ${esc(name(I[e.id].ends[0]))} — ${esc(name(I[e.id].ends[1]))}</span>`); });
      g.addEventListener("mouseleave", () => { unfocus(); on.tip(null); });
      g.addEventListener("click", ev => { ev.stopPropagation(); select(e.id); });
      if (e.label) {
        const l = e.label, lg = el("g", { class: "lb" + (v.dense ? "" : " full"), "data-id": e.id }, gL);
        const [bx, by, bw, bh] = l.box;
        el("rect", { x: bx, y: by, width: bw, height: bh, rx: 3 }, lg);
        el("text", { x: l.x, y: l.y + 0.5, "text-anchor": "middle", "dominant-baseline": "middle" }, lg, l.text);
        lg.addEventListener("click", ev => { ev.stopPropagation(); select(e.id); });
      }
    }
    for (const c of v.connectors) el("rect", { class: "cn", x: c.x - 5, y: c.y - 5, width: 10, height: 10, rx: 1.5, "data-id": c.id }, gC);
    for (const p of v.ports) {
      const g = el("g", { class: "pt", "data-ids": p.ids.join(" "), "data-far": p.far }, gP);
      const [fx, fy, fw, fh] = v.frame;
      if (p.row && (p.side === "top" || p.side === "bottom")) {
        const y0 = p.side === "top" ? fy - 6 : fy + fh + 6, y1 = p.side === "top" ? p.ly + 4 : p.ly - 16;
        el("path", { class: "ar", d: `M${p.lx} ${y0}V${y1}` }, g);
      }
      el("text", { class: "tx far", x: p.lx, y: p.ly, "text-anchor": p.anchor }, g, p.text);
      g.style.cursor = "pointer";
      g.addEventListener("click", ev => { ev.stopPropagation(); on.go(p.far); });
    }
    for (const n of v.nodes) drawNode(n, gN);
    svg.onclick = () => { if (!dragMoved) select(null); };
    fit();
    on.rendered(cur);
  }
  function drawNode(n, parent) {
    const it = I[n.id];
    const cls = ["nd", n.dev ? "dev" : "", n.ghost ? "ghost" : "", n.ext ? "ext" : "", n.zoom ? "zoom" : "", sel === n.id ? "sel" : "", onPathNode(n.id) ? "onpath" : ""].join(" ");
    const g = el("g", { class: cls, "data-id": n.id, tabindex: 0, role: "button", "aria-label": name(n.id), style: `--pathc: var(--p${path ? path.k : 0})` }, parent);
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
    g.addEventListener("mouseenter", ev => { focus({ node: n.id }); on.tip(ev, `<b>${esc(name(n.id))}</b><span class="t">${esc(it.kind === "external" ? "external system" : (it.origin || "element"))}${n.zoom ? ` · ${n.parts} parts · click to open` : " · click for details"}</span>`); });
    g.addEventListener("mouseleave", () => { unfocus(); on.tip(null); });
    g.addEventListener("click", ev => { ev.stopPropagation(); on.tip(null); if (n.zoom && !n.ghost) { render(n.id); select(n.id); } else select(n.id); });
    g.addEventListener("keydown", ev => { if (ev.key === "Enter") { if (n.zoom) { render(n.id); select(n.id); } else select(n.id); } });
  }
  function drawThumb(n, g) {
    const c = V[n.id], pad = 8, bw = n.w - 2 * pad, bh = n.h - 2 * pad;
    const s = Math.min(bw / c.canvas[0], bh / c.canvas[1]);
    const ox = n.x + pad + (bw - c.canvas[0] * s) / 2, oy = n.y + pad + (bh - c.canvas[1] * s) / 2;
    const small = n.h < 120 || n.w < 170;
    const t = el("g", { class: "thumb" + (small ? " tuck" : ""), transform: `translate(${ox} ${oy}) scale(${s})`, "pointer-events": "none" }, g);
    for (const e of c.edges) if (e.kind === "internal") el("path", { d: "M" + e.pts.map(p => p.join(" ")).join(" L"), "vector-effect": "non-scaling-stroke" }, t);
    for (const m of c.nodes) if (!m.ghost) el("rect", { x: m.x, y: m.y, width: m.w, height: m.h, rx: 7, "vector-effect": "non-scaling-stroke" }, t);
  }
  function focus(f) {
    const v = V[cur], edges = new Set(f.edge ? [f.edge] : []), nodes = new Set();
    if (f.node) { nodes.add(f.node); for (const e of v.edges) if (e.a === f.node || e.b === f.node) edges.add(e.id); }
    for (const e of v.edges) if (edges.has(e.id)) { if (e.a) nodes.add(e.a); if (e.b) nodes.add(e.b); }
    svg.classList.add("focus");
    svg.querySelectorAll(".nd").forEach(x => x.classList.toggle("lit", nodes.has(x.dataset.id)));
    svg.querySelectorAll(".ed,.lb,.cn").forEach(x => x.classList.toggle("lit", edges.has(x.dataset.id)));
    svg.querySelectorAll(".pt").forEach(x => x.classList.toggle("lit", x.dataset.ids.split(" ").some(i => edges.has(i))));
  }
  function unfocus() { svg.classList.remove("focus"); svg.querySelectorAll(".lit").forEach(x => x.classList.remove("lit")); }
  function select(id) {
    sel = id;
    svg.querySelectorAll(".nd,.ed").forEach(x => x.classList.toggle("sel", x.dataset.id === id));
    on.select(id);
  }
  // the view that shows an item: a container opens its own view; an element or interface opens in the view of the
  // container that holds it, or both ends of it
  function viewOf(id) {
    const it = I[id];
    if (!it) return D.root;
    if (it.kind === "interface") {
      for (const [c, v] of Object.entries(V)) if (v.edges.some(e => e.id === id && e.kind === "internal")) return c;
      return D.root;
    }
    if (V[id] && id !== sel) return id;
    for (const [c, v] of Object.entries(V)) if (v.nodes.some(n => n.id === id && !n.ghost)) return c;
    return D.root;
  }
  function show(id) { const c = viewOf(id); if (c !== cur || !svg.childNodes.length) render(c); select(id); }
  function setPath(p) { path = p; render(cur); if (sel) select(sel); }
  svg.addEventListener("mousedown", ev => { if (ev.button !== 0) return; drag = { x: ev.clientX, y: ev.clientY, vb: vb.slice() }; dragMoved = false; });
  window.addEventListener("mousemove", ev => {
    if (!drag) return;
    const r = svg.getBoundingClientRect(), k = drag.vb[2] / r.width;
    const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) dragMoved = true;
    if (dragMoved) setVB([drag.vb[0] - dx * k, drag.vb[1] - dy * k, drag.vb[2], drag.vb[3]]);
  });
  window.addEventListener("mouseup", () => { drag = null; setTimeout(() => (dragMoved = false), 0); });
  svg.addEventListener("wheel", ev => {
    ev.preventDefault();
    const r = svg.getBoundingClientRect();
    const px = vb[0] + (ev.clientX - r.left) / r.width * vb[2], py = vb[1] + (ev.clientY - r.top) / r.height * vb[3];
    const f = Math.exp(ev.deltaY * 0.0015), w = vb[2] * f, hh = vb[3] * f;
    setVB([px - (px - vb[0]) * f, py - (py - vb[1]) * f, w, hh]);
  }, { passive: false });
  function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
  return { render, show, select, fit, setPath, current: () => cur, parentOf, viewOf };
}
