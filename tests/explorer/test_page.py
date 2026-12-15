"""The page in the browser (EE2 to EE15, EE20 at L1): each view rendered at 1440 x 900 and 1920 x 1080 px and read
back from the DOM. Skipped when the browser of the `human-projection` setup is not exported."""
from collections import defaultdict

import pytest

from conftest import needs_browser
from explorer.checks.page_check import check
from test_gate import _set_major, pad_words, write_all_answers

pytestmark = needs_browser

MODES = ["gate", "decision", "trace", "alloc", "ifaces", "scen"]


def nav(pg, mode, sel=None):
    if sel is None:
        pg.evaluate("(m) => window.__explorer.nav(m, undefined, false)", mode)
    else:
        pg.evaluate("([m, s]) => window.__explorer.nav(m, s, false)", [mode, sel])
    pg.wait_for_timeout(20)


def text(pg, sel):
    return pg.eval_on_selector(sel, "e => e.textContent")


# ---------------------------------------------------------------- EE4, EE5, EE13 (click-through), EE20
@pytest.mark.parametrize("variant", ["g1", "g2", "derived", "major21", "words6100", "answered"])
def test_page_check(fx, variant):
    inputs = {"g2": "inputs-g2.yaml", "derived": "inputs-derived.yaml"}.get(variant, "inputs-g1.yaml")
    if variant == "major21":
        _set_major(fx, 21)
    if variant == "words6100":
        pad_words(fx, 6100)
    if variant == "answered":
        write_all_answers(fx)
    page, rep, d = fx.build(inputs, name=variant)
    r = check(page, screens=fx.root / "screens" / variant)
    assert r["ok"], "\n".join(r["fail"])
    for tag, si in r["info"]["sizes"].items():
        assert set(si["unresolved_marked"]) == set(rep["unresolved"]["identifiers"])
        assert si["words"]["stated"] == d["gate"]["words"]
        assert abs(si["words"]["counted"] - si["words"]["stated"]) <= 0.02 * si["words"]["stated"]
    ct = r["info"]["sizes"]["1440x900"]["clickthrough"]
    assert ct["reached"] == ct["back"] == sum(1 for v in d["items"].values() if v["kind"] in ("element", "external"))
    assert len(list((fx.root / "screens" / variant).glob("*.png"))) == 12


# ---------------------------------------------------------------- EE2: headings
def test_headings_name_concern_reader_practice(fx, open_page):
    page, _, _ = fx.build()
    pg = open_page(page)
    for m in MODES:
        pg.click(f'#modes button[data-mode="{m}"]')
        h = text(pg, "#vhead")
        for part in ("Concern:", "Reader:", "Practice:"):
            assert part in h
        assert all(len(x.strip()) > 10 for x in h.replace("Reader:", "|").replace("Practice:", "|").split("|"))
    assert pg.eval_on_selector_all("#modes button", "bs => bs.length") == 6


# ---------------------------------------------------------------- EE3: exceptions of each view
def test_exceptions_of_each_view(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    held = {i for i, v in d["items"].items() if v.get("h")}
    scope = {"gate": {i for x in d["gate"]["doubts"] for i in x["changes"]},
             "decision": {i for i, v in d["items"].items() if v["kind"] == "decision"},
             "trace": {i for i, v in d["items"].items() if v["kind"] == "requirement"}}
    for m in MODES:
        nav(pg, m)
        shown = set(pg.eval_on_selector_all("#exc .xpop .it > a.id", "as => as.map(a => a.dataset.id)"))
        if m in scope:
            assert shown == held & scope[m], m
        assert "1 identifier not found in the model" in text(pg, "#exc")
        for i in shown:
            hb = pg.eval_on_selector(f'#exc .xpop .it:has(a.id[data-id="{i}"]) .hb', "e => e.textContent")
            assert "Held by" in hb and d["items"][d["items"][i]["h"][0]]["lab"] in hb   # holder by meaning


# ---------------------------------------------------------------- EE6: sections and parts of the gate view
def test_gate_sections_in_order(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    order = pg.evaluate("""() => [...document.querySelectorAll('.ask, #strip, #outline .grp, #outline .sect')]
        .map(e => e.id || e.className.split(' ')[0])""")
    first_sect = order.index("sect-consent")
    assert order[:2] == ["ask", "strip"] and set(order[2:first_sect]) == {"grp"}
    assert order[first_sect:] == ["sect-consent", "sect-proposals", "sect-withdrawn", "sect-outcome", "sect-status",
                                  "sect-sample", "sect-sources"]
    pg.evaluate("() => window.__explorer.openSect('sources')")
    src = text(pg, "#stage")
    assert "5f1e0c9a7b3d2e4f" in src
    import hashlib
    for r in d["meta"]["inputs"]:
        f = (fx.root / "out" / r["path"]).resolve()
        assert hashlib.sha256(f.read_bytes()).hexdigest()[:12] in src
    pg.evaluate("() => window.__explorer.openSect('sample')")
    s = text(pg, "#stage")
    assert "Section 2.1" in s and "A watering cycle starts at the times of the schedule" in s
    pg.evaluate("() => window.__explorer.openSect('proposals')")
    s = text(pg, "#stage")
    assert "1 of 2 answered one by one" in s and "Keep: log both the start and the end." in s
    assert "answered by the answer for the set" in s and "The controller shall keep the record of the cycles for 30 days." in s
    pg.evaluate("() => window.__explorer.openSect('status')")
    assert "Failures of the checks: 2" in text(pg, "#stage")


def test_each_doubt_with_its_parts(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    for x in d["gate"]["doubts"]:
        if x["cluster"]:
            continue
        pg.evaluate("(n) => window.__explorer.openDoubt(n)", x["n"])
        st = text(pg, "#stage")
        assert pg.eval_on_selector_all("#stage .opt", "e => e.length") == len(x["opts"])
        assert pg.eval_on_selector_all("#stage .opt details", "e => e.length") == sum(1 for o in x["opts"] if o["edit"])
        assert pg.eval_on_selector_all("#stage .opt.rec", "e => e.length") == 1
        if not x["why"]:
            assert "This doubt lacks its reason." in st
        pn = text(pg, "#panel")
        assert f"Items the answer changes{len(x['changes'])}" in pn.replace(" ", "").replace("Itemstheanswerchanges", "Items the answer changes")
        n_ev = pg.eval_on_selector_all("#pe .ev", "e => e.length")
        total = len(x["evidence"]) + len(x["rulings"]) + len(x["quotes"])
        assert n_ev == min(3, total)
        if total > 3:
            pg.click('#panel .moreb[data-x="pe"]')
            assert pg.eval_on_selector_all("#pe .ev", "e => e.length") == total
    pg.evaluate("() => window.__explorer.openSect('withdrawn')")
    assert "D-31" in text(pg, "#stage") and "Its premise no longer holds" in text(pg, "#stage")


# ---------------------------------------------------------------- EE7: derived marks on the page
def test_derived_marks(fx, open_page):
    page, _, d = fx.build("inputs-derived.yaml")
    pg = open_page(page)
    pg.evaluate("() => window.__explorer.openDoubt('X-1')")
    assert pg.eval_on_selector_all("#stage .badges .mk.der", "e => e.length") == 5
    assert "Spread 2" in text(pg, "#stage .badges") and "Rank 5 of 5" in text(pg, "#stage .badges")
    pg.evaluate("() => window.__explorer.openDoubt('X-3')")
    st = text(pg, "#stage")
    assert "Major" in st and "against the ruling" in st and "No: the console is not a safety device." in st
    assert "Why: The recommendation makes the console a safety device" in st
    assert "ranking rule" in text(pg, "#outline .ohead")


# ---------------------------------------------------------------- EE8: warnings and the consent list
def test_load_warning_and_consent_list(fx, open_page):
    _set_major(fx, 21)
    page, _, d = fx.build()
    pg = open_page(page)
    load = text(pg, "#load")
    assert "Above the load bound" in load and "21 major doubts" in load
    pg.evaluate("() => window.__explorer.openSect('consent')")
    st = text(pg, "#stage")
    assert "Consent to the list as a set on the row consent" in st and "take a doubt out of it" in st
    cons = [e["n"] for e in d["gate"]["entries"] if e["form"] == "consent"]
    assert pg.eval_on_selector_all("#stage .cdoubt", "e => e.length") == len(cons)
    d21 = next(x for x in d["gate"]["doubts"] if x["rank"] == 21)
    assert d21["q"] in st and all(o["text"] in st for o in d21["opts"]) and d21["why"] in st
    assert "major" in text(pg, f'#stage .cdoubt:has(button[data-open="{d21["n"]}"]) .badges')
    assert not pg.evaluate("""() => [...document.querySelectorAll('#stage .cdoubt *')].some(e => {
        const s = getComputedStyle(e); return (s.overflow === 'hidden' || s.textOverflow === 'ellipsis') && e.scrollWidth > e.clientWidth; })""")


def test_no_warning_within_the_bound(fx, open_page):
    page, _, _ = fx.build()
    pg = open_page(page)
    assert text(pg, "#load") == "Within the load bound"


# ---------------------------------------------------------------- EE9: item links, cluster, ruling
EXPECT_MODE = {"decision": "decision", "requirement": "trace", "parameter": "trace", "issue": "trace",
               "element": "alloc", "external": "alloc", "interface": "ifaces", "scenario": "scen"}


def test_item_links_open_the_view_that_frames_the_item(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    first = {}
    for x in sorted(d["gate"]["doubts"], key=lambda x: x["rank"]):
        first.setdefault(x["group"], x)
    assert len(first) == 5
    for x in first.values():
        pg.evaluate("(n) => window.__explorer.openDoubt(n)", x["n"])
        if pg.query_selector('#panel .moreb[data-x="pi"]'):
            pg.click('#panel .moreb[data-x="pi"]')
        ids = pg.eval_on_selector_all("#pi .it > .nm[data-go]", "e => e.map(x => x.dataset.go)")
        assert ids == x["changes"]
        for i in ids:
            pg.evaluate("(n) => window.__explorer.openDoubt(n)", x["n"])
            if pg.query_selector('#panel .moreb[data-x="pi"]'):
                pg.click('#panel .moreb[data-x="pi"]')
            pg.click(f'#pi .it > .nm[data-go="{i}"]')
            pg.wait_for_timeout(30)
            kind = d["items"][i]["kind"] if i in d["items"] else "passage"
            mode = EXPECT_MODE.get(kind, "trace")
            if kind == "context":
                mode = "scen" if i in [o["id"] for o in d["ops"]] else "trace"
            st = pg.evaluate("() => window.__explorer.state")
            assert st["mode"] == mode and st["sel"][mode] == i, (i, st)
            if mode == "alloc":
                assert pg.query_selector(f'#svg .nd.sel[data-id="{i}"]') or i in d["views"]
            elif mode == "ifaces":
                assert i in text(pg, "#icd")
            else:
                assert i in text(pg, "#card")
            pg.click("#back")
            assert pg.evaluate("() => window.__explorer.state.mode") == "gate"


def test_cluster_rendered(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    c = d["gate"]["clusters"][0]
    pg.click(f'#outline .row[data-n="{c["lead"]}"]')
    assert pg.eval_on_selector_all("#stage .clu .mem", "e => e.length") == 3
    assert pg.eval_on_selector_all("#stage .clu .mem.diff", "e => e.length") == 1
    assert c["differ"][0] in text(pg, "#stage .clu .mem.diff")
    assert pg.eval_on_selector_all("#stage .ansb", "e => e.length") == 1
    assert c["question"] in text(pg, "#stage h2")
    assert "3 doubts, one question" in text(pg, f'#outline .row[data-n="{c["lead"]}"]')


def test_ruling_rendered(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    x = next(x for x in d["gate"]["doubts"] if x["rulings"])
    pg.evaluate("(n) => window.__explorer.openDoubt(n)", x["n"])
    pe = text(pg, "#pe")
    assert "“No: the console is not a safety device.”" in pe and "2026-11-30" in pe and "ruling" in pe


# ---------------------------------------------------------------- EE10: answers, outcome, ledger
def test_answers_rendered(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    raw = (fx.arch / "answers/g1.md").read_text()
    for x in d["gate"]["doubts"]:
        if not x["answer"]:
            continue
        pg.evaluate("(n) => window.__explorer.openDoubt(n)", x["n"])
        g = text(pg, "#stage .ansb .given")
        assert f"“{x['answer']['text']}”" in g and x["answer"]["date"] in g and x["answer"]["text"] in raw
    pg.evaluate("() => window.__explorer.openSect('outcome')")
    assert "3 of 30 answered" in text(pg, "#stage")


def test_outcome_rendered(fx, open_page):
    write_all_answers(fx)
    page, _, d = fx.build()
    pg = open_page(page)
    pg.evaluate("() => window.__explorer.openSect('outcome')")
    st = text(pg, "#stage")
    o = d["gate"]["outcome"]
    cells = pg.eval_on_selector_all("#stage table.t tr:nth-child(2) td", "e => e.map(x => x.textContent)")
    assert cells == [str(o["kept"]), str(o["changed"]), str(o["rejected"]), str(o["open"]), str(o["other"])]
    assert "Row D-3: hydraulics lead" in st


def test_ledger_rendered_with_changed_marks(fx, open_page):
    page, _, d = fx.build("inputs-g2.yaml")
    pg = open_page(page)
    pg.evaluate("() => window.__explorer.openSect('ledger')")
    rows = pg.eval_on_selector_all("#stage table.t tr", "e => e.slice(1).map(r => [...r.cells].map(c => c.textContent))")
    assert len(rows) == 3
    r2 = next(r for r in rows if r[0] == "D-2")
    assert "edit" in r2[2] and "RPA2Y3" in r2[3] and "PPA2B4" in r2[4]
    r3 = next(r for r in rows if r[0] == "D-3")
    assert "hydraulics lead" in r3[5] and "ISS-4" in r3[5]
    nav(pg, "trace", "RPA2Y3")
    assert "changed since approval: gate G1, row D-2" in text(pg, "#card")
    nav(pg, "trace", "RPB3Z4")
    assert "changed since approval" not in text(pg, "#card")


# ---------------------------------------------------------------- EE11: decision card
FIELDS = ["Question", "Criteria", "Options", "Choice", "Rationale", "Assumptions", "Consequences", "Confirmation",
          "Evidence", "Status", "Governs", "Realizes", "Holds while draft", "Decided by", "History", "Related decisions"]


def test_decision_cards(fx, open_page):
    write_all_answers(fx)
    page, _, d = fx.build()
    pg = open_page(page)
    for i in [k for k, v in d["items"].items() if v["kind"] == "decision"]:
        nav(pg, "decision", i)
        names = pg.eval_on_selector_all("#card .fld > span:first-child", "e => e.map(x => x.textContent)")
        assert all(f in names for f in FIELDS), (i, names)
        empty = pg.eval_on_selector_all("#card .fld", "e => e.filter(f => f.children[1].textContent.trim() === '').length")
        assert empty == 0
    nav(pg, "decision", "DCB3T4")
    rel = text(pg, "#card")
    assert "DCC4U5" in rel and "supersedes this one" in rel
    nav(pg, "decision", "DCC4U5")
    c = text(pg, "#card")
    assert "DCB3T4" in c and "superseded by this one" in c
    assert "Holds while draft" in c and "RPA2Y3" in c
    nav(pg, "decision", "DCA2S3")
    c = text(pg, "#card")
    assert "the project authority, by the answers below" in c and "2026-12-12 · gate G1, row D-13" in c
    assert "chosen" in c and "common practice of greenhouse controllers" in c


# ---------------------------------------------------------------- EE12: trace both ways, matrix
def chains(d):
    I = d["items"]
    down = defaultdict(list)
    for i, v in I.items():
        for p in v.get("derives-from") or []:
            down[p].append(i)
    real = defaultdict(list)
    step = defaultdict(list)
    for i, v in I.items():
        for r in v.get("realizes") or []:
            real[r].append(i)
    for f in d["flows"]:
        for s in f["steps"]:
            if s.get("item"):
                step[s["item"]].append(f["id"])

    def up(i, seen):
        if i in seen:
            return set()
        seen.add(i)
        out = set()
        for p in I[i].get("derives-from") or []:
            out |= {p} | up(p, seen)
        for s in I[i].get("sp") or []:
            if s.get("passage"):
                out.add(s["passage"])
        return out

    def dn(i, seen):
        if i in seen:
            return set()
        seen.add(i)
        out = set()
        for c in down[i]:
            out |= {c} | dn(c, seen)
        out |= set(I[i].get("allocated-to") or []) | set(real[i]) | set(step[i])
        return out
    return up, dn


def test_trace_both_ways(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    up, dn = chains(d)
    for i, v in d["items"].items():
        if v["kind"] != "requirement":
            continue
        nav(pg, "trace", i)
        got = pg.eval_on_selector_all("#card .chain", "cs => cs.map(c => [...c.querySelectorAll('a.id')].map(a => a.dataset.id))")
        assert set(got[0]) == up(i, set()), (i, "up")
        assert set(got[1]) == dn(i, set()), (i, "down")
        lks = pg.eval_on_selector_all("#card .chain .lk", "e => e.map(x => x.textContent)")
        assert all(lks), i
    nav(pg, "trace", "RPC4A5")
    assert "no parent, no source passage" in text(pg, "#card")
    nav(pg, "trace", "RQE7G8")
    assert "no child, element or realisation" in text(pg, "#card")
    nav(pg, "trace", "RPA2Y3")
    assert "rendered in the module specification" in text(pg, "#card") and "/behaviour/0" in text(pg, "#card")
    nav(pg, "trace", "matrix")
    reqs = [k for k, v in d["items"].items() if v["kind"] == "requirement" and v["lv"] == "system"]
    un = [r for r in reqs if not d["items"][r].get("allocated-to") and not d["items"][r].get("element")]
    assert f"{len(un)} of {len(reqs)} requirements not allocated" in text(pg, "#card")
    assert pg.eval_on_selector_all("#card .matrix td.x", "e => e.length") == \
        sum(len(d["items"][r].get("allocated-to") or []) for r in reqs)


# ---------------------------------------------------------------- EE13: modes, path of a direction, lists
def test_direction_path_and_allocation_lists(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    nav(pg, "alloc")
    un = text(pg, "#unalloc")
    reqs = [k for k, v in d["items"].items() if v["kind"] == "requirement"]
    exp_un = [r for r in reqs if not d["items"][r].get("allocated-to") and not d["items"][r].get("element")]
    assert pg.eval_on_selector_all("#unalloc .it", "e => e.length") == len(exp_un) and all(r in un for r in exp_un)
    pg.click('#dirs button[data-dir="0"]')
    pg.wait_for_timeout(30)
    dr = d["dirs"][0]
    on = set(pg.eval_on_selector_all("#svg .nd.onpath", "e => e.map(x => x.dataset.id)"))
    drawn = set(pg.eval_on_selector_all("#svg .nd", "e => e.map(x => x.dataset.id)"))
    assert on and on <= set(dr["elements"]) | {"SOI2A3"}
    assert on == {n for n in drawn if n in dr["elements"] or any(e in dr["elements"] for e in descendants(d, n))}
    for e in ("VDT2E3", "SHB8H9", "PSW6C7"):
        nav(pg, "alloc", e)
        got = set(pg.eval_on_selector_all("#areqs .it > .nm", "e => e.map(x => x.dataset.go)"))
        exp = {k for k, v in d["items"].items() if v["kind"] == "requirement" and e in (v.get("allocated-to") or [])}
        assert got == exp, e
    nav(pg, "alloc", "VDT2E3")
    assert "Instances:" in text(pg, "#apanel") and "VDN4F5" in text(pg, "#apanel")


def descendants(d, n):
    out, todo = [], [n]
    while todo:
        x = todo.pop()
        for k, v in d["items"].items():
            if v.get("parent") == x:
                out.append(k)
                todo.append(k)
    return out


# ---------------------------------------------------------------- EE14: N2 and ICD
def test_n2_cells_and_icd(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    nav(pg, "ifaces")
    I = d["items"]
    parent = {k: v.get("parent") for k, v in I.items()}

    def inside(x, c):
        while x:
            if x == c:
                return True
            x = parent.get(x)
        return c == "CONTEXT"

    def child_of(x, c):
        while x and parent.get(x) != c and not (c == "CONTEXT" and not parent.get(x)):
            x = parent.get(x)
        return x
    for c in d["views"]:
        pg.select_option("#n2c", c)
        pg.wait_for_timeout(20)
        got = set(pg.eval_on_selector_all("#n2t .ifc", "e => e.map(x => x.dataset.f)"))
        exp = set()
        for f, v in I.items():
            if v["kind"] != "interface":
                continue
            a, b = v["ends"]
            ia, ib = inside(a, c), inside(b, c)
            if (ia or ib) and not (ia and ib and child_of(a, c) == child_of(b, c)):
                exp.add(f)
        assert got == exp, c
        assert pg.eval_on_selector_all("#n2t td:not(.diag):not(.blank)", "e => e.filter(x => !x.querySelector('.ifc')).length") == 0
        assert "Direction:" in text(pg, ".card") and "not polarised" in text(pg, ".card")
        assert len(pg.eval_on_selector_all(".legend span", "e => e")) == 3
    for f, v in I.items():
        if v["kind"] != "interface":
            continue
        nav(pg, "ifaces", f)
        names = pg.eval_on_selector_all("#icd .fld > span:first-child", "e => e.map(x => x.textContent)")
        assert names[:8] == ["Ends", "Category", "Direction", "Interface requirements", "HSI", "Decisions that govern it",
                             "Steps of scenarios that cross it", "Open items"], f
    nav(pg, "ifaces", "IFR2N3")
    icd = text(pg, "#icd")
    assert "to be resolved" in icd and "RQD6F7" in icd and "class: full" in icd


# ---------------------------------------------------------------- EE15: scenarios
def test_scenarios_rendered(fx, open_page):
    page, _, d = fx.build()
    pg = open_page(page)
    for o in d["ops"]:
        nav(pg, "scen", o["id"])
        c = text(pg, "#card")
        assert d["items"][o["id"]]["lab"] in c
        for s in o["sets"]:
            assert s["name"] in c and all(m["id"] in c for m in s["members"])
        if not o["stated"]:
            assert "not stated by the source" in c
        for fid in o["flows"]:
            f = next(f for f in d["flows"] if f["id"] == fid)
            rows = pg.eval_on_selector_all(f'#card table.steps', "ts => ts.map(t => t.rows.length - 1)")
            assert len(f["steps"]) in rows
    nav(pg, "scen", "OSB3W4")
    c = text(pg, "#card")
    assert "until valve_drv.read_state = open; deadline Flush wait deadline PAR4R5; on expiry report a flush fault" in c
    assert "Off-nominal branches: step 2 (on expiry: report a flush fault to the operator console); step 3 (guard: the valve is open)" in c
    assert "calls the driver method open_valve of Valve driver VDT2E3" in c
    nav(pg, "scen", "OSA2V3")
    assert "Off-nominal branches: none in the model for this scenario" in text(pg, "#card")
    order = pg.eval_on_selector_all("#card table.steps tr td:nth-child(2) a.id", "e => e.map(x => x.dataset.id)")
    assert order == ["PSW6C7", "VDN4F5", "VDS6G7"]


def test_rulings_passed_to_the_level(fx, open_page):
    """EXP.R47: a ruling passed to the level, verbatim with its date, on the doubt whose items it bears on and on the
    item."""
    page, _, d = fx.build("inputs-g2.yaml")
    pg = open_page(page)
    x = next(x for x in d["gate"]["doubts"] if "PPA2B4" in x["changes"])
    pg.evaluate("(n) => window.__explorer.openDoubt(n)", x["n"])
    pe = text(pg, "#pe")
    assert "ruling passed to the level · gate G1, row D-2, 2026-12-10" in pe
    assert "“Change: allocate the open command to each valve driver instance, not to the type.”" in pe
    nav(pg, "trace", "RPA2Y3")
    assert "Passed to the level as a ruling of gate G1, row D-2, 2026-12-10" in text(pg, "#card")
