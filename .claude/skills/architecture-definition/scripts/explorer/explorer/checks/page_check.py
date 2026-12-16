"""Browser check of an explorer page (evaluation EE4, EE5, EE13, EE20): each of the six views rendered at each window
size, with a doubt, a decision, a requirement, an element, an interface and a scenario opened.

Per size and view: console errors and page errors; an element wider than its parent outside a scrolling box; a text
cut in a box that hides overflow (a one-line row whose full text is in its `title` is the list's design, not a cut);
an identifier of the identifier form outside a link; an identifier link that names no item, or whose file is missing
or shorter than its line. On the gate view as it opens: what is asked, the status and counts, every group with its
counts (at most the bound), the list of the doubts answered one by one down to its last line, the count of the
consent list, and the first doubt with its options, recommendation, first item and first evidence, each within the
window height and not hidden in its column. The words to read counted on the rendered page (the text marked `.w2r`:
what is asked, how to answer, every doubt answered one by one as it opens, the consent list) against the count the
page states, within 2 %. The block diagram: every element reached and back.

`run` prints the verdict and the failing items only; `check` returns them. The browser is the one of the
`human-projection` setup: `AEO_BROWSER` and the library path, exported by `check_page.py --env`.
"""
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

MODES = ("gate", "decision", "trace", "alloc", "ifaces", "scen")

JS_LAYOUT = r"""
() => {
  const out = { overflow: [], cut: [] };
  const skip = el => el.closest("svg") || el.closest("#tip") || el.closest("option") || el.closest("script,style");
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const name = el => (el.id ? "#" + el.id : "") + (el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).join(".") : "") + " <" + el.tagName.toLowerCase() + "> " + (el.textContent || "").trim().slice(0, 60);
  const titled = el => { for (let x = el, k = 0; x && k < 3; x = x.parentElement, k++) if (x.title) return true; return false; };
  for (const el of document.body.querySelectorAll("*")) {
    if (skip(el) || !vis(el)) continue;
    const cs = getComputedStyle(el);
    const ox = cs.overflowX, oy = cs.overflowY;
    const text = (el.textContent || "").trim();
    if (text && (ox === "hidden" || ox === "clip") && el.scrollWidth > el.clientWidth + 1 && !titled(el)) out.cut.push(name(el));
    if (text && (oy === "hidden" || oy === "clip") && el.scrollHeight > el.clientHeight + 1 && el !== document.body && !titled(el)) out.cut.push(name(el));
    if ((ox === "auto" || ox === "scroll") && el.scrollWidth > el.clientWidth + 1 && !el.matches(".matrix,.n2,.seq,.dbar,.xpop")) out.overflow.push("scrolls sideways: " + name(el));
    const p = el.parentElement; if (!p || p === document.documentElement) continue;
    const r = el.getBoundingClientRect(), pr = p.getBoundingClientRect();
    if (r.right > pr.right + 1 || r.left < pr.left - 1) {
      // inside a scrolling box between it and the body: not an overflow
      let a = p, scroll = false;
      while (a && a !== document.body) { const s = getComputedStyle(a).overflowX; if (s === "auto" || s === "scroll") { scroll = true; break; } a = a.parentElement; }
      if (!scroll && cs.position !== "fixed" && cs.position !== "absolute") out.overflow.push(name(el));
    }
  }
  if (document.documentElement.scrollWidth > window.innerWidth + 1) out.overflow.push("page wider than the window: " + document.documentElement.scrollWidth);
  return out;
}
"""

JS_IDS = r"""
() => {
  const D = DATA, I = D.items, P = D.passages;
  const FORM = new RegExp("^(?:" + D.meta.idForm + ")$");
  const RX = /[A-Za-z0-9][A-Za-z0-9_./-]*[A-Za-z0-9]|[A-Za-z0-9]/g, SUB = /[A-Za-z0-9][A-Za-z0-9_.-]*[A-Za-z0-9]|[A-Za-z0-9]/g;
  const resolve = t => (I[t] || P[t] ? t : (D.iss[t] || null));
  const out = { outside: [], links: [], bad: [], unres: [] };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode())) {
    const el = n.parentElement;
    if (!el || el.closest("script,style,a.id,.unres,input,select,textarea,#tip")) continue;
    const r = el.getBoundingClientRect(); if (!r.width && !r.height) continue;
    const s = n.nodeValue; let m; RX.lastIndex = 0;
    while ((m = RX.exec(s))) {
      const toks = m[0].includes("/") && !resolve(m[0]) ? (m[0].match(SUB) || []) : [m[0]];
      for (const t of toks) if (FORM.test(t) || resolve(t) && t.length >= 6 && /\d/.test(t) && /[A-Z]/.test(t)) out.outside.push(t + " in: " + s.trim().slice(0, 70));
    }
  }
  for (const a of document.querySelectorAll("a.id")) {
    const id = a.dataset.id;
    if (!I[id] && !P[id]) out.bad.push(id + " names no item");
    else out.links.push(a.getAttribute("href") || "");
    if (!a.getAttribute("href")) out.bad.push(id + " has no link to its line");
  }
  for (const u of document.querySelectorAll(".unres")) out.unres.push(u.textContent.trim());
  return out;
}
"""

JS_FIRST = r"""
() => {
  const H = window.innerHeight, out = { missing: [], below: [], groups: 0, rows: 0 };
  const box = (sel, col) => {
    const el = typeof sel === "string" ? document.querySelector(sel) : sel;
    if (!el) { out.missing.push(String(sel)); return; }
    const r = el.getBoundingClientRect();
    let lim = H;
    const c = col ? document.querySelector(col) : null;
    if (c) lim = Math.min(lim, c.getBoundingClientRect().bottom);
    if (r.bottom > lim + 1 || r.top < 0 || r.height === 0) out.below.push(`${typeof sel === "string" ? sel : el.className} bottom ${Math.round(r.bottom)} > ${Math.round(lim)}`);
  };
  box(".ask"); box("#strip");
  const heads = document.querySelectorAll("#outline .ghead"); out.groups = heads.length;
  heads.forEach(h => box(h, "#outline"));
  const rows = document.querySelectorAll("#outline .row"); out.rows = rows.length;
  if (rows.length) box(rows[rows.length - 1], "#outline");
  rows.forEach(r => { if (r.getBoundingClientRect().height > 24) out.below.push("row " + r.dataset.n + " is more than one line"); });
  box("#sect-consent", "#outline");
  box("#stage .opt", "#stage"); box("#stage .recb", "#stage");
  box("#pi .it, #pi p", "#panel"); box("#pe .ev, #pe p", "#panel");
  return out;
}
"""

JS_WORDS = r"""
(root) => {
  let n = 0;
  const els = [...document.querySelectorAll(root + " .w2r")].filter(e => !e.parentElement.closest(".w2r"));
  for (const e of els) n += e.textContent.split(/\s+/).filter(Boolean).length;
  return n;
}
"""


def _browser():
    exe = os.environ.get("AEO_BROWSER")
    if not exe or not Path(exe).exists():
        return None
    return exe


def check(page, sizes=((1440, 900), (1920, 1080)), screens=None, clickthrough=True):
    """-> {"ok": bool, "fail": [str], "info": {...}}; raises RuntimeError when no browser can run."""
    from playwright.sync_api import sync_playwright
    exe = _browser()
    if not exe:
        raise RuntimeError("no browser: run eval \"$(python3 <aeo-agent>/.claude/skills/human-projection/scripts/check_page.py --env)\"")
    page = Path(page).resolve()
    fail, info = [], {"sizes": {}}
    if screens:
        Path(screens).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        for w, h in sizes:
            tag = f"{w}x{h}"
            pg = br.new_page(viewport={"width": w, "height": h})
            errors = []
            pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(page.as_uri())
            pg.wait_for_timeout(150)
            has_gate = pg.evaluate("() => !!(DATA.gate && DATA.gate.doubts.length)")
            si = info["sizes"][tag] = {}
            unres = set()
            if has_gate:
                pg.evaluate("() => window.__explorer.nav('gate', undefined, false)")
                pg.wait_for_timeout(50)
                f = pg.evaluate(JS_FIRST)
                si["first_screen"] = f
                for x in f["missing"]:
                    fail.append(f"{tag} gate first screen: {x} missing")
                for x in f["below"]:
                    fail.append(f"{tag} gate first screen: {x}")
                bound = pg.evaluate("() => DATA.gate.bound")
                if f["groups"] > bound["groups"]:
                    fail.append(f"{tag} gate: {f['groups']} groups, above {bound['groups']}")
            for mode in MODES:
                pg.click(f'#modes button[data-mode="{mode}"]')
                pg.wait_for_timeout(60)
                _open(pg, mode)
                pg.wait_for_timeout(60)
                lay = pg.evaluate(JS_LAYOUT)
                for x in lay["overflow"]:
                    fail.append(f"{tag} {mode}: overflow {x}")
                for x in lay["cut"]:
                    fail.append(f"{tag} {mode}: cut text {x}")
                ids = pg.evaluate(JS_IDS)
                for x in ids["outside"]:
                    fail.append(f"{tag} {mode}: identifier outside a link: {x}")
                for x in ids["bad"]:
                    fail.append(f"{tag} {mode}: link {x}")
                for x in _bad_hrefs(page, ids["links"]):
                    fail.append(f"{tag} {mode}: link {x}")
                unres.update(ids["unres"])
                if screens:
                    pg.screenshot(path=str(Path(screens) / f"{mode}-{tag}.png"))
            si["unresolved_marked"] = sorted(unres)
            if has_gate:
                si["words"] = words = _words(pg)
                if abs(words["counted"] - words["stated"]) > 0.02 * max(words["stated"], 1):
                    fail.append(f"{tag} words to read: counted {words['counted']}, stated {words['stated']}")
                if words["shown"] != words["stated"]:
                    fail.append(f"{tag} words to read: shown {words['shown']}, data {words['stated']}")
            if clickthrough and tag == f"{sizes[0][0]}x{sizes[0][1]}":
                ct = _clickthrough(pg)
                si["clickthrough"] = ct
                fail.extend(f"{tag} block diagram: {x}" for x in ct["fail"])
            for e in errors:
                fail.append(f"{tag}: console error {e}")
            pg.close()
        br.close()
    return {"ok": not fail, "fail": fail, "info": info}


def _open(pg, mode):
    """Open in each view the item the criteria name: a doubt, a decision, a requirement, an element, an interface,
    a scenario (the gate, decision, trace and scenario views open their first one)."""
    if mode == "alloc":
        pg.evaluate("""() => { const I = DATA.items; const e = Object.keys(I).find(i => I[i].kind === 'element' && I[i].dn && (I[i].dn['allocated-to'] || I[i].dn.element)) || Object.keys(I).find(i => I[i].kind === 'element');
          if (e) window.__explorer.nav('alloc', e, false); }""")
    elif mode == "ifaces":
        pg.evaluate("""() => { const I = DATA.items; const f = Object.keys(I).find(i => I[i].kind === 'interface');
          if (f) window.__explorer.nav('ifaces', f, false); }""")


def _bad_hrefs(page, hrefs):
    out = []
    lines = {}
    for h in sorted(set(hrefs)):
        if not h:
            continue
        u = urlparse(h)
        if u.scheme and u.scheme != "file":
            out.append(f"{h}: not a file")
            continue
        p = (page.parent / unquote(u.path)).resolve()
        if p not in lines:
            lines[p] = len(p.read_text(encoding="utf-8", errors="replace").splitlines()) if p.is_file() else None
        if lines[p] is None:
            out.append(f"{h}: file missing")
            continue
        m = re.match(r"L(\d+)$", u.fragment or "")
        if m and int(m.group(1)) > lines[p]:
            out.append(f"{h}: the file has {lines[p]} lines")
    return out


def _words(pg):
    pg.evaluate("() => window.__explorer.nav('gate', undefined, false)")
    counted = pg.evaluate(JS_WORDS, ".ask")
    full = pg.evaluate("() => DATA.gate.entries.filter(e => e.form === 'full').map(e => e.n)")
    per = {}
    for n in full:
        pg.evaluate("(n) => window.__explorer.openDoubt(n)", n)
        per[n] = pg.evaluate(JS_WORDS, "#stage")
        counted += per[n]
    pg.evaluate("() => window.__explorer.openSect('consent')")
    consent = pg.evaluate(JS_WORDS, "#stage")
    counted += consent
    stated = pg.evaluate("() => DATA.gate.words")
    shown = int(pg.evaluate("() => document.getElementById('w2rcount').textContent").replace(",", ""))
    pg.evaluate("() => window.__explorer.nav('gate', undefined, false)")
    return {"counted": counted, "stated": stated, "shown": shown, "consent": consent, "per_doubt": per}


def _clickthrough(pg):
    """Every element of the product tree reached in the block diagram, selected, and the way back (EE13)."""
    res = pg.evaluate("""async () => {
      const I = DATA.items, X = window.__explorer, out = { reached: 0, fail: [], back: 0 };
      const els = Object.keys(I).filter(i => (I[i].kind === 'element' || I[i].kind === 'external') && !I[i].from_field);
      X.nav('alloc', undefined, false);
      for (const e of els) {
        X.nav('alloc', e);
        await new Promise(r => setTimeout(r, 5));
        const nd = document.querySelector(`#svg .nd[data-id="${e}"]`);
        const crumbs = [...document.querySelectorAll('#crumbs li')].map(x => x.textContent.trim());
        const own = DATA.views[e] && crumbs[crumbs.length - 1] === I[e].lab;
        if (!nd && !own) { out.fail.push(e + ' not drawn in the view that opens for it'); continue; }
        if (nd && !nd.classList.contains('sel')) out.fail.push(e + ' not selected');
        const p = document.querySelector('#apanel h3');
        if (!p || !p.textContent.trim()) out.fail.push(e + ' no panel');
        out.reached++;
        document.getElementById('back').click();
        await new Promise(r => setTimeout(r, 5));
        out.back++;
      }
      return out;
    }""")
    return res


def run(page, screens=None, sizes=((1440, 900), (1920, 1080))):
    try:
        r = check(page, sizes, screens)
    except RuntimeError as e:
        print(f"NO BROWSER: {e}")
        return 2
    if r["ok"]:
        print(f"PASS {page}")
        return 0
    print(f"FAIL {page}: {len(r['fail'])} items")
    for f in r["fail"]:
        print("  " + f)
    return 1
