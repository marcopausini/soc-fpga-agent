"""The checks of the model (ADA.R55): the checks of the SYR graph extended to the kinds, fields and links of AD §7
(schema, vocabulary, link-kind, direction, dangling, cycle, quote, tree-ref) and every rule of the first table of AD §8.

Each rule is a function of the inputs (`Inputs` in `checks/run.py`) that returns findings, `(item, message)`: the item
is the identifier the finding is on (so that an issue may hold it, AD §8), or None. The rules of the generated work
products (second table of AD §8) are in `checks/products.py`.

Provenance: `trial/graph_check.py` (schema, vocabulary, links, cycle, quote, tree-ref) and `trial/arch_rules.py` (rules
2 to 28), changed to meet the specification (each difference in REUSE.md): allocation by the link `allocated-to` (P-1)
in place of the field `element`, with the leaves of a stated requirement and the two-target rule at level pl or ps;
`governs`; the HSI by class (P-2); `tree-form` also over the type and instance elements (`instance-of`, P-6 d), the
functions of a PS component (P-3) and the instance sets (the trial's rules `instances` and `module-instances` folded
into it, as AD §8 states); `derivation` also over the parameters this process writes; `step-call` also over the
functions of a PS component and the system form of a step; the new rules `hsi-coverage` (MF-58) and the decision
field `governs`; a quote anchor checked against its passage record; the WI-029 one-file format not read.
"""
import re
from pathlib import Path

from archdef.common import blank, collapse, load_yaml
from archdef.forms import ID_RE, schema_errors, vocab
from archdef.tree import level

CALL_RE = re.compile(r"^([A-Za-z0-9_]+)\.([a-z][a-z0-9_]*)$")
REG_NAME_RE = re.compile(r"^[A-Za-z0-9_]+\.[A-Z][A-Z0-9_]*(\.[A-Z][A-Z0-9_]*)?$")
RAW_ACCESS = {"write", "read", "write_reg", "read_reg", "reg_write", "reg_read", "poke", "peek", "wr", "rd", "set_reg",
              "get_reg"}
POINTER_GENERIC = ["§", "section", "chapter"]
EVIDENCE_REF = re.compile(r"\b(passage|item):\s*([A-Za-z0-9./-]+)")
TREE_KINDS = {"element", "external", "interface"}
ALL_KINDS = {"requirement", "parameter", "decision", "context", "issue", "scenario"}
LINKS = {  # link: (kinds it starts at, kinds it ends at) (AD §7; SYR §4.4)
    "derives-from": ({"requirement", "scenario", "parameter"}, {"context", "requirement", "decision", "parameter"}),
    "uses": ({"requirement", "decision"}, {"parameter"}),
    "realizes": ({"decision", "scenario"}, {"requirement"}),
    "concerns": ({"issue"}, ALL_KINDS | TREE_KINDS),
    "assumptions": ({"decision"}, {"issue"}),
    "supersedes": ({"decision"}, {"decision"}),
    "superseded_by": ({"decision"}, {"decision"}),
    "replaces": (ALL_KINDS, ALL_KINDS),
    "held": (ALL_KINDS, {"decision"}),
    "allocated-to": ({"requirement"}, {"element", "interface"}),
    "governs": ({"decision"}, ALL_KINDS | TREE_KINDS),
}
CYCLE_LINKS = ("derives-from", "uses", "realizes")
VOCAB_FIELDS = {"kind", "type", "status", "method", "role", "level"}


def pointer_re(documents=()):
    alt = "|".join(re.escape(x) for x in list(documents) + POINTER_GENERIC)
    return re.compile(rf"\bHome\s*:|\bsee\s+(the\s+)?({alt})", re.I)


def options(d):
    return [o for o in d.get("options") or [] if isinstance(o, dict)]


def decisions(m):
    return [d for d in m.items if d.get("kind") == "decision"]


def kind_of(inp, ref):
    it = inp.model.by.get(ref)
    if it is not None:
        return it.get("kind")
    t = inp.model.tree.by.get(ref)
    return t.get("kind") if t is not None else None


# ---------------------------------------------------------------------------------------------- SYR checks extended

def check_schema(inp):
    """Each file against its schema, as written. Enum errors of the SYR vocabularies are left to `vocabulary`; those of
    the fields of AD §7 (`basis`, the HSI class, ...) stay here."""
    out = []
    for name, doc, form in inp.files():
        items = doc.get("items") if isinstance(doc, dict) and isinstance(doc.get("items"), list) else []
        for path, val, msg in schema_errors(doc, form):
            if form in ("graph", "input") and val == "enum" and path and str(path[-1]) in VOCAB_FIELDS:
                continue
            item = None
            if form == "graph" and len(path) > 1 and path[0] == "items" and isinstance(path[1], int) \
                    and path[1] < len(items) and isinstance(items[path[1]], dict):
                item = items[path[1]].get("id")
            out.append((item, f"{Path(name).name}: {'/'.join(map(str, path)) or '(root)'}: {msg[:200]}"))
    return out


def check_vocabulary(inp):
    out = []

    def val(it, where, v, name):
        if v is not None and v not in vocab(name):
            out.append((it.get("id"), f"{it.get('id')} {where}: '{v}' is not in {name}"))

    for it in inp.model.items:
        val(it, "kind", it.get("kind"), "vocab-kind")
        val(it, "type", it.get("type"), "vocab-type")
        val(it, "status", it.get("status"), "vocab-status")
        val(it, "level", it.get("level"), "vocab-level")
        sub = {"decision": "vocab-subtype-decision", "context": "vocab-subtype-context", "issue": "vocab-subtype-issue"}
        if it.get("kind") in sub:
            val(it, "subtype", it.get("subtype"), sub[it["kind"]])
        if isinstance(it.get("verification"), dict):
            val(it, "verification", it["verification"].get("method"), "vocab-verification")
        for a in it.get("source") or []:
            if isinstance(a, dict):
                val(it, "anchor role", a.get("role"), "vocab-role")
    return out


def _links(m):
    for it in m.items:
        for ln in LINKS:
            for t in it.get(ln) or []:
                yield it, ln, t


def check_links(inp):
    """-> {link-kind, direction, dangling}."""
    m = inp.model
    kk, dr, dg = [], [], []
    for it, ln, t in _links(m):
        frm, to = LINKS[ln]
        a, b = it.get("kind"), kind_of(inp, t)
        w = it.get("id")
        if b is None:
            dg.append((w, f"{w} {ln} -> {t}: no such item"))
            continue
        if a in frm and b in to:
            tgt = m.by.get(t) or {}
            if a == "scenario" and ln == "derives-from" and tgt.get("subtype") != "operational-scenario":
                kk.append((w, f"{w} (scenario) derives-from {t} ({b}): a scenario derives from an operational scenario"))
            if ln == "assumptions" and tgt.get("subtype") != "assumption":
                kk.append((w, f"{w} assumptions {t} ({b}, subtype {tgt.get('subtype')}): an assumption is an issue of "
                              "subtype assumption"))
            continue
        if b in frm and a in to:
            dr.append((w, f"{w} ({a}) {ln} {t} ({b}): reversed; the link runs from {sorted(frm)} to {sorted(to)}"))
        else:
            kk.append((w, f"{w} ({a}) {ln} {t} ({b}): allowed from {sorted(frm)} to {sorted(to)}"))
    return {"link-kind": kk, "direction": dr, "dangling": dg}


def check_cycle(inp):
    every = inp.model.by
    adj = {i: [t for ln in CYCLE_LINKS for t in (it.get(ln) or []) if t in every] for i, it in every.items()}
    out, state = [], {}

    def visit(n, path):
        state[n] = 1
        for nxt in adj.get(n, []):
            if state.get(nxt) == 1:
                cyc = path[path.index(nxt):] if nxt in path else [nxt]
                out.append((n, "cycle: " + " -> ".join(cyc + [nxt])))
            elif nxt not in state:
                visit(nxt, path + [nxt])
        state[n] = 2

    for n in sorted(every, key=str):
        if n not in state:
            visit(n, [n])
    return out


def in_section(ps, section):
    return ps == section or ps.startswith(section + ".")


def check_quote(inp):
    """Every quote anchor's exact text lies in its passage record (`passage`), or in a record of its section."""
    m, out = inp.model, []
    for it in m.items:
        for a in it.get("source") or []:
            if not isinstance(a, dict) or "ref" in a:
                continue
            q = collapse(a.get("exact", ""))
            if a.get("passage"):
                p = m.passage_by.get(a["passage"])
                if p is None:
                    out.append((it.get("id"), f"{it.get('id')}: anchor names passage {a['passage']}, no record of the "
                                              "passage index"))
                elif q not in collapse(p.get("text", "")):
                    out.append((it.get("id"), f"{it.get('id')}: '{q[:60]}' is not in passage {a['passage']}"))
            elif not any(in_section(str(p.get("section")), str(a.get("section"))) and q in collapse(p.get("text", ""))
                         for p in m.passages):
                out.append((it.get("id"), f"{it.get('id')}: '{q[:60]}' not found at section {a.get('section')}"))
    return out


def check_tree_ref(inp):
    t = inp.model.tree
    return [(i.get("id"), f"{i.get('id')} element: '{i['element']}' is not in the product tree")
            for i in inp.model.items if i.get("element") and i["element"] not in t.by]


# ---------------------------------------------------------------------------------------------- AD §8 first table

def realized(m):
    return {t for i in m.items if i.get("kind") == "scenario" for t in i.get("realizes") or []}


def is_allocated(m, it, real):
    if it.get("allocated-to") or it.get("id") in real:
        return True
    kids = m.children(it.get("id")) if it.get("_syr") else []
    return bool(kids) and all(is_allocated(m, k, real) for k in kids)


def check_allocation(inp):
    m, t = inp.model, inp.model.tree
    real, out = realized(m), []
    for it in m.of_kind("requirement"):
        lv, w = it.get("level") or "system", it.get("id")
        if lv in ("pl", "ps") or (lv == "system" and m.allocation_declared):
            if not is_allocated(m, it, real):
                out.append((w, f"{w}: requirement at level {lv} with no allocated-to, realized by no scenario"))
        targets = it.get("allocated-to") or []
        if lv in ("pl", "ps") and len(targets) > 1:
            ifs = [x for x in targets if (t.by.get(x) or {}).get("kind") == "interface"]
            rest = [x for x in targets if x not in ifs]
            ok = (it.get("type") == "interface" and len(targets) == 2 and len(ifs) == 1
                  and rest[0] in (t.by[ifs[0]].get("ends") or []))
            if not ok:
                out.append((w, f"{w}: requirement at level {lv} allocated to {len(targets)} targets {targets}; one target, "
                               "or an interface requirement to its interface and one end of it"))
    return out


def check_interface_ends(inp):
    return [(i.get("id"), f"{i.get('id')}: interface with {len(i.get('ends') or [])} end(s), expected 2")
            for i in inp.model.tree.interfaces() if len(i.get("ends") or []) != 2]


def check_hsi(inp):
    t, out = inp.model.tree, []
    for i in t.interfaces():
        if not t.is_ps_pl(i):
            continue
        w, h = i.get("id"), i.get("hsi")
        if not isinstance(h, dict) or not h.get("class"):
            out.append((w, f"{w}: PS-PL interface without its HSI class"))
            continue
        c = h["class"]
        if c == "full":
            miss = [k for k in ("blocks", "apply", "timing") if blank(h.get(k))]
            if level(i) == "pl" and blank(h.get("registers")):
                miss.append("registers by reference (level pl)")
        elif c == "reference":
            miss = ["ext-ref"] if blank(h.get("ext-ref")) else []
        else:
            miss = ["reason"] if blank(h.get("reason")) else []
        if miss:
            out.append((w, f"{w}: HSI of class {c} without {', '.join(miss)}"))
    return out


def instance_ref(t, module, ref):
    """None when `ref` names an instance element `instance-of` the module named `module`; else the failure."""
    typ = t.get(module)
    e = t.get(ref)
    if typ is None or not t.is_pl_module(typ):
        return f"'{module}' is not a PL module"
    if e is None or e.get("kind") != "element":
        return f"'{ref}' is no element of the product tree"
    if e.get("instance-of") != typ.get("id"):
        return f"'{ref}' is not instance-of the module '{module}'"
    return None


def check_tree_form(inp):
    m, t = inp.model, inp.model.tree
    allowed = {"system": {"system"}, "pl": {"system", "pl"}, "ps": {"system", "ps"}}
    out, keys, inst_names = [], {}, {}
    for i in t.items:
        w, lv = i.get("id"), level(i)
        p = t.by.get(i.get("parent"))
        if p is not None and level(p) not in allowed.get(lv, set()):
            out.append((w, f"{w}: level {lv} under parent {p.get('id')} at level {level(p)}"))
        if i.get("kind") == "external" and lv != "system":
            out.append((w, f"{w}: external system at level {lv}"))
        if i.get("kind") == "element" and lv in ("pl", "ps") and i.get("origin") == "developed" and not i.get("owner"):
            out.append((w, f"{w}: developed element at level {lv} without owner"))
        if i.get("methods") and not (i.get("kind") == "element" and lv == "pl" and not i.get("instance-of")):
            out.append((w, f"{w}: driver methods under an item that is not a PL module (or is an instance element)"))
        if i.get("functions") and not t.is_ps_component(i):
            out.append((w, f"{w}: functions under an item that is no PS component"))
        for fld in ("methods", "functions"):
            names = [x.get("name") for x in i.get(fld) or [] if isinstance(x, dict)]
            for n in sorted({n for n in names if names.count(n) > 1}, key=str):
                out.append((w, f"{w}: {fld[:-1]} {n} declared twice"))
        if i.get("key"):
            if i["key"] in keys:
                out.append((w, f"{w}: key {i['key']} also used by {keys[i['key']]}"))
            keys[i["key"]] = w
        if i.get("instance-of"):
            typ = t.by.get(i["instance-of"])
            if lv != "pl":
                out.append((w, f"{w}: instance-of from an element at level {lv}, not pl"))
            if not t.is_pl_module(typ):
                out.append((w, f"{w}: instance-of {i['instance-of']}, which is no PL module"))
            nm = (i["instance-of"], i.get("name"))
            if nm in inst_names:
                out.append((w, f"{w}: instance name '{i.get('name')}' also used by {inst_names[nm]} of the same module"))
            inst_names[nm] = w
        if i.get("kind") == "interface":
            for e in i.get("ends") or []:
                if t.by.get(e) is not None and t.instances_of(e):
                    out.append((w, f"{w}: end {e} is a type element that has instance elements; the instance elements "
                                   "end interfaces"))
    for it in m.items:
        w = it.get("id")
        for s in it.get("instances") or []:
            if not isinstance(s, dict):
                out.append((w, f"{w}: an instance set is not a mapping {{name, elements}}"))
                continue
            if not isinstance(s.get("elements") or {}, dict):
                out.append((w, f"{w} instance set {s.get('name')}: elements is not a mapping from module to instance "
                               "element"))
                continue
            for mod, ref in (s.get("elements") or {}).items():
                e = instance_ref(t, mod, ref)
                if e:
                    out.append((w, f"{w} instance set {s.get('name')}: {e}"))
        if it.get("instance") and not (t.by.get(it["instance"]) or {}).get("instance-of"):
            out.append((w, f"{w}: instance {it['instance']} is no instance element"))
        for st in it.get("steps") or []:
            if isinstance(st, dict) and st.get("instance"):
                mm = CALL_RE.match(str(st.get("call") or ""))
                e = instance_ref(t, mm.group(1), st["instance"]) if mm else "a step without a method call"
                if e:
                    out.append((w, f"{w} step {st.get('id') or ''}: instance: {e}"))
    return out


def check_derivation(inp):
    out = []
    for i in inp.model.items:
        w, lv = i.get("id"), i.get("level") or "system"
        if lv in ("pl", "ps") and i.get("kind") in ("requirement", "scenario") and not i.get("derives-from"):
            out.append((w, f"{w}: {i.get('kind')} at level {lv} without derives-from"))
        if i.get("kind") == "parameter" and not i.get("_syr") and not i.get("derives-from") \
                and not any(isinstance(a, dict) and "ref" not in a for a in i.get("source") or []):
            out.append((w, f"{w}: parameter with neither a source anchor nor derives-from"))
    return out


def check_decision_options(inp):
    return [(d.get("id"), f"{d.get('id')}: {len(options(d))} option(s); a decision needs at least two")
            for d in decisions(inp.model) if len(options(d)) < 2]


def check_project_wide_options(inp):
    return [(d.get("id"), f"{d.get('id')}: project-wide decision with {len(options(d))} options; at least three")
            for d in decisions(inp.model) if d.get("project_wide") and 2 <= len(options(d)) < 3]


def check_decision_consequences(inp):
    out = []
    for d in decisions(inp.model):
        miss = [k for k in ("consequences", "confirmation") if blank(d.get(k))]
        if miss:
            out.append((d.get("id"), f"{d.get('id')}: empty {' and '.join(miss)}"))
    return out


def check_decision_fields(inp):
    out = []
    for d in decisions(inp.model):
        w = d.get("id")
        miss = [k for k in ("question", "criteria", "choice", "rationale", "summary", "governs") if blank(d.get(k))]
        if miss:
            out.append((w, f"{w}: no {', '.join(miss)}"))
        crit = d.get("criteria") or []
        for o in options(d):
            ev = o.get("evaluation") or {}
            if blank(ev):
                out.append((w, f"{w}: option '{o.get('name')}' without its evaluation against the criteria"))
            elif crit and set(crit) - set(ev):
                out.append((w, f"{w}: option '{o.get('name')}' not evaluated against {sorted(set(crit) - set(ev))}"))
            if blank(o.get("evidence")):
                out.append((w, f"{w}: option '{o.get('name')}' without an evidence anchor"))
        if options(d) and not any(o.get("chosen") for o in options(d)):
            out.append((w, f"{w}: no option marked chosen"))
    return out


def check_one_choice(inp):
    out = []
    for d in decisions(inp.model):
        ch, n = d.get("choice"), sum(1 for o in options(d) if o.get("chosen"))
        if isinstance(ch, list) and len(ch) > 1:
            out.append((d.get("id"), f"{d.get('id')}: {len(ch)} choices in one decision item"))
        elif n > 1:
            out.append((d.get("id"), f"{d.get('id')}: {n} options marked chosen"))
    return out


def check_pointer_choice(inp):
    rx, out = pointer_re(inp.pointer_documents), []
    for d in decisions(inp.model):
        ch = d.get("choice")
        for c in (ch if isinstance(ch, list) else [ch]):
            if isinstance(c, str) and rx.search(c):
                out.append((d.get("id"), f"{d.get('id')}: pointer text in the choice: '{c[:60]}'"))
    return out


def check_evidence(inp):
    """A passage reference is checked against the passage index where the model holds one; checked alone on graph
    files without the input form (no passage index), the passage references are not judged, as `quote` is not."""
    m, out = inp.model, []
    known = set(m.by) | set(m.tree.by)
    for d in decisions(m):
        for o in options(d):
            for kind, ref in EVIDENCE_REF.findall(str(o.get("evidence") or "")):
                ref = ref.rstrip(".,;")
                if (kind == "passage" and m.passages and ref not in m.passage_by) or (kind == "item" and ref not in known):
                    out.append((d.get("id"), f"{d.get('id')}: option '{o.get('name')}' evidence {kind}:{ref} names no "
                                             f"{'passage record' if kind == 'passage' else 'item'}"))
    return out


def check_supersession(inp):
    every, out = inp.model.by, []
    for i in inp.model.items:
        w = i.get("id")
        for t in i.get("supersedes") or []:
            if t in every and w not in (every[t].get("superseded_by") or []):
                out.append((w, f"{w} supersedes {t}, but {t} is not superseded_by {w}"))
        for t in i.get("superseded_by") or []:
            if t in every and w not in (every[t].get("supersedes") or []):
                out.append((w, f"{w} is superseded_by {t}, but {t} does not supersede {w}"))
    return out


def check_draft_cite(inp):
    every, out = inp.model.by, []
    for i in inp.model.items:
        for t in i.get("derives-from") or []:
            d = every.get(t)
            if d and d.get("kind") == "decision" and d.get("status") == "draft" and t not in (i.get("held") or []):
                out.append((i.get("id"), f"{i.get('id')}: cites draft decision {t} and is not marked held by it"))
    return out


def is_register(s):
    if not isinstance(s, str):
        return False
    if "#" in s or re.search(r"\.ya?ml\b", s) or REG_NAME_RE.match(s):
        return True
    mm = CALL_RE.match(s)
    return bool(mm and mm.group(2) in RAW_ACCESS)


def _steps(m):
    for s in m.items:
        if s.get("kind") == "scenario":
            for n, st in enumerate(s.get("steps") or [], 1):
                if isinstance(st, dict):
                    yield s, n, st


def _where(s, n, st):
    return f"{s.get('id')} step {n}" + (f" ({st['id']})" if st.get("id") else "")


STEP_ITEM_KINDS = ("requirement", "decision")


def check_step_call(inp):
    m, t, out = inp.model, inp.model.tree, []
    for s in m.items:
        if s.get("kind") != "scenario":
            continue
        w0, sys_level = s.get("id"), (s.get("level") or "system") == "system"
        scope = set()
        for x in s.get("scope") or []:
            e = t.get(x)
            if e is None or e.get("kind") not in ("element", "external"):
                out.append((w0, f"{w0}: scope names '{x}', not an element of the product tree"))
            else:
                scope.add(e.get("id"))
        earlier = set()
        for n, st in enumerate(s.get("steps") or [], 1):
            if not isinstance(st, dict):
                continue
            w = _where(s, n, st)

            def target(c, read=False):
                mm = CALL_RE.match(c)
                if not mm:
                    return f"'{c}' is neither <module>.<method>, <component>.<function> nor the id of a flow"
                e = t.get(mm.group(1))
                if e is None or e.get("kind") != "element":
                    return f"'{mm.group(1)}' is no module or component of the product tree"
                typ = t.type_of(e.get("id"))
                if typ.get("id") not in scope and e.get("id") not in scope:
                    return f"'{mm.group(1)}' is not in the scope of {w0}"
                if t.is_ps_component(typ):
                    f = t.function(typ, mm.group(2))
                    if f is None:
                        return f"function '{mm.group(2)}' is not declared under the component '{mm.group(1)}'"
                else:
                    f = t.method(typ, mm.group(2))
                    if f is None:
                        return f"method '{mm.group(2)}' is not declared under the module '{mm.group(1)}'"
                if read and not f.get("returns"):
                    return f"'{c}' is not a read method (no returns)"
                return None

            if sys_level:
                out += [(w0, x) for x in system_step(s, w, st, scope, inp)]
                continue
            c = st.get("call")
            if isinstance(c, str) and not is_register(c):
                if ID_RE.match(c):
                    if c not in m.by:
                        out.append((w0, f"{w}: calls flow {c}, no such item"))
                    elif m.by[c].get("kind") != "scenario":
                        out.append((w0, f"{w}: calls {c}, a {m.by[c].get('kind')}, not a flow"))
                else:
                    e = target(c)
                    if e:
                        out.append((w0, f"{w}: {e}"))
            r = (st.get("predicate") or {}).get("read")
            if isinstance(r, str) and not is_register(r):
                e = target(r, read=True)
                if e:
                    out.append((w0, f"{w}: predicate: {e}"))
            for k, v in (st.get("args") or {}).items():
                if is_register(v):
                    continue
                if ID_RE.match(str(v)):
                    if v not in m.by:
                        out.append((w0, f"{w}: argument {k} names {v}, no such item"))
                elif str(v).startswith("@"):
                    if v[1:] not in earlier:
                        out.append((w0, f"{w}: argument {k} names {v}, no earlier step"))
                else:
                    out.append((w0, f"{w}: argument {k} is '{v}', not a reference"))
            if st.get("id"):
                earlier.add(st["id"])
    return out


def system_step(s, w, st, scope, inp):
    """A step at level system: its participant, the item it performs, the interface it crosses; no method call."""
    m, t, out = inp.model, inp.model.tree, []
    if st.get("call") or st.get("predicate"):
        out.append(f"{w}: a step at level system calls a driver method or waits; it names its participant and item")
        return out
    e = t.get(st.get("element"))
    if e is None or e.get("kind") not in ("element", "external"):
        out.append(f"{w}: participant '{st.get('element')}' is not an element or external system of the product tree")
    elif e.get("id") not in scope:
        out.append(f"{w}: participant '{st.get('element')}' is not in the scope of {s.get('id')}")
    it = m.by.get(st.get("item"))
    if it is None or not (it.get("kind") in STEP_ITEM_KINDS or (it.get("kind") == "issue" and it.get("subtype") == "gap"
                                                               and it.get("request"))):
        out.append(f"{w}: item {st.get('item')} is no requirement, child, decision or open request")
    v = st.get("via")
    if v:
        i = t.by.get(v)
        if (i or {}).get("kind") != "interface":
            out.append(f"{w}: via {v} is not an interface of the product tree")
        elif e is not None and e.get("id") not in (i.get("ends") or []):
            out.append(f"{w}: via {v}, an interface without the participant at one end")
    return out


def check_step_register(inp):
    out = []
    for s, n, st in _steps(inp.model):
        named = [st.get("call"), (st.get("predicate") or {}).get("read")] + list((st.get("args") or {}).values())
        regs = [x for x in named if is_register(x)]
        if regs:
            out.append((s.get("id"), f"{_where(s, n, st)}: names a register access '{regs[0]}'"))
    return out


def check_wait(inp):
    every, out = inp.model.by, []
    for s, n, st in _steps(inp.model):
        if "predicate" not in st:
            continue
        miss = [k for k in ("deadline", "on_expiry") if blank(st.get(k))]
        if miss:
            out.append((s.get("id"), f"{_where(s, n, st)}: wait without {' and '.join(miss)}"))
        dl = st.get("deadline")
        if isinstance(dl, str) and dl and (every.get(dl) or {}).get("kind") != "parameter":
            out.append((s.get("id"), f"{_where(s, n, st)}: deadline {dl} is no parameter"))
    return out


def check_method(inp):
    m, t, out = inp.model, inp.model.tree, []
    known = set(m.by)
    for i in t.items:
        groups = [("method", i.get("methods") or [])]
        if t.is_ps_component(i) and i.get("origin") == "developed":
            groups.append(("function", i.get("functions") or []))
        for what, xs in groups:
            for x in xs:
                if not isinstance(x, dict):
                    continue
                w = f"{i.get('id')}.{x.get('name')}"
                if not x.get("derives-from"):
                    out.append((i.get("id"), f"{w}: {what} traced to no item (derives-from)"))
                for r in x.get("derives-from") or []:
                    if r not in known:
                        out.append((i.get("id"), f"{w}: {what} derives-from {r}, no such item"))
    return out


def hsi_module(t, i):
    """The PL module an HSI's registers belong to: the PL end of the interface, its type element where it is an
    instance element."""
    for e in i.get("ends") or []:
        if t.side(e) == "pl" and (t.by.get(e) or {}).get("kind") == "element":
            return t.type_of(e)
    return None


def broken_instance(t, i):
    """True where an end of the interface is an instance element whose `instance-of` names no PL module: `tree-form`
    reports the link, and the coverage of its registers is not judged against an element that is no module."""
    return any((t.by.get(e) or {}).get("instance-of") and not t.is_pl_module(t.type_of(e)) for e in i.get("ends") or [])


def check_hsi_coverage(inp):
    m, t, out = inp.model, inp.model.tree, []
    for i in t.interfaces():
        h = i.get("hsi") or {}
        if h.get("class") != "full" or not t.is_ps_pl(i) or broken_instance(t, i):
            continue
        mod = hsi_module(t, i)
        used = [r for x in (mod or {}).get("methods") or [] if isinstance(x, dict) for r in x.get("registers") or []]
        excl = {x.get("register"): x for x in h.get("exclusions") or [] if isinstance(x, dict)}
        for r in h.get("registers") or []:
            if any(u == r or u.startswith(r + ".") for u in used):
                continue
            x = excl.get(r)
            if x and not blank(x.get("reason")) and (m.by.get(x.get("by")) or {}).get("kind") in ("decision", "issue"):
                continue
            out.append((i.get("id"), f"{i.get('id')}: register {r} is read or written by no driver method of "
                                     f"{(mod or {}).get('id')} and no exclusion with its reason states why"))
    return out


def regrefs(t):
    for i in t.items:
        for x in i.get("methods") or []:
            for r in (x.get("registers") or []) if isinstance(x, dict) else []:
                yield i.get("id"), f"{i.get('id')}.{x.get('name')}", r
        h = i.get("hsi") or {}
        for r in h.get("registers") or []:
            yield i.get("id"), f"{i.get('id')} hsi", r
        for x in h.get("exclusions") or []:
            if isinstance(x, dict) and x.get("register"):
                yield i.get("id"), f"{i.get('id')} hsi exclusion", x["register"]


def load_register_list(root, path, cache):
    f = Path(root) / path
    if f not in cache:
        cache[f] = load_yaml(f) if f.is_file() else None
    return cache[f]


def resolve_register(root, ref, cache):
    """-> (register dict, field dict or None) or a failure text."""
    path, _, name = str(ref).partition("#")
    parts = name.split(".")
    d = load_register_list(root, path, cache)
    if d is None:
        return f"register list {path} not found"
    blk = (d or {}).get("block") or {}
    if len(parts) < 2 or blk.get("name") != parts[0]:
        return f"'{ref}': block {parts[0]} is not the block of {path}"
    reg = next((r for r in blk.get("registers") or [] if r.get("name") == parts[1]), None)
    if reg is None:
        return f"'{ref}': no register {parts[1]} in block {parts[0]}"
    fld = None
    if len(parts) > 2:
        fld = next((x for x in reg.get("fields") or [] if x.get("name") == parts[2]), None)
        if fld is None:
            return f"'{ref}': no field {parts[2]} in register {parts[1]}"
    return reg, fld


def check_regref(inp):
    if inp.regs_root is None:
        return None
    cache, out = {}, []
    for iid, w, ref in regrefs(inp.model.tree):
        r = resolve_register(inp.regs_root, ref, cache)
        if isinstance(r, str):
            out.append((iid, f"{w}: {r}"))
    return out


SPEC_ID_RE = re.compile(r"^m[0-9a-f]{6}$")


def spec_units(spec):
    for k, v in (spec or {}).items():
        if k == "format":
            continue
        if isinstance(v, list):
            for n, e in enumerate(v):
                yield f"/{k}/{n}", e
        else:
            yield f"/{k}", v


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def check_spec_trace(inp):
    if not inp.specs:
        return None
    known = set(inp.model.by) | set(inp.model.tree.by)
    out = []
    for name, spec, trace in inp.specs:
        fields, ids = (trace or {}).get("fields") or {}, (trace or {}).get("ids") or {}
        mod = (trace or {}).get("module")
        units = []
        for ptr, v in spec_units(spec):
            units.append(ptr)
            t = fields.get(ptr)
            if not t:
                out.append((mod, f"{name} {ptr}: no trace to an item of the model"))
            elif [x for x in t if x not in known]:
                out.append((mod, f"{name} {ptr}: traced to {[x for x in t if x not in known]}, not items of the model"))
        for ptr in fields:
            if ptr not in units:
                out.append((mod, f"{name}: trace entry {ptr}: no such field"))
        for s in sorted({s for s in _strings(spec) if SPEC_ID_RE.match(s)}):
            if s not in ids:
                out.append((mod, f"{name}: identifier {s} mapped to no item in the trace file"))
            elif str(ids[s]).split("/")[0] not in known:
                # an identifier names an item, or a field of one (`<item>/<field>`, `<interface>/<end>`)
                out.append((mod, f"{name}: identifier {s} mapped to {ids[s]}, no item of the model"))
    return out


def check_spec_schema(inp):
    if not inp.specs or inp.plm_schema is None:
        return None
    out = []
    for name, spec, trace in inp.specs:
        for path, _, msg in schema_errors(spec, inp.plm_schema):
            out.append(((trace or {}).get("module"), f"{name} {'/'.join(map(str, path)) or '(root)'}: {msg[:160]}"))
    return out


# ---- clocks, resets, crossings, modes, budgets

class Clocks:
    """The clock domains and resets of the model: a clock is a parameter or a product-tree item carrying `clock`; a reset
    is declared under the element that generates it and named <key or id>.<name>."""

    def __init__(self, m):
        self.clocks = {i.get("id"): i for i in m.items if i.get("kind") == "parameter" and isinstance(i.get("clock"), dict)}
        self.clocks.update({i.get("id"): i for i in m.tree.items if isinstance(i.get("clock"), dict)})
        self.resets = {}
        for e in m.tree.items:
            for r in e.get("resets") or []:
                if isinstance(r, dict):
                    for k in {e.get("id"), e.get("key")} - {None}:
                        self.resets[f"{k}.{r.get('name')}"] = (e, r)

    def name(self, cid):
        return ((self.clocks.get(cid) or {}).get("clock") or {}).get("name") or cid

    def synchronous(self, a, b):
        sa = (self.clocks.get(a) or {}).get("clock") or {}
        sb = (self.clocks.get(b) or {}).get("clock") or {}
        return a == b or b in (sa.get("synchronous_with") or []) or a in (sb.get("synchronous_with") or [])


def check_clock_ref(inp):
    m = inp.model
    ck, out, every, tids = Clocks(m), [], m.by, set(m.tree.by)

    def dom(iid, where, d):
        if d is not None and d not in ck.clocks:
            out.append((iid, f"{where}: domain {d} is no clock (a parameter or a product-tree item carrying `clock`)"))

    def refs(iid, where, ids):
        for t in ids or []:
            if t not in every:
                out.append((iid, f"{where}: derives-from {t}, no such item"))

    for cid, c in ck.clocks.items():
        cl = c["clock"]
        for s in cl.get("synchronous_with") or []:
            dom(cid, f"{cid} clock synchronous_with", s)
        if cl.get("source") and cl["source"] not in tids:
            out.append((cid, f"{cid} clock: source {cl['source']} is no item of the product tree"))
        if "frequency" in cl and (every.get(cl["frequency"]) or {}).get("kind") != "parameter":
            out.append((cid, f"{cid} clock: frequency {cl['frequency']} is no parameter"))
    for e in m.tree.items:
        eid = e.get("id")
        for n, u in enumerate(e.get("clocks") or []):
            if not isinstance(u, dict):
                continue
            w = f"{eid} clocks[{n}]"
            dom(eid, w, u.get("domain"))
            if u.get("reset") and u["reset"] not in ck.resets:
                out.append((eid, f"{w}: reset {u['reset']} is declared under no element"))
            refs(eid, w, u.get("derives-from"))
        for r in e.get("resets") or []:
            if not isinstance(r, dict):
                continue
            w = f"{eid} reset {r.get('name')}"
            dom(eid, w, r.get("domain"))
            if r.get("from") and r["from"] not in ck.resets:
                out.append((eid, f"{w}: from {r['from']} is declared under no element"))
            refs(eid, w, r.get("derives-from"))
        for n, x in enumerate(e.get("crossings") or []):
            for d in (x.get("between") or []) if isinstance(x, dict) else []:
                dom(eid, f"{eid} crossings[{n}]", d)
        for n, d in enumerate(e.get("domains") or []):
            dom(eid, f"{eid} domains[{n}]", d)
    return out


def _crossing_refs(iid, where, x, m):
    out = []
    if x.get("at") and (m.tree.by.get(x["at"]) or {}).get("kind") != "element":
        out.append((iid, f"{where}: synchroniser at {x['at']}, no element of the product tree"))
    for t in x.get("derives-from") or []:
        if t not in m.by:
            out.append((iid, f"{where}: derives-from {t}, no such item"))
        elif m.by[t].get("kind") not in ("decision", "requirement"):
            out.append((iid, f"{where}: derives-from {t}, a {m.by[t].get('kind')}; a crossing rests on a decision or "
                             "requirement"))
    return out


def check_crossing(inp):
    m = inp.model
    ck, out = Clocks(m), []
    for i in m.tree.items:
        iid = i.get("id")
        if i.get("kind") == "interface":
            ds = [d for d in i.get("domains") or [] if d is not None]
            x = i.get("crossing")
            if len(ds) == 2 and not ck.synchronous(*ds) and not isinstance(x, dict):
                out.append((iid, f"{iid}: ends in clock domains {ck.name(ds[0])} and {ck.name(ds[1])} with no crossing"))
            if isinstance(x, dict):
                if not x.get("at"):
                    out.append((iid, f"{iid} crossing: held at no element"))
                out += _crossing_refs(iid, f"{iid} crossing", x, m)
        for n, x in enumerate(i.get("crossings") or []):
            if isinstance(x, dict):
                out += _crossing_refs(iid, f"{iid} crossings[{n}]", x, m)
    return out


def check_modes(inp):
    m, out = inp.model, []
    for e in m.tree.items:
        for mc in e.get("modes") or []:
            if not isinstance(mc, dict):
                continue
            w = f"{e.get('id')} modes '{mc.get('name')}'"
            names = [s.get("name") for s in mc.get("states") or [] if isinstance(s, dict)]
            for s in sorted({s for s in names if names.count(s) > 1}, key=str):
                out.append((e.get("id"), f"{w}: state {s} declared twice"))
            for tr in mc.get("transitions") or []:
                if not isinstance(tr, dict):
                    continue
                for end in ("from", "to"):
                    if tr.get(end) not in names:
                        out.append((e.get("id"), f"{w}: transition {tr.get('from')} -> {tr.get('to')}: {end} state "
                                                 f"{tr.get(end)} is not declared"))
            refs = list(mc.get("derives-from") or []) + [r for tr in mc.get("transitions") or [] if isinstance(tr, dict)
                                                         for r in tr.get("derives-from") or []]
            for r in refs:
                if r not in m.by:
                    out.append((e.get("id"), f"{w}: derives-from {r}, no such item"))
    return out


ALL_VARIANTS = ("v", "all", "*")


def num(s):
    if isinstance(s, (int, float)) and not isinstance(s, bool):
        return float(s)
    if not isinstance(s, str):
        return None
    try:
        return float(s.strip().replace("−", "-").replace(",", "").replace(" ", ""))
    except ValueError:
        return None


def per_variant(v):
    if isinstance(v, dict):
        return {("*" if k in ALL_VARIANTS else k): num(x) for k, x in v.items()}
    return {"*": num(v)}


def budget_limit(item, every):
    """-> ({variant: number or None}, unit, parameter id or None)."""
    b = item.get("budget") or {}
    lim = b.get("limit")
    if lim is None and item.get("kind") == "parameter":
        return per_variant(item.get("value") or {}), b.get("unit") or item.get("unit"), item.get("id")
    if isinstance(lim, str) and ID_RE.match(lim):
        p = every.get(lim) or {}
        return (per_variant(p.get("value") or {}) if p.get("kind") == "parameter" else {}), b.get("unit") or p.get("unit"), lim
    if lim is None:
        return {}, b.get("unit"), None
    return per_variant(lim), b.get("unit"), None


def budget_sums(item, every):
    lim, _, _ = budget_limit(item, every)
    allocs = [per_variant(a.get("value")) for a in (item.get("budget") or {}).get("allocations") or [] if isinstance(a, dict)]
    variants = sorted(({k for k in lim} | {k for a in allocs for k in a}) - {"*"}) or ["*"]
    out = []
    for v in variants:
        vals = [a.get(v, a.get("*")) for a in allocs]
        out.append((v, sum(x for x in vals if x is not None) if vals else 0.0, lim.get(v, lim.get("*"))))
    return out


def check_budget(inp):
    m, out = inp.model, []
    els = {i.get("id") for i in m.tree.elements()}
    for i in m.items:
        if not isinstance(i.get("budget"), dict):
            continue
        b, w = i["budget"], f"{i.get('id')} budget {i['budget'].get('quantity')}"
        lim = b.get("limit")
        if isinstance(lim, str) and ID_RE.match(lim) and (m.by.get(lim) or {}).get("kind") != "parameter":
            out.append((i.get("id"), f"{w}: limit {lim} is no parameter"))
        for a in b.get("allocations") or []:
            if not isinstance(a, dict):
                continue
            if a.get("element") not in els:
                out.append((i.get("id"), f"{w}: allocation to {a.get('element')}, no element of the product tree"))
            for t in a.get("derives-from") or []:
                if t not in m.by:
                    out.append((i.get("id"), f"{w}: allocation derives-from {t}, no such item"))
        for v, s, lv_ in budget_sums(i, m.by):
            if lv_ is not None and s > lv_:
                out.append((i.get("id"), f"{w}: allocations sum to {s:g}, over the limit {lv_:g}"
                                         + ("" if v == "*" else f" (variant {v})")))
    return out


GRAPH_RULES = {
    "allocation": check_allocation, "interface-ends": check_interface_ends, "hsi": check_hsi,
    "tree-form": check_tree_form, "derivation": check_derivation, "decision-options": check_decision_options,
    "project-wide-options": check_project_wide_options, "decision-consequences": check_decision_consequences,
    "decision-fields": check_decision_fields, "one-choice": check_one_choice, "pointer-choice": check_pointer_choice,
    "evidence": check_evidence, "supersession": check_supersession, "draft-cite": check_draft_cite,
    "step-call": check_step_call, "step-register": check_step_register, "wait": check_wait, "method": check_method,
    "hsi-coverage": check_hsi_coverage, "regref": check_regref, "spec-schema": check_spec_schema,
    "spec-trace": check_spec_trace, "clock-ref": check_clock_ref, "crossing": check_crossing, "modes": check_modes,
    "budget": check_budget,
}
