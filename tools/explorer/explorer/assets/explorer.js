// Explorer page: six views as modes of one page (EXP.R7). Every text is read from DATA, which the generator writes
// from the model files (EXP.R1). An item is named by its label, its identifier after it as a link to its line in the
// model (EXP.R5); an identifier that names no item is marked (EXP.R6).
(() => {
  "use strict";
  const D = DATA, I = D.items, P = D.passages, G = D.gate, M = D.meta;
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const FORM = new RegExp("^(?:" + M.idForm + ")$");
  const plural = (n, w, ws) => `${n} ${n === 1 ? w : (ws || w + "s")}`;
  const MODE_NAME = Object.fromEntries(D.modes);

  // ------------------------------------------------------------------ naming (EXP.R5, EXP.R6)
  const resolve = t => (I[t] || P[t] ? t : (D.iss[t] || null));
  function tokens(text) {
    const out = [], s = String(text ?? "");
    const RX = /[A-Za-z0-9][A-Za-z0-9_./-]*[A-Za-z0-9]|[A-Za-z0-9]/g, SUB = /[A-Za-z0-9][A-Za-z0-9_.-]*[A-Za-z0-9]|[A-Za-z0-9]/g;
    let m;
    while ((m = RX.exec(s))) {
      const tok = m[0];
      if (tok.includes("/") && !resolve(tok)) {
        SUB.lastIndex = 0; let n; const part = tok;
        while ((n = SUB.exec(part))) out.push({ s: m.index + n.index, e: m.index + n.index + n[0].length, tok: n[0], r: resolve(n[0]) });
      } else out.push({ s: m.index, e: m.index + tok.length, tok, r: resolve(tok) });
    }
    return out;
  }
  const lab = id => (I[id] ? I[id].lab : P[id] ? P[id].lab : id);
  const idd = id => (I[id] ? I[id].idd : id);
  function href(id) {
    const x = I[id] || P[id];
    if (!x || x.f === undefined) return null;
    return M.files[x.f] + (x.ln ? "#L" + x.ln : "");
  }
  function idlink(id, shown) {
    const h = href(id);
    return `<a class="id" data-id="${esc(id)}"${h ? ` href="${esc(h)}" target="_blank"` : ""} title="${esc(lab(id))}: its line in the model">${esc(shown || idd(id))}</a>`;
  }
  function ids(text) {   // a label: each identifier in it a link, each of the identifier form that names nothing marked
    const s = String(text ?? ""); let out = "", pos = 0;
    for (const t of tokens(s)) {
      if (t.r) { out += esc(s.slice(pos, t.s)) + idlink(t.r, t.tok); pos = t.e; }
      else if (FORM.test(t.tok)) { out += esc(s.slice(pos, t.s)) + `<span class="unres" title="Not found in the model">${esc(t.tok)}</span>`; pos = t.e; }
    }
    return out + esc(s.slice(pos));
  }
  const LB = id => ids(lab(id));
  const named = (id, shown) => (I[id] || P[id]) ? `<span class="nm" data-go="${esc(id)}">${LB(id)}</span> ${idlink(id, shown)}`
    : `<span class="unres" title="Not found in the model">${esc(id)}</span>`;
  function rich(text) {
    const s = String(text ?? ""); let out = "", pos = 0;
    for (const t of tokens(s)) {
      if (t.r) { out += esc(s.slice(pos, t.s)) + named(t.r, t.tok); pos = t.e; }
      else if (FORM.test(t.tok)) { out += esc(s.slice(pos, t.s)) + `<span class="unres" title="Not found in the model">${esc(t.tok)}</span>`; pos = t.e; }
    }
    return out + esc(s.slice(pos));
  }
  const VIEW_OF_KIND = { decision: "decision", requirement: "trace", parameter: "trace", issue: "trace", passage: "trace",
    element: "alloc", external: "alloc", interface: "ifaces", scenario: "scen", context: "scen" };
  function modeOf(id) {
    if (P[id]) return "trace";
    const it = I[id]; if (!it) return null;
    if (it.kind === "context" && !(D.ops.some(o => o.id === id))) return "trace";
    return VIEW_OF_KIND[it.kind] || "trace";
  }
  const kindName = id => (P[id] ? "passage" : I[id] ? I[id].kind + (I[id].subtype ? ` (${I[id].subtype})` : I[id].basis ? ` (${I[id].basis})` : "") : "?");
  function marks(id) {
    const it = I[id]; if (!it) return "";
    let s = "";
    if (it.h) s += `<span class="mk held" title="Held by: ${esc(it.h.map(lab).join("; "))}">held</span>`;
    if (it.ch) s += it.ch.map(c => `<span class="mk chg">changed since approval: gate ${esc(c.gate)}, row ${esc(c.row)}</span>`).join("");
    if (it.ff) s += `<span class="mk ff">read from the field instances</span>`;
    if (it.from_field) s += `<span class="mk ff">read from the field instances</span>`;
    if (it.mk && it.mk.orphan) s += `<span class="mk bad">no parent, no source passage</span>`;
    if (it.mk && it.mk.childless) s += `<span class="mk bad">no child, element or realisation</span>`;
    if (it.unst) s += `<span class="mk bad">not stated by the source</span>`;
    return s;
  }
  const holders = id => (I[id] && I[id].h ? `<div class="hb">Held by ${I[id].h.map(h => named(h)).join("; ")}</div>` : "");
  const rulingHtml = r => `ruling of gate ${esc(r.gate)}, row ${esc(r.row)}, ${r.date ? esc(r.date) : "no date stated"}: “${rich(r.text)}”`;
  function answersOn(id) {
    const a = (I[id] && I[id].ans) || [], rl = (I[id] && I[id].rul) || [];
    return a.map(x => `<div class="small">Answer of gate ${esc(x.gate)}, row ${esc(x.row)}, ${x.date ? esc(x.date) : "no date stated"}: “${rich(x.text)}”</div>`).join("") +
      rl.map(r => `<div class="small">Passed to the level as a ${rulingHtml(r)}</div>`).join("");
  }
  const VIEWNAME = { decision: "Decision card", trace: "Trace", alloc: "Context and allocation", ifaces: "Interfaces", scen: "Scenarios" };
  function itemLine(id, opt = {}) {
    const it = I[id];
    const k = it ? `${kindName(id)} · ${it.lv} · ${esc(it.s)}` : P[id] ? "passage of the source" : "not in the model";
    const hs = (it && it.h) || [];
    const held = !hs.length ? "" : `<div class="hb">Held by ${named(hs[0])}${hs.length > 1 ? `<details class="inl"><summary>and ${hs.length - 1} more</summary>${hs.slice(1).map(h => named(h)).join("; ")}</details>` : ""}</div>`;
    const note = it && it.note && opt.note !== false ? `<details class="inl"><summary>Agent's note</summary>${rich(it.note)}</details>` : "";
    const an = (it && it.ans) || [];
    const ans = an.length ? `<details class="inl"><summary>${plural(an.length, "answer")} of a gate on it</summary>${answersOn(id)}</details>` : "";
    return `<div class="it">${named(id)}${marks(id)} <span class="k">· ${k}${modeOf(id) ? " · opens in " + VIEWNAME[modeOf(id)] : ""}</span>${held}${note}${ans}</div>`;
  }

  // ------------------------------------------------------------------ navigation (EXP.R21, EXP.R37)
  const state = { mode: G && G.doubts.length ? "gate" : "alloc", sel: {} };
  const hist = [];
  function nav(mode, sel, push = true) {
    if (push) hist.push({ mode: state.mode, sel: state.sel[state.mode] });
    state.mode = mode;
    if (sel !== undefined) state.sel[mode] = sel;
    render();
  }
  function go(id) { const m = modeOf(id); if (m) nav(m, id); }
  $("back").onclick = () => { const h = hist.pop(); if (h) { state.sel[h.mode] = h.sel; state.mode = h.mode; render(); } };
  document.addEventListener("click", ev => {
    const g = ev.target.closest("[data-go]");
    if (g && !ev.target.closest("a.id")) { ev.preventDefault(); go(g.dataset.go); return; }
    const md = ev.target.closest("[data-mode]");
    if (md) { nav(md.dataset.mode, md.dataset.sel !== undefined ? md.dataset.sel : undefined); }
  });
  const tip = $("tip");
  function showTip(ev, html) {
    if (!ev) { tip.hidden = true; return; }
    tip.innerHTML = html; tip.hidden = false;
    tip.style.left = Math.min(ev.clientX + 14, window.innerWidth - 350) + "px"; tip.style.top = (ev.clientY + 14) + "px";
  }

  // ------------------------------------------------------------------ chrome
  function header() {
    $("eyebrow").textContent = `Explorer · thread ${M.thread || "?"}${M.gate ? " · gate " + M.gate : ""} · generated ${M.built} from ${plural(M.inputs.length, "file")}`;
    $("title").textContent = MODE_NAME[state.mode];
    const [c, r, p] = D.heads[state.mode];
    $("vhead").innerHTML = `<b>Concern:</b> ${esc(c)} · <b>Reader:</b> ${esc(r)} · <b>Practice:</b> ${esc(p)}`;
    $("modes").innerHTML = D.modes.map(([k, n]) => `<button role="tab" data-mode="${k}" aria-selected="${k === state.mode}">${esc(n)}</button>`).join("");
    $("back").disabled = !hist.length;
  }
  function scopeOf(mode) {
    const all = Object.keys(I);
    if (mode === "gate") return G ? [...new Set(G.doubts.flatMap(d => d.changes))] : [];
    if (mode === "decision") return all.filter(i => I[i].kind === "decision");
    if (mode === "trace") return all.filter(i => I[i].kind === "requirement");
    if (mode === "alloc") return all.filter(i => ["element", "external", "requirement"].includes(I[i].kind));
    if (mode === "ifaces") return all.filter(i => I[i].kind === "interface" || (I[i].kind === "requirement" && ((I[i]["allocated-to"] || []).concat(I[i].element || [])).some(e => I[e] && I[e].kind === "interface")));
    return all.filter(i => I[i].kind === "scenario" || D.ops.some(o => o.id === i));
  }
  function exceptions() {
    const held = scopeOf(state.mode).filter(i => I[i] && I[i].h);
    const un = Object.keys(D.unresolved);
    const empty = D.empty.includes(state.mode);
    let s = `<span><b>Exceptions</b></span>`;
    s += held.length ? `<details class="xd"><summary class="xl">${plural(held.length, "item")} held</summary><div class="xpop box col">${held.slice(0, 400).map(i => itemLine(i, { note: false })).join("")}${held.length > 400 ? `<p class="muted">and ${held.length - 400} more</p>` : ""}</div></details>` : `<span>no item held</span>`;
    s += un.length ? `<details class="xd"><summary class="xl">${plural(un.length, "identifier")} not found in the model</summary><div class="xpop box col">${un.map(t => `<div class="it"><span class="unres">${esc(t)}</span> <span class="muted">in ${rich(D.unresolved[t].slice(0, 6).join(", "))}${D.unresolved[t].length > 6 ? " …" : ""}</span></div>`).join("")}</div></details>` : `<span>every identifier resolved</span>`;
    if (empty) s += `<span class="empty">This view has no content for the thread: the model holds no ${{ gate: "doubts file", decision: "decision", trace: "requirement", alloc: "element", ifaces: "interface", scen: "operational scenario or scenario of functions" }[state.mode]}.</span>`;
    if (state.mode === "scen" && D.fromField.length) s += `<span><span class="mk ff">read from the field instances</span> ${plural(new Set(D.fromField.map(f => f.id)).size, "instance")} of modules held in the field \`instances\` of the module element (specification §2): an interface or a step does not show which instance it reaches</span>`;
    $("exc").innerHTML = s;
  }
  function render() {
    header(); exceptions();
    const main = $("main"); main.innerHTML = "";
    ({ gate: gateView, decision: decisionView, trace: traceView, alloc: allocView, ifaces: ifacesView, scen: scenView })[state.mode](main);
  }

  // ------------------------------------------------------------------ gate view (EXP.R10 to EXP.R26, EXP.R45 to EXP.R52)
  const byN = {}; if (G) G.doubts.forEach(d => { byN[d.n] = d; });
  const clusterOf = {}; if (G) G.clusters.forEach(c => c.members.forEach(n => { clusterOf[n] = c; }));
  const GNAME = G ? Object.fromEntries(G.groups.map(g => [g.key, g])) : {};
  const der = (d, f) => d.derived.includes(f) ? `<span class="mk der" title="Derived by the explorer: the doubts file lacks it (specification §4.4)">derived</span>` : "";
  function gateView(main) {
    if (!G || !G.doubts.length) { main.innerHTML = `<div class="card"><p>No doubts file of a gate among the inputs: the gate view has no content for this thread.</p></div>`; return; }
    const st = G.status;
    const ask = document.createElement("section"); ask.className = "ask"; ask.setAttribute("aria-label", "What you are asked");
    ask.innerHTML = `<div><p class="caps">1 · You are asked</p><p class="w2r">${esc(G.asked)}</p></div><div><p class="caps">How to answer</p><p class="w2r">${esc(G.how)}</p></div>`;
    main.appendChild(ask);
    const strip = document.createElement("section"); strip.className = "strip"; strip.id = "strip"; strip.setAttribute("aria-label", "Status and counts");
    const over = G.above.length > 0;
    strip.innerHTML = `<span class="caps">2 · Status</span>` +
      `<div class="stat"><b>${G.doubts.length}</b><span>doubts</span></div><div class="stat major"><b>${G.major}</b><span>major</span></div><div class="stat"><b>${G.minor}</b><span>minor</span></div>` +
      `<div class="stat"><b>${G.groups.length}</b><span>groups</span></div><div class="stat"><b>${G.full}</b><span>one by one</span></div><div class="stat"><b>${G.consent}</b><span>on the consent list</span></div>` +
      `<div class="stat"><b>${st.items}</b><span>items, ${st.status.draft || 0} draft</span></div><div class="stat"><b>${st.held}</b><span>held</span></div><div class="stat"><b>${st.open_issues}</b><span>open issues</span></div>` +
      `<div class="stat"><b>${st.failures}</b><span>check failures</span></div><div class="stat"><b id="w2rcount">${G.words.toLocaleString("en")}</b><span>words to read (limit ${G.bound.words.toLocaleString("en")})</span></div>` +
      `<div class="load ${over ? "over" : "in"}" id="load" title="${esc(over ? G.above.join("; ") : "")}">${over ? "Above the load bound: " + esc(G.aboveShort.join("; ")) : `Within the load bound`}</div>`;
    main.appendChild(strip);
    const shell = document.createElement("div"); shell.className = "shell";
    shell.innerHTML = `<nav class="outline col" aria-label="Doubts by group" id="outline"></nav><section class="stage col" id="stage" aria-live="polite"></section><aside class="panel col" id="panel"></aside>`;
    main.appendChild(shell);
    outline();
    const sel = state.sel.gate || { kind: "doubt", n: G.entries.find(e => e.form === "full") ? G.entries.find(e => e.form === "full").n : G.entries[0].n };
    state.sel.gate = sel;
    if (sel.kind === "doubt") openDoubt(sel.n); else openSect(sel.s);
  }
  function outline() {
    const O = $("outline");
    const full = G.entries.filter(e => e.form === "full");
    let h = `<div class="ohead"><b>3 · Answered one by one: ${full.length}</b>, ranked · <details style="display:inline"><summary class="xl" style="display:inline">ranking rule</summary><p>${esc(G.rule)}</p></details></div>`;
    for (const g of G.groups) {
      const es = full.filter(e => e.group === g.key);
      h += `<div class="grp" data-g="${g.key}"><div class="ghead" data-mode="${g.mode}" title="Leads to the ${esc(g.view)} view"><h3>${esc(g.name)}</h3><span class="n">${plural(g.doubts, "doubt")} · <em>${g.major} major</em> · ${g.full} one by one · ${g.consent} on the consent list</span></div>`;
      const key = e => { const d = byN[e.n]; return d.changes[0] || d.context[0] || ""; };
      const cnt = {}; es.forEach(e => { const k = key(e); cnt[k] = (cnt[k] || 0) + 1; });
      const done = new Set();
      for (const e of es) {
        if (done.has(e.n)) continue;
        const k = key(e);
        if (k && cnt[k] > 1) {
          h += `<div class="isub" title="On ${esc(lab(k))} ${esc(idd(k))}">On ${named(k)}</div>`;
          for (const f of es.filter(x => key(x) === k)) { h += row(f); done.add(f.n); }
        } else { h += row(e); done.add(e.n); }
      }
      h += `</div>`;
    }
    const secs = [["consent", `Consent list`, `${plural(G.consent, "doubt")}`, "consent"]];
    if (M.gate === "G1" || G.proposals.length) secs.push(["proposals", "Proposals requested", `${G.proposals.length}, ${G.propOneByOne} one by one`]);
    if (G.withdrawn.length) secs.push(["withdrawn", "Doubts withdrawn", `${G.withdrawn.length}`]);
    if (G.ledgers.length) secs.push(["ledger", "Answers of the gate before, applied", G.ledgers.map(l => l.gate).join(", ")]);
    secs.push(["outcome", "Outcome of the gate", G.outcome ? "every doubt answered" : `${G.doubts.filter(d => d.answer).length} of ${G.doubts.length} answered`]);
    secs.push(["status", "Status and counts", `${G.status.items} items`]);
    secs.push(["sample", "4 · Sampled sections", `${G.sample.length}`]);
    secs.push(["sources", "5 · Sources and their revisions", `${G.sources.length}`]);
    h += secs.map(([s, n, c, cls]) => `<div class="sect ${cls || ""}" data-s="${s}" id="sect-${s}"><span>${esc(n)}</span><span class="n">${esc(c)}</span></div>`).join("");
    O.innerHTML = h;
    O.querySelectorAll(".row").forEach(r => r.addEventListener("click", ev => { if (ev.target.closest("a.id")) return; ev.stopPropagation(); ev.preventDefault(); state.sel.gate = { kind: "doubt", n: r.dataset.n }; openDoubt(r.dataset.n); }));
    O.querySelectorAll(".sect").forEach(r => r.addEventListener("click", () => { state.sel.gate = { kind: "sect", s: r.dataset.s }; openSect(r.dataset.s); }));
  }
  function row(e) {
    const d = byN[e.n], c = clusterOf[e.n];
    const q = c && c.question ? c.question : d.q;
    return `<div class="row" data-n="${esc(e.n)}"><span class="no ${d.cls === "major" ? "mj" : ""}">${esc(e.n)}</span><span class="qq" title="${esc(c && c.question ? c.question : d.q)}">${c ? `<span class="cl">[${c.members.length} doubts, one question]</span> ` : ""}${q ? rich(q) : '<span class="lacks">lacks its question</span>'}</span></div>`;
  }
  function here(n, s) {
    document.querySelectorAll("#outline .row").forEach(r => r.classList.toggle("here", r.dataset.n === n));
    document.querySelectorAll("#outline .sect").forEach(r => r.classList.toggle("here", r.dataset.s === s));
  }
  const LIM = { items: 3, ev: 3 };
  function optsHtml(d, w2r = true) {
    return `<div class="opts">${d.opts.map((o, i) => `<div class="opt ${i === d.rec_i ? "rec" : ""}">${i === d.rec_i ? '<span class="tag">Recommended</span><br>' : ""}<span class="ol">${esc(o.label)}.</span><span class="${w2r ? "w2r" : ""}">${rich(o.text)}</span>` +
      (o.edit ? `<details><summary>Prepared edit${o.edit.changes.length + o.edit.adds.length ? `: changes ${o.edit.changes.length}, adds ${o.edit.adds.length}` : ""}</summary><div>${rich(o.edit.text)}</div>${o.edit.changes.length ? `<div>Changes: ${o.edit.changes.map(x => named(x)).join("; ")}</div>` : ""}${o.edit.adds.length ? `<div>Adds: ${o.edit.adds.map(x => typeof x === "string" ? named(x) : esc((x.kind ? x.kind + ": " : "") + (x.text || ""))).join("; ")}</div>` : ""}</details>` : "") + `</div>`).join("")}</div>` +
      (d.opts.length < 2 ? `<p class="lacks">This doubt lacks two options.</p>` : "");
  }
  function recHtml(d, w2r = true) {
    const c = w2r ? "w2r" : "";
    const recOpt = d.rec && d.rec_i !== null && d.rec_i !== undefined && d.rec.trim().length <= 3 ? ` <span class="muted">(option ${esc(d.opts[d.rec_i].label)}: ${rich(d.opts[d.rec_i].text)})</span>` : "";
    return `<div class="recb"><p class="caps">Recommendation</p>${d.rec ? `<b class="${c}">${rich(d.rec)}</b>${recOpt}` : '<span class="lacks">This doubt lacks its recommendation.</span>'}` +
      ` <span class="muted">Reason:</span> ${d.why ? `<span class="${c}">${rich(d.why)}</span>` : '<span class="lacks">This doubt lacks its reason.</span>'}</div>`;
  }
  function answerHtml(d, rowN) {
    const a = d.answer;
    return `<div class="ansb"><span>Your answer, on row <b>${esc(rowN)}</b> of the answers file${G.answersFile ? " " + esc(G.answersFile) : ""}, in Plannotator or the chat:</span><span class="f">keep</span><span class="f">change, with the wording you want</span><span class="f">reject, with the reason</span>` +
      (a ? `<span class="given">Answered${a.by !== "row" ? " (" + esc(a.by) + ")" : ""}, ${a.date ? esc(a.date) : "no date stated"}, verbatim: “${rich(a.text)}”</span>` : "") + `</div>`;
  }
  function openDoubt(n) {
    const d0 = byN[n]; if (!d0) return;
    const c = clusterOf[n], lead = c ? byN[c.lead] : d0, members = c ? c.members.map(m => byN[m]) : [d0];
    here(lead.n, null);
    const S = $("stage"), g = GNAME[lead.group];
    let h = `<div class="badges"><span class="bd">Rank ${lead.rank} of ${G.doubts.length}${der(lead, "rank")}</span><span class="bd ${lead.cls === "major" ? "mj" : ""}">${lead.cls === "major" ? "Major" : "Minor"}${der(lead, "class")}</span>` +
      `<span class="bd" data-mode="${g.mode}" style="cursor:pointer" title="Leads to the ${esc(g.view)} view">${esc(g.name)}${der(lead, "group")}</span><span class="bd">Spread ${lead.spread}${der(lead, "spread")}</span><span class="bd">Row ${esc(lead.n)}</span><span class="bd">${lead.form === "full" ? "Answered one by one" : "On the consent list"}${der(lead, "form")}</span></div>`;
    if (c) {
      h += `<h2 class="q">${c.question ? `<span class="w2r">${rich(c.question)}</span>` : rich(lead.q)}</h2>`;
      h += `<p class="cause">${plural(c.members.length, "doubt")} ask one question; one answer, on row ${esc(lead.n)}, counts for each. ${c.differ.length ? `<b>${plural(c.differ.length, "member")} with another recommendation: ${c.differ.map(esc).join(", ")}</b>.` : "Every member recommends the same."}</p>`;
      h += `<div class="clu">` + members.map(m => `<div class="mem ${c.differ.includes(m.n) ? "diff" : ""}"><span class="bd">${esc(m.n)}</span> ${c.differ.includes(m.n) ? '<span class="mk chg">another recommendation</span>' : ""} <b>${m.q ? `<span class="w2r">${rich(m.q)}</span>` : '<span class="lacks">lacks its question</span>'}</b>${optsHtml(m)}${recHtml(m)}</div>`).join("") + `</div>`;
    } else {
      h += `<h2 class="q">${d0.q ? `<span class="w2r">${rich(d0.q)}</span>` : '<span class="lacks">This doubt lacks its question.</span>'}</h2>`;
    }
    h += `<p class="cause">Raised by: ${esc(lead.cause)}.${lead.why_major.length ? " Major: " + esc(lead.why_major.join("; ")) + "." : " Minor: none of the major causes, spread below the threshold."}</p>`;
    if (lead.decision) h += `<p><button class="bd" data-go="${esc(lead.decision)}">Project-wide decision: open its decision card</button> ${named(lead.decision)}</p>`;
    for (const m of members) if (m.against) h += `<div class="against">Row ${esc(m.n)}: the recommendation goes against the ruling of gate ${esc(m.against.gate)}, row ${esc(m.against.row)}${m.against.date ? ", " + esc(m.against.date) : ""}${m.against.text ? `: “${rich(m.against.text)}”` : ""}. Why: ${rich(m.against.why || "not stated")}. The doubt reopens the ruling.</div>`;
    if (!c) h += `<p class="caps">Options</p>` + optsHtml(d0) + recHtml(d0);
    h += answerHtml(lead, lead.n);
    const dv = [...new Set(members.flatMap(m => m.derived))];
    if (dv.length) h += `<p class="small muted">Derived by the explorer, the doubts file lacking them (specification §4.4): ${esc(dv.join(", "))}. The changed items are the doubt's items less the elements and external systems; the context items it names count as changed, and an element its answer does change is left out.</p>`;
    S.innerHTML = h; S.scrollTop = 0;
    panel(members);
  }
  function panel(members) {
    const Pn = $("panel");
    const changes = [...new Set(members.flatMap(m => m.changes))], context = [...new Set(members.flatMap(m => m.context))].filter(x => !changes.includes(x));
    const deps = {}; let nd = 0;
    members.forEach(m => { nd += m.ndeps; m.deps.forEach(([k, l, c]) => { deps[k + "|" + l] = (deps[k + "|" + l] || 0) + c; }); });
    const ev = [];
    members.forEach(m => m.rulings.forEach(r => ev.push(`<div class="ev"><span class="w">ruling · gate ${esc(r.gate)}, row ${esc(r.row)}, ${r.date ? esc(r.date) : "no date stated"}</span> “${rich(r.text)}”</div>`)));
    const passed = new Map(); changes.forEach(i => ((I[i] && I[i].rul) || []).forEach(r => passed.set(`${r.gate}|${r.row}`, r)));
    passed.forEach(r => ev.push(`<div class="ev"><span class="w">ruling passed to the level · gate ${esc(r.gate)}, row ${esc(r.row)}, ${r.date ? esc(r.date) : "no date stated"}</span> “${rich(r.text)}”</div>`));
    members.forEach(m => m.evidence.forEach(e => ev.push(evHtml(e))));
    members.forEach(m => m.quotes.forEach(q => ev.push(`<div class="ev"><span class="w">§${esc(q.section)}${q.version ? " · source " + esc(q.version) : ""}</span> <q>${rich(q.quote)}</q> <span class="muted">(${named(q.item)}${q.passage ? ", passage " + idlink(q.passage) : ""})</span></div>`)));
    const nq = members.reduce((a, m) => a + m.quotes.length, 0), nr = members.reduce((a, m) => a + m.rulings.length, 0) + passed.size, ne = members.reduce((a, m) => a + m.evidence.length, 0);
    let h = `<h4>Items the answer changes <span class="via">${changes.length}</span></h4><div id="pi">${changes.slice(0, LIM.items).map(i => itemLine(i)).join("")}</div>` +
      (changes.length > LIM.items ? `<button class="moreb" data-x="pi">Show ${changes.length - LIM.items} more</button>` : "") +
      `<h4>Items that depend on them <span class="via">${nd}</span></h4>` +
      (nd ? `<p class="small deps">${Object.entries(deps).sort((a, b) => b[1] - a[1]).map(([k, c]) => `<span>${c} ${esc(k.split("|")[0])}, ${esc(k.split("|")[1])}</span>`).join(" · ")}</p>` : `<p class="small muted">None.</p>`) +
      `<h4>Evidence <span class="via">${plural(nr, "ruling")} · ${ne} cited · ${plural(nq, "quote")} of its items</span></h4><div id="pe">${ev.slice(0, LIM.ev).join("") || '<p class="small muted">No evidence in the doubts file and no source quote in its items.</p>'}</div>` +
      (ev.length > LIM.ev ? `<button class="moreb" data-x="pe">Show ${ev.length - LIM.ev} more</button>` : "") +
      (context.length ? `<h4>Named as context, not changed <span class="via">${context.length}</span></h4>${context.map(i => `<div class="it">${named(i)} <span class="k">${kindName(i)}</span></div>`).join("")}` : "");
    Pn.innerHTML = h; Pn.scrollTop = 0;
    Pn.querySelectorAll(".moreb").forEach(b => b.addEventListener("click", () => {
      if (b.dataset.x === "pi") $("pi").innerHTML = changes.map(i => itemLine(i)).join(""); else $("pe").innerHTML = ev.join("");
      b.remove();
    }));
  }
  function evHtml(e) {
    if (e.kind === "passage") return `<div class="ev"><span class="w">passage · §${esc(e.section)}</span> <q>${rich(e.text)}</q> ${P[e.ref] ? idlink(e.ref) : `<span class="unres">${esc(e.ref)}</span>`}</div>`;
    if (e.kind === "register") return `<div class="ev"><span class="w">register list, by reference</span> <code>${esc(e.ref)}</code>${e.text ? " " + rich(e.text) : ""}</div>`;
    if (e.kind === "placed") return `<div class="ev"><span class="w">placed piece of the existing design</span> ${I[e.ref] ? named(e.ref) : esc(e.ref)}${e.text && !I[e.ref] ? " " + rich(e.text) : ""}</div>`;
    if (e.kind === "item") return `<div class="ev"><span class="w">item</span> ${named(e.ref)}</div>`;
    return `<div class="ev">${e.section ? `<span class="w">§${esc(e.section)}</span> ` : ""}${rich(e.text)}</div>`;
  }
  function openSect(s) {
    here(null, s);
    const S = $("stage"), Pn = $("panel");
    Pn.innerHTML = `<p class="small muted">Open a doubt for its items, the items that depend on them and its evidence.</p>`;
    let h = "";
    if (s === "consent") {
      const cs = G.entries.filter(e => e.form === "consent");
      h = `<h2>Consent list: ${plural(cs.length, "doubt")}</h2><p class="small">Consent to the list as a set on the row <b>consent</b> of the answers file${G.answersFile ? " " + esc(G.answersFile) : ""}, or take a doubt out of it by answering it on its own row: keep, change with the wording you want, or reject with the reason. Each doubt is in full text, cut nowhere; open one for its items and evidence.</p>` +
        (G.consentAnswer ? `<p class="given small">Consented, ${G.consentAnswer.date ? esc(G.consentAnswer.date) : "no date stated"}, verbatim: “${rich(G.consentAnswer.text)}”</p>` : "");
      h += cs.map(e => { const d = byN[e.n], c = clusterOf[e.n], ms = c ? c.members.map(m => byN[m]) : [d];
        return `<div class="cdoubt"><div class="badges"><span class="bd">${esc(e.n)}</span><span class="bd ${d.cls === "major" ? "mj" : ""}">${d.cls}${der(d, "class")}</span><span class="bd">${esc(GNAME[d.group].name)}</span><span class="bd">rank ${d.rank}</span><button class="bd" data-open="${esc(e.n)}">open</button>${d.answer ? `<span class="mk ok">answered</span>` : ""}</div>` +
          (c && c.question ? `<b class="w2r">${rich(c.question)}</b>` : "") +
          ms.map(m => `<div>${c ? `<span class="bd">${esc(m.n)}</span> ` : ""}<b>${m.q ? `<span class="w2r">${rich(m.q)}</span>` : '<span class="lacks">lacks its question</span>'}</b><div class="ops">${m.opts.map((o, i) => `<div>${esc(o.label)}. <span class="w2r">${rich(o.text)}</span>${i === m.rec_i ? ' <span class="mk ok">recommended</span>' : ""}</div>`).join("")}${m.opts.length < 2 ? '<div class="lacks">lacks two options</div>' : ""}</div><div>Recommendation: ${m.rec ? `<span class="w2r">${rich(m.rec)}</span>` : '<span class="lacks">lacks its recommendation</span>'} — ${m.why ? `<span class="w2r">${rich(m.why)}</span>` : '<span class="lacks">lacks its reason</span>'}</div>${m.answer ? `<div class="small">Answered, ${m.answer.date ? esc(m.answer.date) : "no date stated"}: “${rich(m.answer.text)}”</div>` : ""}</div>`).join("") + `</div>`; }).join("");
    } else if (s === "proposals") {
      h = `<h2>Proposals the system level requested: ${G.proposals.length}</h2><p class="small">Each proposal of the requirements analysis with the request it answers and its allocation; answered in the answers file of the proposals, one by one on its row or by the answer for the set. <b>${G.propOneByOne} of ${G.proposals.length} answered one by one.</b>${G.propSet ? ` The answer for the set, ${G.propSet.date ? esc(G.propSet.date) : "no date stated"}: “${rich(G.propSet.text)}”` : ""}</p>` +
        `<table class="t"><tr><th>Proposal</th><th>Request it answers</th><th>Allocation</th><th>Row and answer</th></tr>${G.proposals.map(p => `<tr><td>${p.in_model ? named(p.id) : rich(p.text)}${p.earlier ? '<div class="small">earlier: a draft of the unit carried from an earlier propose run</div>' : ""}</td><td>Unit ${esc(p.request.unit)}: ${rich(p.request.text)}${p.request.issue ? `<div class="small">open request ${named(p.request.issue)}</div>` : ""}</td><td>${p.alloc.map(a => named(a)).join("; ") || '<span class="muted">none</span>'}</td><td>Row ${esc(p.row)}: ${p.answer ? `“${rich(p.answer.text)}” (${p.answer.date ? esc(p.answer.date) : "no date stated"}), answered one by one` : G.propSet ? "answered by the answer for the set" : '<span class="muted">not answered</span>'}</td></tr>`).join("")}</table>`;
    } else if (s === "withdrawn") {
      h = `<h2>Doubts the consolidation call withdrew: ${G.withdrawn.length}</h2>` + G.withdrawn.map(w => `<div class="cdoubt"><span class="bd">${esc(w.n)}</span> ${rich(w.q)}<div class="small">Reason: ${rich(w.why)}</div></div>`).join("");
    } else if (s === "ledger") {
      h = `<h2>Answers of the gate before, as applied</h2>` + G.ledgers.map(l => `<h3>Gate ${esc(l.gate)} · ledger ${esc(l.file)}</h3><table class="t"><tr><th>Row</th><th>Answer, verbatim</th><th>Outcome</th><th>Items changed</th><th>Items added</th><th>Party asked</th></tr>${l.rows.map(r => `<tr><td>${esc(r.row)}</td><td>“${rich(r.answer)}”<div class="small muted">${r.date ? esc(r.date) : "no date stated"}</div></td><td>${esc(r.outcome)}${r.why ? `<div class="small muted">${rich(r.why)}</div>` : ""}</td><td>${r.changed.map(x => named(x)).join("; ")}</td><td>${r.added.map(x => named(x)).join("; ")}</td><td>${r.party ? esc(r.party) : ""}${r.issue ? (I[r.issue] ? " " + named(r.issue) : " " + esc(r.issue)) : ""}${!r.party && !r.issue ? '<span class="muted">none</span>' : ""}</td></tr>`).join("")}</table>`).join("") +
        `<p class="small">The items these answers changed or added are marked <span class="mk chg">changed since approval</span> in every view.</p>`;
    } else if (s === "outcome") {
      const o = G.outcome;
      if (!o) h = `<h2>Outcome of the gate</h2><p>Not every doubt has an answer: ${G.doubts.filter(d => d.answer).length} of ${G.doubts.length} answered. The outcome is shown when every doubt has one.</p>`;
      else h = `<h2>Outcome of the gate</h2><table class="t"><tr><th>Kept</th><th>Changed</th><th>Rejected</th><th>Left open</th><th>Other</th></tr><tr><td class="c">${o.kept}</td><td class="c">${o.changed}</td><td class="c">${o.rejected}</td><td class="c">${o.open}</td><td class="c">${o.other}</td></tr></table>` +
        (o.opened.length ? `<h3>Left open, with the party asked</h3>${o.opened.map(x => `<div>Row ${esc(x.n)}: ${x.party ? esc(x.party) : '<span class="muted">party not named</span>'}</div>`).join("")}` : "") +
        `<h3>Items whose status the answers change (kept: approved with the gate): ${o.status_items.length}</h3>${o.status_items.map(i => `<div class="it">${named(i)}</div>`).join("")}<h3>Items whose content the answers change: ${o.content_items.length}</h3>${o.content_items.map(i => `<div class="it">${named(i)}</div>`).join("")}`;
    } else if (s === "status") {
      const st = G.status, lv = st.levels;
      const cell = (rows, k, l) => (rows.find(r => r[0] === k && r[1] === l) || [0, 0, 0])[2];
      h = `<h2>Status of the model and its counts</h2><p class="small">Every item is draft until the gate unless its status says otherwise; an item is held while an open issue concerns it or it rests on a draft decision.</p>` +
        `<table class="t"><tr><th>Items by kind</th>${lv.map(l => `<th>${esc(l)}</th>`).join("")}</tr>${st.kinds.map(k => `<tr><td>${esc(k)}</td>${lv.map(l => `<td class="c">${cell(st.rows, k, l)}</td>`).join("")}</tr>`).join("")}</table>` +
        `<table class="t"><tr><th>Product tree</th>${lv.map(l => `<th>${esc(l)}</th>`).join("")}</tr>${["element", "external", "interface"].map(k => `<tr><td>${k}</td>${lv.map(l => `<td class="c">${cell(st.tree, k, l)}</td>`).join("")}</tr>`).join("")}</table>` +
        `<p>${st.held} items held; ${st.open_issues} open issues; statuses: ${Object.entries(st.status).map(([k, v]) => `${esc(k)} ${v}`).join(", ")}.</p>` +
        `<h3>Failures of the checks: ${st.failures}${st.fail_placed ? `, ${st.fail_placed} on placed pieces` : ""}</h3><table class="t"><tr><th>By rule</th><th></th></tr>${Object.entries(st.fail_rule).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="c">${v}</td></tr>`).join("")}</table><table class="t"><tr><th>By the cause of the issue that holds them</th><th></th></tr>${Object.entries(st.fail_cause).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="c">${v}</td></tr>`).join("")}</table>` +
        (st.once.length ? `<h3>Holds on elements of the level, stated once</h3>${st.once.map(o => `<div class="it">${named(o.issue)} on ${o.on.map(x => named(x)).join("; ")}</div>`).join("")}` : "");
    } else if (s === "sample") {
      h = `<h2>Sampled sections of the gate</h2>` + (G.sample.length ? G.sample.map(x => `<h3>Section ${esc(x.section)}${x.what ? " · " + esc(x.what) : ""}</h3>${x.passages.map(p => `<div class="ev"><span class="w">§${esc(P[p].section)}</span> ${rich(P[p].text)} ${idlink(p)}</div>`).join("")}<h4>Its items and their allocations</h4>${x.items.map(i => `<div class="it">${named(i)}${marks(i)} <span class="k">→ ${((I[i] && (I[i]["allocated-to"] || []).concat(I[i].element || [])) || []).map(e => named(e)).join("; ") || "not allocated"}</span></div>`).join("")}`).join("") : `<p>No sampled section among the inputs.</p>`);
    } else if (s === "sources") {
      h = `<h2>Sources of the page and their revisions</h2><table class="t"><tr><th>Source</th><th>File</th><th>Version</th><th>Hash</th></tr>${G.sources.map(x => `<tr><td>${esc(x.name)}</td><td>${esc(x.file || "")}</td><td>${esc(x.version || "")}</td><td><code>${esc(String(x.hash || "").slice(0, 16))}</code></td></tr>`).join("")}</table>` +
        `<h3>Files the page was generated from</h3><table class="t"><tr><th>Role</th><th>File</th><th>SHA-256</th></tr>${M.inputs.map(x => `<tr><td>${esc(x.role)}</td><td>${esc(x.path)}</td><td><code>${esc(x.sha256)}</code></td></tr>`).join("")}</table>`;
    }
    S.innerHTML = h; S.scrollTop = 0;
    S.querySelectorAll("[data-open]").forEach(b => b.addEventListener("click", () => { state.sel.gate = { kind: "doubt", n: b.dataset.open }; openDoubt(b.dataset.open); }));
  }

  // ------------------------------------------------------------------ decision card (EXP.R27 to EXP.R31)
  const decisions = Object.keys(I).filter(i => I[i].kind === "decision");
  function listPane(title, ids, sel, mode, groupsOf, extra = "") {
    const box = document.createElement("nav"); box.className = "list col";
    const groups = {};
    ids.forEach(i => { const g = groupsOf(i); (groups[g] = groups[g] || []).push(i); });
    box.innerHTML = `<div class="lh"><b>${esc(title)}</b> <span class="muted small">${ids.length}</span>${extra}<input type="search" placeholder="Find" aria-label="Find"></div>` +
      Object.entries(groups).map(([g, xs]) => `<div class="lgrp">${esc(g)} · ${xs.length}</div>` + xs.map(i => `<div class="li${i === sel ? " here" : ""}" data-pick="${esc(i)}" title="${esc(lab(i))} ${esc(idd(i))}"><span class="lt">${LB(i)}</span> ${idlink(i)}${I[i] && I[i].h ? ' <span class="mk held">held</span>' : ""}${I[i] && I[i].mk ? ' <span class="mk bad">mark</span>' : ""}${I[i] && I[i].unst ? ' <span class="mk bad">not stated</span>' : ""}</div>`).join("")).join("");
    box.querySelector("input").addEventListener("input", e => { const q = e.target.value.toLowerCase(); box.querySelectorAll(".li").forEach(x => { x.hidden = q && !x.textContent.toLowerCase().includes(q); }); });
    box.addEventListener("click", e => { if (e.target.closest("a.id")) return; const x = e.target.closest("[data-pick]"); if (x) nav(mode, x.dataset.pick); });
    return box;
  }
  const fld = (n, v) => `<div class="fld"><span>${esc(n)}</span><span>${v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length) ? '<span class="muted">empty</span>' : v}</span></div>`;
  function decisionView(main) {
    const wrap = document.createElement("div"); wrap.className = "split";
    const sel = state.sel.decision || decisions.find(i => I[i].project_wide) || decisions[0];
    state.sel.decision = sel;
    wrap.appendChild(listPane("Decisions", decisions.sort((a, b) => (I[b].project_wide ? 1 : 0) - (I[a].project_wide ? 1 : 0)), sel, "decision", i => I[i].project_wide ? "project-wide" : "level " + I[i].lv));
    const card = document.createElement("section"); card.className = "card col"; card.id = "card";
    wrap.appendChild(card); main.appendChild(wrap);
    if (!sel) { card.innerHTML = "<p>No decision in the model.</p>"; return; }
    const it = I[sel];
    const ev = e => { const s = String(e ?? ""); const m = s.match(/^(passage|item):(.+)$/); return m ? named(m[2].trim()) : rich(s); };
    const opts = (it.options || []).map(o => typeof o === "string" ? { text: o } : o);
    const evalHtml = e => !e ? '<span class="muted">empty</span>' : typeof e === "string" ? rich(e) : Object.entries(e).map(([k, v]) => `<div><b>${esc(k)}:</b> ${rich(v)}</div>`).join("");
    const governs = (it.governs || []), elem = (it.element || []);
    const heldItems = Object.keys(I).filter(x => (I[x].h || []).includes(sel));
    const related = new Set([...(it.supersedes || []), ...(it.superseded_by || [])]);
    const gov = new Set([...governs, ...elem]);
    decisions.forEach(o => { if (o !== sel && ((I[o].governs || []).concat(I[o].element || [])).some(x => gov.has(x))) related.add(o); });
    const ans = it.ans || [];
    const decided = ans.length || it.s === "approved" ? "the project authority" + (ans.length ? ", by the answers below" : "") : "the agent: a proposal, not yet answered";
    const doubts = G ? G.doubts.filter(d => d.decision === sel || d.changes.includes(sel)) : [];
    card.innerHTML = `<p class="caps">Decision ${idlink(sel)} · ${esc(it.subtype || "decision")} · level ${esc(it.lv)}${it.project_wide ? " · project-wide" : ""}</p><h2>${rich(it.summary || it.question || it.text || sel)}</h2><p>${marks(sel)}</p>${holders(sel)}` +
      fld("Question", it.question ? rich(it.question) : "") + fld("Criteria", (it.criteria || []).length ? `<ul>${it.criteria.map(c => `<li>${rich(typeof c === "string" ? c : JSON.stringify(c))}</li>`).join("")}</ul>` : "") +
      fld("Options", opts.length ? `<table class="t"><tr><th>Option</th><th>Evaluation against the criteria</th><th>Evidence</th></tr>${opts.map(o => `<tr><td>${o.chosen ? '<span class="mk ok">chosen</span> ' : ""}<b>${esc(o.name || "")}</b> ${rich(o.text)}</td><td>${evalHtml(o.evaluation)}</td><td>${o.evidence ? ev(o.evidence) : '<span class="muted">empty</span>'}</td></tr>`).join("")}</table>` : "") +
      fld("Choice", it.choice ? rich(it.choice) : "") + fld("Rationale", it.rationale ? rich(it.rationale) : "") +
      fld("Assumptions", (it.assumptions || []).map(a => named(a)).join("; ")) + fld("Consequences", it.consequences ? rich(Array.isArray(it.consequences) ? it.consequences.join(" ") : it.consequences) : "") +
      fld("Confirmation", it.confirmation ? rich(it.confirmation) : "") + fld("Evidence", it.evidence ? rich(typeof it.evidence === "string" ? it.evidence : JSON.stringify(it.evidence)) : (it["ext-ref"] ? esc(JSON.stringify(it["ext-ref"])) : "")) +
      fld("Status", esc(it.s)) +
      fld("Governs", governs.map(g => named(g)).join("; ") + (elem.length ? `${governs.length ? "; " : ""}${elem.map(g => named(g)).join("; ")} <span class="muted small">(field element)</span>` : "")) +
      fld("Realizes", (it.realizes || []).map(r => named(r)).join("; ")) +
      fld("Holds while draft", heldItems.length ? `${plural(heldItems.length, "item")}: ${heldItems.slice(0, 40).map(x => named(x)).join("; ")}${heldItems.length > 40 ? " …" : ""}` : "") +
      fld("Decided by", esc(decided)) +
      fld("History", ans.length ? ans.map(a => `<div>${a.date ? esc(a.date) : "no date stated"} · gate ${esc(a.gate)}, row ${esc(a.row)}${a.outcome ? " · " + esc(a.outcome) : ""}: “${rich(a.text)}”</div>`).join("") : `<span class="muted">no change of status recorded: ${esc(it.s)} since the agent wrote it</span>`) +
      fld("Related decisions", [...related].map(r => `${named(r)} <span class="muted small">${(it.supersedes || []).includes(r) ? "superseded by this one" : (it.superseded_by || []).includes(r) ? "supersedes this one" : "governs the same element"}</span>`).join("<br>")) +
      fld("Agent's note", it.note ? rich(it.note) : "") +
      (doubts.length ? fld("Doubts of the gate on it", doubts.map(d => `<span class="nm" data-mode="gate">${esc(d.n)}</span>: ${rich(d.q)}`).join("<br>")) : "");
    card.querySelectorAll('[data-mode="gate"]').forEach((x, k) => x.addEventListener("click", ev2 => { ev2.stopPropagation(); state.sel.gate = { kind: "doubt", n: doubts[k].n }; nav("gate"); }));
  }

  // ------------------------------------------------------------------ trace view (EXP.R32 to EXP.R35)
  const reqs = Object.keys(I).filter(i => I[i].kind === "requirement");
  const LINKNAME = { "derives-from": "derives from", "allocated-to": "allocated to", element: "element (field element)", realizes: "realised by", step: "exercised by a step of", spec: "rendered in" };
  function upTree(id, depth, seen) {
    if (depth > 8 || seen.has(id)) return "";
    seen.add(id);
    const it = I[id]; let h = "";
    for (const p of (it && it["derives-from"]) || []) h += `<div class="node"><span class="lk">derives from</span>${named(p)}${marks(p)}<div class="sub">${upTree(p, depth + 1, seen)}</div></div>`;
    for (const s of (it && it.sp) || []) h += `<div class="node"><span class="lk">stated in the source</span>§${esc(s.section)} <q>${rich(s.quote)}</q>${s.passage ? " " + idlink(s.passage) : ""}</div>`;
    for (const a of ((it && it.source) || []).filter(a => a && a.ref)) h += `<div class="node"><span class="lk">placed from the existing design</span><code>${esc(a.ref)}</code>${a.rev ? " at " + esc(a.rev) : ""}</div>`;
    return h;
  }
  function downTree(id, depth, seen) {
    if (depth > 8 || seen.has(id)) return "";
    seen.add(id);
    const it = I[id]; if (!it) return "";
    let h = "";
    const dn = it.dn || {};
    const kids = (dn["derives-from"] || []);
    const shown = kids.slice(0, 60);
    for (const c of shown) h += `<div class="node"><span class="lk">${I[c] && I[c].kind === "requirement" ? "refined or derived into" : "derived into"}</span>${named(c)}${marks(c)}<div class="sub">${downTree(c, depth + 1, seen)}</div></div>`;
    if (kids.length > 60) h += `<div class="muted small">and ${kids.length - 60} more</div>`;
    for (const e of it["allocated-to"] || []) h += `<div class="node"><span class="lk">allocated to</span>${named(e)}</div>`;
    for (const e of it.element || []) h += `<div class="node"><span class="lk">element (field element)</span>${named(e)}</div>`;
    for (const r of dn.realizes || []) h += `<div class="node"><span class="lk">realised by ${esc(I[r] ? I[r].kind : "")}</span>${named(r)}</div>`;
    for (const s of dn.step || []) h += `<div class="node"><span class="lk">exercised by a step of</span>${named(s)}</div>`;
    for (const f of it.sf || []) h += `<div class="node"><span class="lk">rendered in the module specification</span>${esc(f.spec)}: <code>${esc(f.field)}</code></div>`;
    return h;
  }
  function traceView(main) {
    const wrap = document.createElement("div"); wrap.className = "split";
    let sel = state.sel.trace;
    if (!sel || sel === "matrix") sel = sel || reqs.find(i => I[i].mk) || reqs[0];
    state.sel.trace = sel;
    const lvSel = `<select id="lvsel" aria-label="Level"><option value="">every level</option>${["system", "pl", "ps"].map(l => `<option value="${l}">${l}</option>`).join("")}</select><button class="bd" data-mode="trace" data-sel="matrix" style="margin-top:4px">Matrix of requirements against elements</button>`;
    const pane = listPane("Requirements", reqs, sel, "trace", i => "level " + I[i].lv + (I[i].basis ? " · " + I[i].basis : ""), lvSel);
    wrap.appendChild(pane);
    pane.querySelector("#lvsel").addEventListener("change", e => { const v = e.target.value; pane.querySelectorAll(".li").forEach(x => { x.hidden = v && I[x.dataset.pick].lv !== v; }); });
    const card = document.createElement("section"); card.className = "card col"; card.id = "card";
    wrap.appendChild(card); main.appendChild(wrap);
    if (state.sel.trace === "matrix") { matrix(card); return; }
    if (!sel) { card.innerHTML = "<p>No requirement in the model.</p>"; return; }
    const it = I[sel] || {}, pz = P[sel];
    if (pz) { card.innerHTML = `<p class="caps">Passage of the source ${idlink(sel)}</p><h2>§${esc(pz.section)}</h2><p>${rich(pz.text)}</p>${pz.out ? fld("Design-statement outcome", esc(pz.out)) : ""}`; return; }
    const uses = (it.uses || []).map(u => `${named(u)}${I[u] && I[u].value ? ` = ${esc(typeof I[u].value === "object" ? Object.entries(I[u].value).map(([k, v]) => k === "all" ? v : k + ": " + v).join(", ") : I[u].value)}${I[u].unit ? " " + esc(I[u].unit) : ""}` : ""}`).join("; ");
    card.innerHTML = `<p class="caps">${esc(kindName(sel))} ${idlink(sel)} · level ${esc(it.lv)} · ${esc(it.s)}</p><h2>${LB(sel)}</h2><p>${marks(sel)}</p>${holders(sel)}${answersOn(sel)}` +
      fld("Text", rich(it.reading && it.basis === "child" ? it.reading : (it.text || it.question || ""))) + fld("Type", esc(it.type || "")) + fld("Uses", uses) +
      (it.note ? fld("Agent's note", rich(it.note)) : "") +
      `<h3>Up: where it comes from</h3><div class="chain">${upTree(sel, 0, new Set()) || '<span class="muted">No parent and no source anchor.</span>'}</div>` +
      `<h3>Down: what realises it</h3><div class="chain">${downTree(sel, 0, new Set()) || '<span class="muted">No child, no element and no realisation.</span>'}</div>` +
      `<p class="small muted">Kinds of link: derives from (refinement or derivation), allocated to (allocation), realised by (satisfaction by a decision or a scenario of functions), exercised by a step (traceability), rendered in a field of a module specification (generation, from its trace file).</p>`;
  }
  function matrix(card) {
    const lv = state.mLevel || (reqs.some(i => I[i].lv === "system") ? "system" : "pl");
    const rs = reqs.filter(i => I[i].lv === lv);
    const tgt = x => (I[x]["allocated-to"] || []).concat(I[x].element || []).filter(e => I[e]);
    const els = [...new Set(rs.flatMap(tgt))];
    const un = rs.filter(r => !tgt(r).length);
    card.innerHTML = `<h2>Requirements of level <select id="mlv">${["system", "pl", "ps"].map(l => `<option ${l === lv ? "selected" : ""}>${l}</option>`).join("")}</select> against elements</h2><p><b>${un.length} of ${rs.length} requirements not allocated</b> (no \`allocated-to\` and no field \`element\`); ${els.length} elements carry the others.</p>` +
      `<div class="matrix"><table><tr><th>Requirement</th>${els.map(e => `<th class="v" title="${esc(lab(e))}">${LB(e)}</th>`).join("")}</tr>${rs.map(r => { const t = new Set(tgt(r)); return `<tr><td>${named(r)}</td>${els.map(e => t.has(e) ? `<td class="x">●</td>` : "<td></td>").join("")}</tr>`; }).join("")}</table></div>`;
    card.querySelector("#mlv").addEventListener("change", e => { state.mLevel = e.target.value; matrix(card); });
  }

  // ------------------------------------------------------------------ context and allocation (EXP.R36 to EXP.R39)
  let diag = null;
  function allocView(main) {
    const wrap = document.createElement("div"); wrap.className = "split3";
    const tree = document.createElement("nav"); tree.className = "list col ptree";
    const kids = {}; Object.keys(I).forEach(i => { const it = I[i]; if ((it.kind === "element" || it.kind === "external") && !it.from_field) { const p = it.parent && I[it.parent] ? it.parent : "_"; (kids[p] = kids[p] || []).push(i); } });
    const walk = (p, d) => (kids[p] || []).map(i => `<li><div class="li" data-pick="${esc(i)}" style="--d:${d}" title="${esc(lab(i))} ${esc(idd(i))}"><span class="lt">${LB(i)}</span> ${idlink(i)} <span class="k">${esc(I[i].kind === "external" ? "external" : I[i].lv)}</span>${I[i].h ? ' <span class="mk held">held</span>' : ""}</div><ul>${walk(i, d + 1)}</ul></li>`).join("");
    tree.innerHTML = `<div class="lh"><b>Product tree</b><input type="search" placeholder="Find" aria-label="Find"></div><ul>${walk("_", 0)}</ul>`;
    tree.querySelector("input").addEventListener("input", e => { const q = e.target.value.toLowerCase(); tree.querySelectorAll(".li").forEach(x => { x.hidden = q && !x.textContent.toLowerCase().includes(q); }); });
    tree.addEventListener("click", e => { if (e.target.closest("a.id")) return; const x = e.target.closest("[data-pick]"); if (x) nav("alloc", x.dataset.pick); });
    const cw = document.createElement("section"); cw.className = "canvasw";
    cw.innerHTML = `<div class="dbar"><ol class="crumbs" id="crumbs"></ol><div class="dirs" id="dirs"></div></div><svg id="svg" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Block diagram"></svg>`;
    const side = document.createElement("aside"); side.className = "panel col"; side.id = "apanel";
    wrap.append(tree, cw, side); main.appendChild(wrap);
    const svg = cw.querySelector("svg");
    diag = makeDiagram(svg, D, {
      tip: (ev, h) => showTip(ev, h),
      go: id => nav("alloc", id),
      select: id => { if (id) { if (state.sel.alloc !== id) { hist.push({ mode: "alloc", sel: state.sel.alloc }); $("back").disabled = false; } state.sel.alloc = id; } allocPanel(id); tree.querySelectorAll(".li").forEach(x => x.classList.toggle("here", x.dataset.pick === id)); },
      rendered: c => crumbs(c),
    });
    const dirs = D.dirs;
    $("dirs").innerHTML = dirs.length ? `<span class="small muted">Path of the thread:</span>` + dirs.map((d, k) => `<button data-dir="${k}" aria-pressed="${state.dir === k}" style="${state.dir === k ? `background: var(--p${k % 4}); border-color: var(--p${k % 4})` : `border-color: var(--p${k % 4})`}">${esc(d.name)}</button>`).join("") : `<span class="small muted">No direction: no instance set in the scenarios</span>`;
    $("dirs").querySelectorAll("button").forEach(b => b.addEventListener("click", () => { const k = +b.dataset.dir; state.dir = state.dir === k ? null : k; render(); }));
    if (state.dir !== null && state.dir !== undefined && dirs[state.dir]) diag.setPath(Object.assign({ k: state.dir % 4 }, dirs[state.dir]));
    const sel = state.sel.alloc;
    if (sel && I[sel]) diag.show(sel); else { diag.render(D.root); allocPanel(null); }
  }
  function crumbs(c) {
    const path = []; for (let x = c; x; x = diag.parentOf(x)) path.unshift(x);
    $("crumbs").innerHTML = path.map(x => `<li><a data-v="${esc(x)}">${x === D.root ? "System context" : LB(x)}</a></li>`).join("");
    $("crumbs").querySelectorAll("a").forEach(a => a.addEventListener("click", () => diag.render(a.dataset.v)));
  }
  function allocPanel(id) {
    const S = $("apanel"); if (!S) return;
    const reqOf = e => { const dn = (I[e] && I[e].dn) || {}; return [...new Set([...(dn["allocated-to"] || []).map(r => [r, "allocated-to"]), ...(dn.element || []).map(r => [r, "element"])].filter(([r]) => I[r] && I[r].kind === "requirement").map(x => x.join("|")))].map(x => x.split("|")); };
    const decOf = (r, e) => decisions.find(d => (I[d].realizes || []).includes(r) && ((I[d].governs || []).concat(I[d].element || [])).includes(e) && (!I[d].subtype || I[d].subtype === "allocation")) || decisions.find(d => (I[d].realizes || []).includes(r) && ((I[d].governs || []).concat(I[d].element || [])).includes(e));
    if (!id) {
      const un = reqs.filter(r => !(I[r]["allocated-to"] || []).length && !(I[r].element || []).length);
      const held = reqs.filter(r => I[r].h);
      S.innerHTML = `<h4>Requirements no element carries <span class="via">${un.length}</span></h4><div id="unalloc">${un.slice(0, 60).map(r => itemLine(r, { note: false })).join("")}${un.length > 60 ? `<p class="muted small">and ${un.length - 60} more</p>` : ""}</div><h4>Requirements held <span class="via">${held.length}</span></h4><div id="heldl">${held.slice(0, 60).map(r => itemLine(r, { note: false })).join("")}${held.length > 60 ? `<p class="muted small">and ${held.length - 60} more</p>` : ""}</div><p class="small muted">Select an element or an interface in the diagram or the tree.</p>`;
      return;
    }
    const it = I[id];
    if (it.kind === "interface") {
      S.innerHTML = `<p class="caps">Interface ${idlink(id)}</p><h3>${LB(id)}</h3>${marks(id)}${holders(id)}<p>Ends: ${(it.ends || []).map(e => named(e)).join(" — ")}</p><p><button class="bd" data-go="${esc(id)}">Open its interface control document</button></p>`;
      return;
    }
    const rq = reqOf(id);
    const ifs = Object.keys(I).filter(f => I[f].kind === "interface" && (I[f].ends || []).includes(id));
    const govs = decisions.filter(d => ((I[d].governs || []).concat(I[d].element || [])).includes(id));
    const insts = it.insts || [];
    S.innerHTML = `<p class="caps">${esc(it.kind)} ${idlink(id)} · level ${esc(it.lv)}${it.owner ? " · owner " + esc(it.owner) : ""}${it.origin ? " · " + esc(it.origin) : ""}</p><h3>${LB(id)}</h3>${marks(id)}${holders(id)}${answersOn(id)}` +
      (it.role ? `<p class="small">Role: ${rich(it.role)}</p>` : "") +
      (it.inst_of ? `<p class="small">Instance of ${named(it.inst_of)}</p>` : "") +
      (insts.length ? `<p class="small">Instances: ${insts.map(x => named(x) + marks(x)).join("; ")}</p>` : "") +
      `<h4>Requirements allocated to it <span class="via">${rq.length}</span></h4><div id="areqs">${rq.slice(0, 80).map(([r, how]) => { const d = decOf(r, id); const derived = I[r].basis === "derived" || (I[r].lv !== "system" && (I[r]["derives-from"] || []).length);
        return `<div class="it">${named(r)}${marks(r)}${derived ? ' <span class="mk">derived</span>' : ""}${how === "element" ? ' <span class="muted small">(field element)</span>' : ""}${d ? `<div class="k">allocated by ${named(d)}</div>` : ""}</div>`; }).join("")}${rq.length > 80 ? `<p class="muted small">and ${rq.length - 80} more, in the trace matrix</p>` : ""}</div>` +
      `<h4>Interfaces <span class="via">${ifs.length}</span></h4>${ifs.map(f => `<div class="it">${named(f)}</div>`).join("") || '<p class="small muted">None.</p>'}` +
      `<h4>Decisions that govern it <span class="via">${govs.length}</span></h4>${govs.map(d => `<div class="it">${named(d)}${marks(d)}</div>`).join("") || '<p class="small muted">None.</p>'}`;
  }

  // ------------------------------------------------------------------ interfaces (EXP.R40 to EXP.R42)
  function ifacesView(main) {
    const wrap = document.createElement("div"); wrap.className = "split"; wrap.style.gridTemplateColumns = "minmax(0, 1fr) 460px";
    const left = document.createElement("section"); left.className = "card col"; left.style.maxWidth = "none";
    const right = document.createElement("aside"); right.className = "panel col"; right.id = "icd";
    wrap.append(left, right); main.appendChild(wrap);
    const conts = Object.keys(D.views);
    const sel = state.sel.ifaces && I[state.sel.ifaces] && I[state.sel.ifaces].kind === "interface" ? state.sel.ifaces : null;
    let c = state.n2 && D.views[state.n2] ? state.n2 : D.root;
    if (sel && !state.n2) { for (const [k, v] of Object.entries(D.views)) if (v.edges.some(e => e.id === sel && e.kind === "internal")) c = k; }
    const v = D.views[c];
    const diagIds = v.nodes.map(n => n.id), farIds = [];
    const portOf = {}; v.ports.forEach(p => p.ids.forEach(i => { portOf[i] = p.far; if (!diagIds.includes(p.far) && !farIds.includes(p.far)) farIds.push(p.far); }));
    const ids = diagIds.concat(farIds), pos = Object.fromEntries(ids.map((x, k) => [x, k]));
    const cells = {};
    const nodir = [];
    for (const e of v.edges) {
      let a = e.a, b = e.b || portOf[e.id];
      if (e.kind === "self") { a = c === D.root ? null : null; b = portOf[e.id]; }
      if (!a || !b) continue;
      const f = I[e.id];
      if (f.dir === "b-to-a") [a, b] = [b, a];
      else if (!f.dir && pos[a] > pos[b]) [a, b] = [b, a];
      if (!f.dir) nodir.push(e.id);
      (cells[a + "|" + b] = cells[a + "|" + b] || []).push(e.id);
      if (f.dir === "both") (cells[b + "|" + a] = cells[b + "|" + a] || []).push(e.id);
    }
    const cats = Object.keys(D.legend);
    const ci = cat => Math.max(0, cats.indexOf(cat)) % 7;
    left.innerHTML = `<h2>N2 matrix of <select id="n2c">${conts.map(k => `<option value="${esc(k)}" ${k === c ? "selected" : ""}>${esc(k === D.root ? "the system context" : lab(k))}</option>`).join("")}</select></h2>` +
      `<p class="small">On the diagonal the parts of the container${farIds.length ? " and, after them, the elements outside it that its interfaces reach" : ""}; in a cell the interfaces between the two, by name; a blank where there is none. ` +
      `<b>Direction:</b> ${nodir.length === v.edges.length ? "the model holds no direction for these interfaces, only their two ends: the matrix is not polarised, and each interface stands once, in the cell above the diagonal." : `the model holds the direction of ${v.edges.length - nodir.length} of these interfaces (field \`direction\`): each stands in the cell from its source row to its destination column; the others, not polarised, above the diagonal.`}</p>` +
      `<div class="legend"><b class="small">Categories, from ${esc(D.legendSource)}:</b>${cats.map((k, i) => `<span><i style="background: var(--c${i % 7})"></i>${esc(D.legend[k])}</span>`).join("")}</div>` +
      `<div class="n2"><table id="n2t">${ids.map((r, i) => `<tr>${ids.map((col, j) => i === j ? `<td class="diag" data-go="${esc(r)}" title="${esc(lab(r))}">${LB(r)}${j >= diagIds.length ? " <span class=\"small\">(outside)</span>" : ""}</td>` : (cells[r + "|" + col] ? `<td>${cells[r + "|" + col].map(f => `<span class="ifc${f === sel ? " here" : ""}" data-f="${esc(f)}" style="border-left-color: var(--c${ci(I[f].cat)})">${LB(f)}${I[f].dir ? " →" : ""}</span>`).join("")}</td>` : `<td class="blank"></td>`)).join("")}</tr>`).join("")}</table></div>`;
    left.querySelector("#n2c").addEventListener("change", e => { state.n2 = e.target.value; render(); });
    left.querySelectorAll(".ifc").forEach(x => x.addEventListener("click", () => nav("ifaces", x.dataset.f)));
    icd(sel);
  }
  function icd(id) {
    const S = $("icd");
    if (!id) { S.innerHTML = `<p class="small muted">Select an interface in a cell for its interface control document.</p>`; return; }
    const it = I[id], dn = it.dn || {};
    const reqsOf = [...new Set([...(dn["allocated-to"] || []), ...(dn.element || [])])].filter(r => I[r] && I[r].kind === "requirement");
    const govs = [...new Set([...(dn.governs || []), ...(dn.element || [])])].filter(d => I[d] && I[d].kind === "decision");
    const steps = [];
    D.flows.forEach(f => f.steps.forEach(s => { if (s.via === id) steps.push([f.id, s.n]); }));
    const owner = e => !I[e] ? "" : I[e].owner ? "owner " + I[e].owner : I[e].kind === "external" ? "external system: its owner is outside the project" : I[e].origin === "given" ? "given part" : "owner not stated";
    const open = [];
    [id, ...reqsOf].forEach(x => (I[x].h || []).forEach(h => open.push([x, h, "to be resolved"])));
    reqsOf.forEach(r => { if (I[r].tbx || /\bTB[DCSR]\b/.test(I[r].text || "")) open.push([r, null, "to be supplied"]); });
    const hsi = it.hsi;
    const hsiHtml = !hsi ? '<span class="muted">none: not a hardware-software interface</span>' : typeof hsi === "string" ? esc(hsi) :
      Object.entries(hsi).map(([k, v]) => `<div><b>${esc(k)}:</b> ${rich(Array.isArray(v) ? v.map(x => typeof x === "string" ? x : JSON.stringify(x)).join("; ") : typeof v === "object" ? JSON.stringify(v) : v)}</div>`).join("");
    S.innerHTML = `<p class="caps">Interface control document · ${idlink(id)}</p><h3>${LB(id)}</h3>${marks(id)}${holders(id)}${answersOn(id)}` +
      fld("Ends", (it.ends || []).map(e => `${named(e)} <span class="muted small">${esc(owner(e))}</span>`).join("<br>")) +
      fld("Category", esc(D.legend[it.cat] || it.cat)) + fld("Direction", it.dir ? esc(it.dir) : "not held in the model") +
      fld("Interface requirements", reqsOf.map(r => `<div>${named(r)}${marks(r)}${(I[r].uses || []).length ? `<div class="small">uses ${(I[r].uses || []).map(u => `${named(u)}${I[u] && I[u].value ? " = " + esc(typeof I[u].value === "object" ? Object.values(I[u].value).join(", ") : I[u].value) + (I[u].unit ? " " + esc(I[u].unit) : "") : ""}`).join("; ")}</div>` : ""}</div>`).join("")) +
      fld("HSI", hsiHtml) + fld("Decisions that govern it", govs.map(d => named(d)).join("<br>")) +
      fld("Steps of scenarios that cross it", steps.map(([f, n]) => `step ${n} of ${named(f)}`).join("<br>")) +
      fld("Open items", open.map(([x, h, k]) => `<div><span class="mk ${k === "to be resolved" ? "held" : "chg"}">${k}</span> ${named(x)}${h ? " · " + named(h) : ""}</div>`).join("")) +
      (it.note ? fld("Agent's note", rich(it.note)) : "");
  }

  // ------------------------------------------------------------------ scenarios (EXP.R43, EXP.R44)
  function scenView(main) {
    const wrap = document.createElement("div"); wrap.className = "split";
    const flowsAlone = D.flows.filter(f => !f.ops.length).map(f => f.id);
    const ids = D.ops.map(o => o.id).concat(flowsAlone);
    const sel = state.sel.scen && ids.concat(D.flows.map(f => f.id)).includes(state.sel.scen) ? state.sel.scen : ids[0];
    state.sel.scen = sel;
    wrap.appendChild(listPane("Operational scenarios", ids, sel, "scen", i => D.ops.some(o => o.id === i) ? "operational scenarios" : "scenarios of functions with no operational scenario"));
    const card = document.createElement("section"); card.className = "card col"; card.id = "card"; card.style.maxWidth = "none";
    wrap.appendChild(card); main.appendChild(wrap);
    if (!sel) { card.innerHTML = "<p>No operational scenario and no scenario of functions in the model.</p>"; return; }
    const op = D.ops.find(o => o.id === sel);
    const flow = D.flows.find(f => f.id === sel);
    const setsHtml = sets => sets.length ? sets.map(s => `<div><b>${esc(s.name)}</b>: ${s.members.map(m => `${I[m.id] ? named(m.id) : `<span class="unres">${esc(m.id)}</span>`}${m.from_field ? ' <span class="mk ff">read from the field instances</span>' : ""}`).join("; ")}</div>`).join("") : '<span class="muted">no instance set</span>';
    let h = "";
    if (op) {
      const it = I[sel];
      h += `<p class="caps">Operational scenario ${idlink(sel)} · ${esc(it.s)}</p><h2>${LB(sel)}</h2><p>${marks(sel)}${op.stated ? '<span class="mk ok">stated by the source</span>' : ""}</p>${holders(sel)}${answersOn(sel)}` +
        fld("Text", rich(it.text)) + fld("Source", (it.sp || []).map(s => `§${esc(s.section)} <q>${rich(s.quote)}</q>`).join("<br>")) +
        fld("Instances, each direction", setsHtml(op.sets));
      h += op.flows.length ? op.flows.map(f => flowHtml(D.flows.find(x => x.id === f))).join("") : `<p class="warnbar">No scenario of functions realises this operational scenario in the model.</p>`;
    } else if (flow) h += flowHtml(flow);
    card.innerHTML = h;
  }
  function laneName(l) { return l === "flow" ? "Flow (the scenario)" : I[l] ? (I[l].name || lab(l)) : String(l); }
  function flowHtml(f) {
    const it = I[f.id];
    const W = 170, X0 = 90, H0 = 54, DY = 34;
    const lanes = f.lanes.slice(); if (f.steps.some(s => s.call) && !lanes.includes("flow")) lanes.unshift("flow");
    const xi = l => X0 + lanes.indexOf(l) * W;
    const SW = Math.max(X0 + lanes.length * W, 820);
    let svg = `<svg width="${SW}" height="${H0 + (f.steps.length + 1) * DY}" xmlns="http://www.w3.org/2000/svg">`;
    lanes.forEach(l => { const x = xi(l); svg += `<line class="lane" x1="${x}" y1="${H0 - 6}" x2="${x}" y2="${H0 + (f.steps.length + 0.5) * DY}"/><g class="lh"><rect x="${x - W / 2 + 6}" y="6" width="${W - 12}" height="34" rx="4"/><text x="${x}" y="27" text-anchor="middle">${esc(laneName(l).slice(0, 24))}</text></g>`; });
    let prev = f.steps.some(s => s.call) ? "flow" : (f.steps[0] && f.steps[0].lane);
    f.steps.forEach((s, k) => {
      const y = H0 + (k + 0.5) * DY, from = s.call ? "flow" : prev, x1 = xi(from), x2 = xi(s.lane);
      const own = s.item && I[s.item] && I[s.item].basis === "child" && I[s.item].text ? I[s.item].text : null;
      const label = s.call ? (s.call.name || (s.call.flow ? lab(s.call.flow) : "")) : s.item ? (own || lab(s.item)) : (s.text || "");
      if (x1 === x2) svg += `<rect class="self" x="${x1 - 6}" y="${y - 9}" width="12" height="18" rx="2"/>`;
      else svg += `<line class="msg${s.wait ? " wait" : ""}" x1="${x1}" y1="${y}" x2="${x2}" y2="${y}" marker-end="url(#ah)"/>`;
      const full = `${s.n}. ${s.wait ? "wait: " : ""}${label}`, room = Math.max(12, Math.floor((SW - Math.min(x1, x2) - 14) / 6.6));
      let shown = full; if (shown.length > room) { shown = shown.slice(0, room - 1); shown = shown.slice(0, Math.max(shown.lastIndexOf(" "), room - 12)) + "…"; }
      svg += `<text class="sl" x="${Math.min(x1, x2) + 8}" y="${y - 5}"><title>${esc(full)}</title>${esc(shown)}</text>`;
      prev = s.lane;
    });
    svg += `<defs><marker id="ah" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8 z" fill="currentColor"/></marker></defs></svg>`;
    const off = f.steps.filter(s => s.guard || (s.wait && s.wait.on_expiry));
    const waits = f.steps.filter(s => s.wait);
    const stepRow = s => `<tr><td class="c">${s.n}</td><td>${I[s.lane] ? named(s.lane) : esc(laneName(s.lane))}</td><td>` +
      (s.call ? (s.call.kind === "flow" ? `calls the flow ${named(s.call.flow)}` : s.call.kind === "undeclared" ? `calls <code>${esc(s.call.name)}</code> <span class="mk bad">not declared</span>` : `calls the ${esc(s.call.kind)} <b>${esc(s.call.name)}</b> of ${named(s.call.element)}${s.call.purpose ? `<span class="lk">${rich(s.call.purpose)}</span>` : ""}`) +
        (s.args && s.args.length ? `<span class="lk">arguments: ${s.args.map(a => rich(a)).join(", ")}</span>` : "") : "") +
      (s.item ? `performs ${I[s.item] || P[s.item] ? named(s.item) : `<span class="unres">${esc(s.item)}</span>`}` : "") + (s.text && !s.call && !s.item ? rich(s.text) : "") +
      (s.instance ? `<span class="lk">on ${named(s.instance)}</span>` : "") + `</td>` +
      `<td>${s.via ? (I[s.via] ? named(s.via) : `<span class="unres">${esc(s.via)}</span>`) : ""}</td>` +
      `<td>${s.wait ? `until ${esc(s.wait.read || "")}${s.wait.value !== undefined && s.wait.value !== null ? " = " + esc(s.wait.value) : ""}; deadline ${s.wait.deadline ? (I[s.wait.deadline] ? named(s.wait.deadline) : esc(s.wait.deadline)) : '<span class="lacks">none</span>'}; on expiry ${s.wait.on_expiry ? rich(s.wait.on_expiry) : '<span class="lacks">none</span>'}` : ""}${s.guard ? `<span class="lk">guard: ${rich(s.guard)}</span>` : ""}</td>` +
      `<td>${s.realizes.map(r => I[r] ? named(r) : `<span class="unres">${esc(r)}</span>`).join("; ")}</td></tr>`;
    return `<h3>Scenario of functions: ${named(f.id)}${marks(f.id)}</h3>${holders(f.id)}` +
      fld("Trigger", it.trigger ? rich(it.trigger) : "") + fld("Preconditions", it.preconditions ? rich(it.preconditions) : "") +
      fld("Scope", (it.scope || []).map(x => named(x)).join("; ")) + fld("Instances", f.sets.length ? f.sets.map(s => `<b>${esc(s.name)}</b>: ${s.members.map(m => (I[m.id] ? named(m.id) : esc(m.id)) + (m.from_field ? ' <span class="mk ff">read from the field instances</span>' : "")).join("; ")}`).join("<br>") : "") +
      `<div class="seq">${svg}</div>` +
      `<table class="t steps"><tr><th>#</th><th>Participant</th><th>Action</th><th>Interface crossed</th><th>Wait or guard</th><th>Realizes</th></tr>${f.steps.map(stepRow).join("")}</table>` +
      `<p class="small"><b>Waits:</b> ${waits.length ? waits.map(s => `step ${s.n}`).join(", ") : "none in the model"}. <b>Off-nominal branches:</b> ${off.length ? off.map(s => `step ${s.n} (${s.guard ? "guard: " + rich(s.guard) : "on expiry: " + rich(s.wait.on_expiry)})`).join("; ") : "none in the model for this scenario"}.</p>` +
      fld("Outcome", it.outcome ? rich(it.outcome) : "") + fld("Test case", it.test_case ? rich(it.test_case) : "") + fld("Realizes", (it.realizes || []).map(r => named(r)).join("; "));
  }

  window.__explorer = { nav, go, state, render, openDoubt: n => { state.sel.gate = { kind: "doubt", n }; nav("gate", state.sel.gate, false); }, openSect: s => { state.sel.gate = { kind: "sect", s }; nav("gate", state.sel.gate, false); } };
  render();
})();
