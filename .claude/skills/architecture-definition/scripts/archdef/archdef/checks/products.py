"""The checks of the generated work products, second table of AD §8 (ADA.R55), and the information cases.

Checks (a finding fails, unless an issue holds it): `empty-view`, `fact-stated-twice`, `specification-marks`,
`selection-coverage`, `doubt-form`, `ledger-coverage`, `approval-record`. A check whose input is not given returns None
(printed SKIP).

Information, counted and printed, never failed (ADA.R61): `same-question` (open issues on the same items that ask the
same question; parameters of one module with the same value and unit, AD §8 "Same question, same quantity"),
`changed-after-use` (a link to an item that changed after it was used, AD §10), the cases of AD §7 the trial counted
(a requirement on several elements, a decision governing several elements, an interface requirement also allocated to
a module, an operational scenario with no scenario of functions, a requirement at level pl or ps conditioned on a
state that no `modes` field names), the absence of the marks and of the instances section that "Specification marks"
reports while the `PLM` schema lacks them, and the status changes made on a stand-in's answers (ADA.R86).

Provenance: `trial/views_dupcheck.py` (numbers with units, parameter values, register attributes restated; the
Markdown sentences) for `fact-stated-twice`, extended to the text of the model items as AD §8 states; `trial/
arch_rules.py` `info_cases`, changed to `allocated-to` and `governs`; the other checks new.
"""
import re

from archdef.common import blank, collapse, item_hash
from archdef.checks.rules import load_register_list
from archdef.generate.views import MARK, VIEWS, view_is_empty

UNITS = r"(?:ns|ps|us|µs|ms|s|Hz|kHz|MHz|GHz|bits?|bytes?|B|kB|MB|GB|LUTs?|FFs?|DSPs?|BRAMs?|%|dB|V|mV|A|mA|W|mW|samples?|cycles?|LSB|steps?)"
NUM_UNIT = re.compile(rf"(?<![\w.])(\d+(?:\.\d+)?)\s?-?({UNITS})(?![\w])")
NUM = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])")
HEX = re.compile(r"\b0x[0-9a-fA-F]+\b")
CUT = re.compile(r"(…|\.\.\.)\s*$")
WHILE_RE = re.compile(r"^\s*while\b", re.I)


# ---------------------------------------------------------------------------------------------- Empty view

def check_empty_view(inp):
    if inp.views_dir is None:
        return None
    out = []
    for fname, _, _ in VIEWS:
        f = inp.views_dir / fname
        if not f.is_file():
            out.append((None, f"{fname}: view not written"))
        elif view_is_empty(f.read_text(encoding="utf-8")):
            out.append((None, f"{fname}: the view has no content for the thread"))
    return out


# ---------------------------------------------------------------------------------------------- Fact stated twice

def _unit_eq(a, b):
    return a.rstrip("s").lower() == b.rstrip("s").lower()


def held_facts(inp):
    """(parameters: [(id, value, unit, name)], registers: [(name, size, offset, ref)])."""
    m = inp.model
    params = []
    for p in m.of_kind("parameter"):
        for v in (p.get("value") or {}).values():
            params.append((p.get("id"), str(v), p.get("unit") or "", str(p.get("text") or "")))
    regs, cache = [], {}
    if inp.regs_root is not None:
        files = {r.partition("#")[0] for i in m.tree.items
                 for r in ([i.get("register_list")] if i.get("register_list") else [])
                 + [x for mt in i.get("methods") or [] if isinstance(mt, dict) for x in mt.get("registers") or []]
                 + list((i.get("hsi") or {}).get("registers") or [])}
        for f in sorted(files):
            d = load_register_list(inp.regs_root, f, cache) or {}
            blk = d.get("block") or {}
            for r in blk.get("registers") or []:
                o = r.get("options") or {}
                regs.append((r.get("name"), o.get("size"), o.get("addressOffset"), f"{f}#{blk.get('name')}.{r.get('name')}"))
                regs.append((f"{blk.get('name')}.{r.get('name')}", o.get("size"), o.get("addressOffset"),
                             f"{f}#{blk.get('name')}.{r.get('name')}"))
    return params, regs


def restated(text, uses, params, regs):
    """The facts a sentence restates: [description]."""
    hits = []
    for mt in NUM_UNIT.finditer(text):
        for pid, v, u, name in params:
            if u and mt.group(1) == v and _unit_eq(mt.group(2), u):
                hits.append(f"the value {v} {u} of {pid}")
    nums = set(NUM.findall(text))
    for pid, v, u, name in params:
        if pid in uses and v in nums:
            hits.append(f"the value {v} of the parameter {pid} it uses")
    for name, size, off, ref in regs:
        if re.search(rf"(?<![\w.]){re.escape(name)}(?![\w.])", text):
            if size is not None and re.search(rf"(?<![\w.]){size}\s?-?bits?\b", text):
                hits.append(f"the width of {ref}")
            if off is not None and any(int(h, 16) == off for h in HEX.findall(text)):
                hits.append(f"the offset of {ref}")
    return sorted(set(hits))


def check_fact_stated_twice(inp):
    params, regs = held_facts(inp)
    out = []
    for it in inp.model.own():
        hits = restated(str(it.get("text") or ""), set(it.get("uses") or []), params, regs)
        if hits:
            out.append((it.get("id"), f"{it.get('id')}: its text restates {', '.join(hits)}"))
    for d in inp.hand_dirs:
        for f in sorted(d.rglob("*.md")):
            text = f.read_text(encoding="utf-8")
            if MARK in text[:200]:
                continue
            for n, line in enumerate(text.splitlines(), 1):
                hits = restated(line, set(), params, regs)
                if hits:
                    out.append((None, f"{f.name}:{n}: restates {', '.join(hits)}"))
    return out


# ---------------------------------------------------------------------------------------------- Specification marks

def _end_shape(t, eid):
    """The ports of an instance element's interface ends and its clocks, in a comparable form."""
    shape = []
    for i in t.interfaces():
        if eid not in (i.get("ends") or []):
            continue
        p = (i.get("ports") or {}).get(eid) or {}
        sig = tuple(sorted((s.get("name"), s.get("direction"), s.get("width"), s.get("format"))
                           for s in p.get("signals") or [] if isinstance(s, dict)))
        shape.append((p.get("name"), p.get("protocol"), p.get("direction"), sig))
    clocks = tuple(sorted((u.get("domain"), u.get("reset")) for u in (t.by.get(eid) or {}).get("clocks") or []
                          if isinstance(u, dict)))
    return tuple(sorted(shape, key=str)), clocks


def check_specification_marks(inp):
    if not inp.specs:
        return None
    m, t, out = inp.model, inp.model.tree, []
    open_on = {x for i in m.open_issues() for x in i.get("concerns") or []}
    has_instances = bool(inp.plm_schema and "instances" in (inp.plm_schema.get("properties") or {}))
    for name, spec, trace in inp.specs:
        trace = trace or {}
        mod = trace.get("module")
        ids = trace.get("ids") or {}
        for p in spec.get("parameters") or []:
            it = m.by.get(ids.get(p.get("id")))
            if it is not None and it.get("range") and not p.get("range"):
                out.append((mod, f"{name}: parameter {p.get('name')} ({it.get('id')}) rendered without its range"))
        rendered = set()
        for sec in ("requirements", "control", "interfaces"):
            for r in spec.get(sec) or []:
                rendered.add(ids.get(r.get("id")))
        for rid in sorted(x for x in rendered if x):
            it = m.by.get(rid) or {}
            if it.get("kind") != "requirement":
                continue
            if it.get("basis") == "placed":
                out.append((mod, f"{name}: renders {rid}, a requirement of basis placed"))
            elif rid in open_on and not m.reaches_system(rid):
                out.append((mod, f"{name}: renders {rid}, which reaches no system item and is held by an open issue"))
        typ = t.by.get(mod)
        insts = t.instances_of(mod) if typ else []
        if insts and not has_instances:
            shapes = {e.get("id"): _end_shape(t, e.get("id")) for e in insts}
            if len(set(shapes.values())) > 1:
                out.append((mod, f"{name}: the instance elements {sorted(shapes)} differ in their interfaces, port "
                                 "signals or clocks, and the instances section is left out"))
    return out


def info_specification_marks(inp):
    if not inp.specs:
        return []
    m, t, out = inp.model, inp.model.tree, []
    has_instances = bool(inp.plm_schema and "instances" in (inp.plm_schema.get("properties") or {}))
    for name, spec, trace in inp.specs:
        trace = trace or {}
        ids = trace.get("ids") or {}
        for sec in ("requirements", "control"):
            for r in spec.get(sec) or []:
                it = m.by.get(ids.get(r.get("id"))) or {}
                if it.get("held"):
                    out.append(f"{name}: {it.get('id')} is held by {it['held']} and rendered without a mark (the PLM "
                               "schema holds no candidate mark)")
        if t.instances_of(trace.get("module")) and not has_instances:
            out.append(f"{name}: no instances section (the PLM schema holds none); the instances rendered in the "
                       "parameters and interfaces")
    return out


# ---------------------------------------------------------------------------------------------- coverage, doubts, approval

def check_selection_coverage(inp):
    if inp.pieces is None:
        return None
    out = []
    for p in inp.pieces.get("pieces") or []:
        if not isinstance(p, dict):
            continue
        w = f"piece {p.get('id')} ({p.get('anchor')})"
        oc = p.get("outcome")
        if not oc:
            out.append((None, f"{w}: no outcome"))
        elif oc == "placed":
            miss = [k for k in ("kind", "container", "level", "anchor", "items") if blank(p.get(k))]
            if miss:
                out.append(((p.get("items") or [None])[0], f"{w}: placed without {', '.join(miss)} (ADA.R34)"))
        elif oc in ("excluded", "referenced"):
            if blank(p.get("reason")):
                out.append((None, f"{w}: {oc} without its reason (ADA.R34)"))
        else:
            out.append((None, f"{w}: outcome '{oc}' is none of placed, excluded, referenced"))
    return out


def _strings_of(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings_of(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings_of(v)


def answered_gates(inp):
    """The gates whose answers are applied: an applied ledger names them (ADA.R84)."""
    return {str(a.get("gate")).lower() for a in inp.applied or [] if isinstance(a, dict) and a.get("gate")}


def check_doubt_form(inp):
    """AD §8 "Doubt form" (as amended by CA-14 of WI-033): the doubts file of a gate not yet answered; a doubt the gate
    marked lacking (ADA.R76) is reported as information (`info_doubts_lacking`), not failed, for its missing parts
    only: one that changes an item the last assembly does not hold still fails."""
    if not inp.doubts:
        return None
    done = answered_gates(inp)
    docs = [(n, doc) for n, doc in inp.doubts if str(doc.get("gate") or "").lower() not in done]
    return doubt_form_failures(inp, docs, skip_lacking=True)


def info_doubts_lacking(inp):
    done = answered_gates(inp)
    return [f"{name} doubt {d.get('number')}: marked lacking at the gate ({'; '.join(map(str, d['lacking']))})"
            for name, doc in inp.doubts or [] if str(doc.get("gate") or "").lower() not in done
            for d in doc.get("doubts") or [] if isinstance(d, dict) and not d.get("withdrawn") and d.get("lacking")]


def doubt_form_failures(inp, docs, skip_lacking=False):
    """The parts the Doubt form row asks of each doubt of `docs`; the gate marks a doubt lacking from these (ADA.R76)."""
    known = set(inp.model.by) | set(inp.model.tree.by)
    out = []
    for name, doc in docs:
        for d in doc.get("doubts") or []:
            if not isinstance(d, dict) or d.get("withdrawn"):
                continue
            w = f"{name} doubt {d.get('number')}"
            if skip_lacking and d.get("lacking"):       # the exemption covers the missing parts only (acceptance of WI-033)
                gone = [x for x in d.get("changes") or [] if x not in known]
                if gone:
                    out.append((None, f"{w}: changes {gone}, absent at the last assembly"))
                continue
            miss = [k for k in ("question", "recommendation", "reason") if blank(d.get(k))]
            opts = [o for o in d.get("options") or [] if isinstance(o, dict)]
            if len(opts) < 2:
                miss.append("two options")
            if miss:
                out.append((None, f"{w}: lacks {', '.join(miss)}"))
            cut = [s for s in _strings_of({k: d.get(k) for k in ("question", "options", "recommendation", "reason")})
                   if CUT.search(s)]
            if cut:
                out.append((None, f"{w}: a part cut short: '{cut[0][-60:]}'"))
            gone = [x for x in d.get("changes") or [] if x not in known]
            if gone:
                out.append((None, f"{w}: changes {gone}, absent at the last assembly"))
            edited = {e.get("option") for e in d.get("edits") or [] if isinstance(e, dict)}
            no_edit = [o.get("key") for o in opts if o.get("key") not in edited]
            if no_edit:
                out.append((None, f"{w}: option(s) {no_edit} without a prepared edit"))
    return out


def check_ledger_coverage(inp):
    if inp.statements is None:
        return None
    m = inp.model
    rows = [r for r in inp.statements.get("rows") or [] if isinstance(r, dict)]
    count = {}
    for r in rows:
        k = ("passage", r["passage"]) if r.get("passage") else ("ruling", r.get("ruling"))
        count[k] = count.get(k, 0) + 1
    out = []
    keys = [("passage", p.get("id")) for p in m.passages]
    keys += [("ruling", i.get("id")) for i in m.items if i.get("_syr") and i.get("kind") == "issue" and i.get("answer")]
    for k in keys:
        n = count.get(k, 0)
        if n != 1:
            out.append((None, f"{k[0]} {k[1]}: {'no outcome' if n == 0 else f'{n} outcomes'} in the design-statement ledger"))
    return out


def approvals(inp):
    """{item id: 'project-authority' or 'stand-in'} from the ledgers of applied answers."""
    out = {}
    for doc in inp.applied:
        by = (doc.get("approval") or {}).get("by")
        if by:
            for i in doc.get("approved") or []:
                if out.get(i) != "project-authority":
                    out[i] = by
    return out


def approved_items(inp):
    m = inp.model
    own = [i.get("id") for i in m.own() if i.get("status") == "approved"]
    tree = [i.get("id") for i in m.tree.items if i.get("id") in m.tree.added_ids and i.get("status") == "approved"]
    return own + tree


def check_approval_record(inp):
    if inp.applied is None:
        return None
    by = approvals(inp)
    return [(i, f"{i}: approved with no approval of the project authority in an answers file")
            for i in approved_items(inp) if i not in by]


def info_stand_in(inp):
    if inp.applied is None:
        return []
    by = approvals(inp)
    return [f"{i}: approved on a stand-in's approval row (evaluation mode)" for i in approved_items(inp)
            if by.get(i) == "stand-in"]


# ---------------------------------------------------------------------------------------------- information cases

def module_of_parameter(m, p):
    if p.get("instance"):
        return m.tree.type_of(p["instance"]).get("id") if m.tree.type_of(p["instance"]) else None
    mods = set()
    for r in m.items:
        if p.get("id") in (r.get("uses") or []):
            for t in r.get("allocated-to") or []:
                typ = m.tree.type_of(t)
                if typ is not None and m.tree.is_pl_module(typ):
                    mods.add(typ.get("id"))
    return sorted(mods)[0] if len(mods) == 1 else None


def info_same_question(inp):
    m, out, seen = inp.model, [], {}
    for i in m.open_issues():
        k = (tuple(sorted(i.get("concerns") or [])), collapse(str(i.get("text") or "")).lower().rstrip("?."))
        if k in seen:
            out.append(f"{i.get('id')} asks the question of {seen[k]} on the same items")
        else:
            seen[k] = i.get("id")
    qty = {}
    for p in m.of_kind("parameter"):
        mod = module_of_parameter(m, p)
        if mod is None:
            continue
        k = (mod, tuple(sorted((p.get("value") or {}).items())), p.get("unit"))
        if k in qty:
            out.append(f"{p.get('id')} has the value and unit of {qty[k]} in the module {mod}")
        else:
            qty[k] = p.get("id")
    return out


def info_changed_after_use(inp):
    m, out = inp.model, []
    for tid, h in sorted(inp.model.used.items()):
        it = m.by.get(tid)
        if it is None:
            out.append(f"{tid}: used, and no longer in the model")
            continue
        now = item_hash({k: v for k, v in it.items() if not k.startswith("_")})
        if now != h:
            users = sorted(i.get("id") for i in m.own() if any(tid in (i.get(ln) or []) for ln in
                                                               ("derives-from", "allocated-to", "realizes", "uses", "governs")))
            out.append(f"{tid}: changed after it was used by {users}")
    return out


def info_cases(inp):
    m, t = inp.model, inp.model.tree
    several = [r.get("id") for r in m.of_kind("requirement")
               if len([x for x in r.get("allocated-to") or [] if (t.by.get(x) or {}).get("kind") == "element"]) > 1]
    gov = [d.get("id") for d in m.of_kind("decision")
           if len([x for x in d.get("governs") or [] if (t.by.get(x) or {}).get("kind") == "element"]) > 1]
    iface = [r.get("id") for r in m.of_kind("requirement") if r.get("type") == "interface"
             and any((t.by.get(x) or {}).get("kind") == "interface" for x in r.get("allocated-to") or [])
             and any((t.by.get(x) or {}).get("kind") == "element" for x in r.get("allocated-to") or [])]
    derived = {x for s in m.of_kind("scenario") for x in s.get("derives-from") or []}
    ops = [c.get("id") for c in m.of_kind("context") if c.get("subtype") == "operational-scenario" and c.get("id") not in derived]
    named = {r for e in t.items for mc in e.get("modes") or [] if isinstance(mc, dict)
             for r in list(mc.get("derives-from") or []) + [x for tr in mc.get("transitions") or [] if isinstance(tr, dict)
                                                           for x in tr.get("derives-from") or []]}
    cond = [r.get("id") for r in m.of_kind("requirement") if (r.get("level") or "system") in ("pl", "ps")
            and (r.get("ears") or {}).get("pattern") == "state" and r.get("id") not in named]
    return {"requirement allocated to several elements": several, "decision governing several elements": gov,
            "interface requirement also allocated to a module": iface,
            "operational scenario without a scenario of functions": ops,
            "requirement conditioned on a state that no modes field names": cond}


PRODUCT_RULES = {
    "empty-view": check_empty_view, "fact-stated-twice": check_fact_stated_twice,
    "specification-marks": check_specification_marks, "selection-coverage": check_selection_coverage,
    "doubt-form": check_doubt_form, "ledger-coverage": check_ledger_coverage, "approval-record": check_approval_record,
}
