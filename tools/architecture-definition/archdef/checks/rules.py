"""rules: the rules of the model checker (AD 8, first table; ADA.R55, ADA.R56).

Provenance: the trial's `arch_rules.py` (WI-025 I1a, I3a; WI-033 I1a, I1d), ported. Changed for the specification (named
in REUSE.md): `allocation` on `allocated-to` with the leaf rule and the one-target rule (P-1), `hsi` with the class
(P-2), `hsi-coverage` new, `tree-form` extended to instance elements, functions and keys (P-3, P-6 d), `derivation` on
parameters (MF-59), `decision-fields` on `criteria`, `step-call` on functions and the system step form, `method` on
functions; the trial's `module-instances` is dropped (the instance elements replace the field). Rules of the first
table follow; the trial notes below are kept for the rules not changed.

Trial text of the module (WI-025 trial tool, increment I1a).

Rules over one graph file (the items checked), the items of other graph files given as context (link targets only),
the product-tree file, the register lists and a generated spec.yaml with its trace file. Each rule returns a list of
failures, each naming the item, element or field. graph_check.py runs every rule; tree_check.py runs the tree rules.
Strategy WI-025: D-3 (information model), D-4 (decision record), AC-5 (HSI), AC-6 (spec trace), AC-12 (PS level);
the seeded faults of section 8.2 are rules 1 to 16 below (tree-ref, rule 1, is in graph_check.py).

  2 allocation              requirement at level pl or ps (or system, when the file declares allocation_pass) with no
                            `element` and realized by no scenario; held, not failed, when an open issue concerns it
  3 interface-ends          interface of the product tree with other than two ends
  4 decision-options        decision of the D-4 form with fewer than two options
  5 project-wide-options    project-wide decision with two options (fewer than three)
  6 decision-consequences   decision of the D-4 form with empty consequences or empty confirmation
  7 one-choice              decision with more than one option marked chosen, or a choice that is a list of several
  8 pointer-choice          choice holding pointer text ("Home:", "see section", "see <document>"; the document
                            names come from the run configuration, checker.pointer_documents)
  9 supersession            supersedes / superseded_by not linked both ways
 10 draft-cite              item whose derives-from names a draft decision that its `held` does not name
 11 derivation              requirement or scenario at level pl or ps without derives-from
 12 hsi                     interface whose ends are a ps and a pl element without blocks, apply class and timing; at
                            level pl, without registers by reference
 13 spec-trace              spec.yaml field (top-level field, or element of a list field) without a trace to an item;
                            spec identifier not mapped to an item
 14 step-call               step calling a method not declared under its module, a module not in the product tree or
                            not in the flow's scope, a flow id that is no scenario; read of a wait not a read method;
                            argument that is no reference
 15 step-register           step naming a register: a register reference, <module>.<REGISTER>, or a raw access method
 16 wait                    wait (a step with a predicate) without deadline or on_expiry; deadline id not a parameter
Further rules, not seeded faults: decision-fields (the other D-4 fields), tree-form (levels of parents, owner of
developed pl and ps elements, methods only under pl elements, unique method names and keys), method (every method
traced to existing items, AC-12), regref (register references resolved with --regs), spec-schema (spec.yaml against
the PLM schema, AC-6).
Rules of increment I3a (strategy D-2 views clocks and resets, modes and states, budgets), each also a seeded fault:
 17 clock-ref               reference to an unknown clock or reset: a domain (element clocks, interface domains,
                            reset domain, crossing between, synchronous_with) that is no clock (a parameter item or a
                            product-tree item carrying `clock`); a reset reference not declared under its element; a
                            tree clock whose frequency is no parameter; a source or derives-from naming no item
 18 crossing                interface whose two ends run in different clock domains, not declared synchronous, with no
                            crossing; crossing held at no element, or stated by an item that is no decision or requirement
 19 modes                   mode or state transition from or to an undeclared state; a state declared twice; derives-from
                            naming no item (with the graph)
 20 budget                  budget whose allocations exceed its limit for a variant; allocation to no element of the
                            product tree; limit naming no parameter item; derives-from naming no item
Rule of WI-033 I1a (strategy D-8; architecture definition 14, the field `instances`), a seeded fault too:
 21 instances               instance of an operational scenario or scenario of functions naming an element (by id or
                            key) that is no element of the product tree; an instance name used twice in one item
Rule of WI-033 I1e-PL, a seeded fault too:
 28 module-instances        instances (product-tree field) on an item that is no PL element, or an instance name
                            declared twice in one element
Rules of WI-033 I1d (the system level), seeded faults too:
 24 hsi (system)            an interface whose ends are the PS and the PL as given elements at level system (the
                            element whose children are at level ps only, and the one whose children are at level pl
                            only, as the SYR border tree has them) is a PS-PL interface too, and needs its HSI
 25 step-call (system)      a step of the system level names a participant `element` (element or external system of
                            the product tree, in the scenario's scope) and the `item` it performs (a requirement,
                            child or decision, or the open issue of a request of proposals); `via` an interface
 26 evidence                an option's evidence of the form `passage:<id>` or `item:<id>` names no passage record
                            and no item of the model
The items are read through model_io.py: in the revised format each item carries the level of its file.
A decision has the D-4 form when it is at level pl or ps or carries any D-4 field; SYR decision items not yet taken up
by SYA carry none and are exempt. Information, not failures (D-3 "No new link type"): cases the links cannot hold;
I3a adds requirements at level pl or ps conditioned on a state ("While ...") that no mode field names.
"""
import re
from pathlib import Path

import jsonschema
import yaml

ID_RE = re.compile(r"^[A-Z2-9]{6}$")
CALL_RE = re.compile(r"^([A-Za-z0-9_]+)\.([a-z][a-z0-9_]*)$")
REG_NAME_RE = re.compile(r"^[A-Za-z0-9_]+\.[A-Z][A-Z0-9_]*(\.[A-Z][A-Z0-9_]*)?$")
RAW_ACCESS = {"write", "read", "write_reg", "read_reg", "reg_write", "reg_read", "poke", "peek", "wr", "rd", "set_reg", "get_reg"}
POINTER_GENERIC = ["§", "section", "chapter"]


def pointer_re(documents=()):
    """Pointer text: 'Home:', or 'see' before a section word or one of the project's document names."""
    alt = "|".join(re.escape(x) for x in list(documents) + POINTER_GENERIC)
    return re.compile(rf"\bHome\s*:|\bsee\s+(the\s+)?({alt})", re.I)


POINTER_RE = pointer_re()


def configure(cfg):
    """Project values of the rules from the run configuration (graph_check --config)."""
    global POINTER_RE
    from archdef import config as RC
    POINTER_RE = pointer_re(RC.get(cfg, "checker.pointer_documents", []))
SPEC_ID_RE = re.compile(r"^m[0-9a-f]{6}$")
D4_FIELDS = ("question", "criteria", "options", "choice", "assumptions", "consequences", "confirmation", "evidence",
             "project_wide", "supersedes", "superseded_by", "summary")
TREE_RULES = ["interface-ends", "hsi", "hsi-coverage", "tree-form"]
GRAPH_RULES = ["allocation", "decision-options", "project-wide-options", "decision-consequences", "one-choice",
               "pointer-choice", "decision-fields", "evidence", "supersession", "draft-cite", "derivation", "step-call",
               "step-register", "wait", "method", "regref", "spec-trace", "spec-schema"]
CLOCK_RULES = ["clock-ref", "crossing", "modes", "budget"]  # I3a; printed after the I1a rules
WI033_RULES = ["instances"]  # WI-033 I1a; printed last
RESETREF_RE = re.compile(r"^([A-Za-z0-9_]+)\.([A-Za-z][A-Za-z0-9_]*)$")
WHILE_RE = re.compile(r"^\s*while\b", re.I)
ALL_VARIANTS = ("v", "all", "*")


def level(x):
    return x.get("level") or "system"


def items_of(g):
    return [i for i in (g or {}).get("items") or [] if isinstance(i, dict)]


def tree_items(tree):
    return [i for i in (tree or {}).get("items") or [] if isinstance(i, dict)]


def blank(v):
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    if isinstance(v, (list, dict)):
        return not v or all(blank(x) for x in (v.values() if isinstance(v, dict) else v))
    return False


# ---- product tree -------------------------------------------------------------------------------------------------

def check_interface_ends(tree):
    return [f"{i.get('id')}: interface with {len(i.get('ends') or [])} end(s), expected 2"
            for i in tree_items(tree) if i.get("kind") == "interface" and len(i.get("ends") or []) != 2]


def ps_pl_roots(tree):
    """WI-033 I1d: the PS and the PL as given elements at level system (the SYR border tree): (PS ids, PL ids). A
    system element whose element children are at level ps only is a PS; at level pl only, a PL."""
    by = {i.get("id"): i for i in tree_items(tree)}
    kids = {}
    for i in tree_items(tree):
        p = by.get(i.get("parent"))
        if i.get("kind") == "element" and p is not None and level(p) == "system" and level(i) in ("pl", "ps"):
            kids.setdefault(p.get("id"), set()).add(level(i))
    return ({k for k, v in kids.items() if v == {"ps"}}, {k for k, v in kids.items() if v == {"pl"}})


def is_ps_pl(i, by, roots):
    """An interface between a ps and a pl element, or between the PS and the PL at level system (ps_pl_roots)."""
    ends = i.get("ends") or []
    if i.get("kind") != "interface" or len(ends) != 2 or not all(e in by for e in ends):
        return False
    if {level(by[e]) for e in ends} == {"pl", "ps"}:
        return True
    ps, pl = roots
    a, b = ends
    return (a in ps and b in pl) or (a in pl and b in ps)


def check_hsi(tree):
    """P-2: every PS-PL interface declares its class; full: blocks, apply class, timing and, at level pl, the registers by
    reference; reference: the `ext-ref` of the vendor's register documentation; none: its reason."""
    by = {i.get("id"): i for i in tree_items(tree)}
    roots = ps_pl_roots(tree)
    out = []
    for i in tree_items(tree):
        if not is_ps_pl(i, by, roots):
            continue
        h = i.get("hsi")
        w = i.get("id")
        cls = h.get("class") if isinstance(h, dict) else None
        if cls is None:
            out.append(f"{w}: PS-PL interface without its HSI class (full, reference or none)")
        elif cls == "full":
            miss = [k for k in ("blocks", "apply", "timing") if blank(h.get(k))]
            if level(i) == "pl" and blank(h.get("registers")):
                miss.append("registers (level pl)")
            if miss:
                out.append(f"{w}: HSI class full without {', '.join(miss)}")
        elif cls == "reference" and blank(h.get("ext-ref")):
            out.append(f"{w}: HSI class reference without the ext-ref to the vendor's register documentation")
        elif cls == "none" and blank(h.get("reason")):
            out.append(f"{w}: HSI class none without its reason")
    return out


def module_of(by, eid):
    """The type element of a PL module: the element itself, or what an instance element is `instance-of`."""
    e = by.get(eid) or {}
    return by.get(e.get("instance-of")) or e if e.get("instance-of") else e


def reg_covered(ref, used):
    return any(u == ref or u.startswith(ref + ".") or ref.startswith(u + ".") for u in used)


def check_hsi_coverage(tree, every=None):
    """AD 8 hsi-coverage (ADA.R107): each register of a full HSI is read or written by a driver method of its module (for
    an interface ended at an instance element, of the type element), or excluded with its reason by the `exclusions` of
    the HSI, or concerned by an open issue that states this check's failure."""
    by = {i.get("id"): i for i in tree_items(tree)}
    roots = ps_pl_roots(tree)
    out = []
    for i in tree_items(tree):
        h = i.get("hsi")
        if not (is_ps_pl(i, by, roots) and isinstance(h, dict) and h.get("class") == "full"):
            continue
        mods, skipped = [], False
        for e in i.get("ends") or []:
            if e in by and level(by[e]) == "pl":
                m = module_of(by, e)
                if by[e].get("instance-of") and not (m.get("key") and level(m) == "pl"):
                    skipped = True  # an instance of no PL module: tree-form reports it
                    continue
                mods.append(m)
        if skipped and not mods:
            continue
        used = {str(r).split("#", 1)[-1] for m in mods for me in m.get("methods") or [] if isinstance(me, dict)
                for r in me.get("registers") or []}
        excl = {str(x.get("register")).split("#", 1)[-1] for x in h.get("exclusions") or [] if isinstance(x, dict)}
        for ref in h.get("registers") or []:
            reg = str(ref).split("#", 1)[-1]
            if not reg_covered(reg, used) and reg not in excl:
                out.append(f"{i.get('id')}: register {reg} of a full HSI is used by no driver method of its module and has no exclusion")
    return out


def check_tree_form(tree, every=None):
    """AD 8 tree-form: parents at a level the child can have; a developed pl or ps element has an owner; methods only
    under a PL element that is not an instance element; functions only under a PS component; unique names and keys;
    `instance-of` from a pl element to a PL module (a pl element with a key); no interface end at a type element that has
    instance elements; an instance of a module named once per type; a reference to an instance element that is not
    `instance-of` the module it is named with (a step's `instance`, an instance set entry `<module>/<instance>`)."""
    by = {i.get("id"): i for i in tree_items(tree)}
    bykey = {i["key"]: i for i in tree_items(tree) if i.get("key")}
    allowed = {"system": {"system"}, "pl": {"system", "pl"}, "ps": {"system", "ps"}}
    out, keys = [], {}
    typed = {}
    for i in tree_items(tree):
        if i.get("instance-of"):
            typed.setdefault(i["instance-of"], []).append(i)
    for i in tree_items(tree):
        w, lv = i.get("id"), level(i)
        p = by.get(i.get("parent"))
        if p is not None and level(p) not in allowed.get(lv, set()):
            out.append(f"{w}: level {lv} under parent {p.get('id')} at level {level(p)}")
        if i.get("kind") == "external" and lv != "system":
            out.append(f"{w}: external system at level {lv}")
        if i.get("kind") == "element" and lv in ("pl", "ps") and i.get("origin") == "developed" and not i.get("owner"):
            out.append(f"{w}: developed element at level {lv} without owner")
        if i.get("methods") and not (i.get("kind") == "element" and lv == "pl"):
            out.append(f"{w}: driver methods declared under an item that is not a PL element")
        if i.get("methods") and i.get("instance-of"):
            out.append(f"{w}: driver methods declared under an instance element; they belong to its type element")
        if i.get("functions") and not (i.get("kind") == "element" and lv == "ps" and i.get("component")):
            out.append(f"{w}: functions declared under an element that is no PS component")
        for field in ("methods", "functions"):
            names = [m.get("name") for m in i.get(field) or [] if isinstance(m, dict)]
            for n in sorted({n for n in names if names.count(n) > 1}, key=str):
                out.append(f"{w}: {field[:-1]} {n} declared twice")
        if i.get("key"):
            if i["key"] in keys:
                out.append(f"{w}: key {i['key']} also used by {keys[i['key']]}")
            keys[i["key"]] = w
        t = i.get("instance-of")
        if t:
            tt = by.get(t)
            if not (i.get("kind") == "element" and lv == "pl"):
                out.append(f"{w}: instance-of on an element that is not at level pl")
            if tt is None or not (tt.get("kind") == "element" and level(tt) == "pl" and tt.get("key")):
                out.append(f"{w}: instance-of {t}, which is no PL module")
        if i.get("kind") == "interface":
            for e in i.get("ends") or []:
                if e in typed:
                    out.append(f"{w}: interface end at type element {e}, which has instance elements; end it at an instance element")
    for t, insts in typed.items():
        names = [x.get("name") for x in insts]
        for n in sorted({n for n in names if names.count(n) > 1}, key=str):
            out.append(f"{t}: two instance elements named {n}")
    if every:
        for it in every.values():
            for n, st in enumerate(it.get("steps") or [], 1):
                if isinstance(st, dict) and st.get("instance"):
                    mod = (bykey.get(str(st.get("call") or "").partition(".")[0])
                           or by.get(str(st.get("call") or "").partition(".")[0]))
                    inst = by.get(st["instance"]) or bykey.get(st["instance"])
                    if inst is None or mod is None or inst.get("instance-of") != mod.get("id"):
                        out.append(f"{it.get('id')} step {n}: instance {st['instance']} is not instance-of the module of {st.get('call')}")
            for x in it.get("instances") or []:
                for ref in (x.get("elements") or []) if isinstance(x, dict) else []:
                    if isinstance(ref, str) and "/" in ref:
                        m_, _, i_ = ref.partition("/")
                        mod, inst = bykey.get(m_) or by.get(m_), bykey.get(i_) or by.get(i_)
                        if inst is None or mod is None or inst.get("instance-of") != mod.get("id"):
                            out.append(f"{it.get('id')} instance {x.get('name')}: {i_} is not instance-of the module {m_}")
    return out


def run_tree(tree, every=None):
    return {"interface-ends": check_interface_ends(tree), "hsi": check_hsi(tree),
            "hsi-coverage": check_hsi_coverage(tree, every or {}), "tree-form": check_tree_form(tree, every or {})}


# ---- graph --------------------------------------------------------------------------------------------------------

def is_form(d):
    return d.get("kind") == "decision" and (level(d) in ("pl", "ps") or any(k in d for k in D4_FIELDS))


def decisions(g):
    return [d for d in items_of(g) if is_form(d)]


def options(d):
    return [o for o in d.get("options") or [] if isinstance(o, dict)]


def children_of(every, rid):
    """Children of a requirement of SYR: the requirements that derive from it with basis child or reworded-child."""
    return [x for x in every.values() if x.get("kind") == "requirement" and rid in (x.get("derives-from") or [])
            and x.get("basis") in ("child", "reworded-child")]


def allocated(r, every, realized, seen=()):
    """AD 8 allocation: allocated by `allocated-to`, realized by a scenario, or, for an inner node or a stated
    requirement with children, when each of its leaves is (P-1; ADA.R53)."""
    if r.get("allocated-to") or r.get("id") in realized:
        return True
    kids = children_of(every, r.get("id"))
    return bool(kids) and r.get("id") not in seen and all(allocated(k, every, realized, seen + (r.get("id"),)) for k in kids)


def check_allocation(g, every, tree=None):
    """AD 8 allocation (P-1): a requirement at level pl or ps, or at system level once allocation is declared, with no
    `allocated-to` that is realized by no scenario and is no inner node of allocated leaves; a requirement at level pl or
    ps with more than one target, other than an interface requirement allocated to its interface and to one module or
    instance element at an end of it. -> failures (what an open issue holds is the runner's: ADA.R60)."""
    realized = {t for i in every.values() if i.get("kind") == "scenario" for t in i.get("realizes") or []}
    declared = bool((g or {}).get("allocation_pass"))
    by = {i.get("id"): i for i in tree_items(tree)}
    out = []
    for i in items_of(g):
        if i.get("kind") != "requirement":
            continue
        lv = level(i)
        if lv in ("pl", "ps") or (lv == "system" and declared):
            if not allocated(i, every, realized):
                out.append(f"{i.get('id')}: requirement at level {lv} allocated to no element and realized by no scenario")
        ts = list(i.get("allocated-to") or [])
        if lv in ("pl", "ps") and len(ts) > 1:
            ifs = [t for t in ts if (by.get(t) or {}).get("kind") == "interface"]
            rest = [t for t in ts if t not in ifs]
            ok = len(ts) == 2 and len(ifs) == 1 and len(rest) == 1 and rest[0] in (by[ifs[0]].get("ends") or [])
            if not ok:
                out.append(f"{i.get('id')}: requirement at level {lv} with {len(ts)} allocation targets; one, or an interface "
                           "and one module or instance element at its end")
    return out


def check_decision_options(g):
    return [f"{d.get('id')}: {len(options(d))} option(s); a decision needs at least two (D-4)"
            for d in decisions(g) if len(options(d)) < 2]


def check_project_wide_options(g):
    return [f"{d.get('id')}: project-wide decision with {len(options(d))} options; at least three (D-4)"
            for d in decisions(g) if d.get("project_wide") and 2 <= len(options(d)) < 3]


def check_decision_consequences(g):
    out = []
    for d in decisions(g):
        miss = [k for k in ("consequences", "confirmation") if blank(d.get(k))]
        if miss:
            out.append(f"{d.get('id')}: empty {' and '.join(miss)}")
    return out


def check_one_choice(g):
    out = []
    for d in decisions(g):
        ch = d.get("choice")
        n = sum(1 for o in options(d) if o.get("chosen"))
        if isinstance(ch, list) and len(ch) > 1:
            out.append(f"{d.get('id')}: {len(ch)} choices in one decision item; one per item (D-4)")
        elif n > 1:
            out.append(f"{d.get('id')}: {n} options marked chosen; one choice per item (D-4)")
    return out


def check_pointer_choice(g):
    out = []
    for d in items_of(g):
        if d.get("kind") != "decision":
            continue
        ch = d.get("choice")
        for c in (ch if isinstance(ch, list) else [ch]):
            if isinstance(c, str) and POINTER_RE.search(c):
                out.append(f"{d.get('id')}: pointer text in the choice: '{c[:60]}'")
    return out


def check_decision_fields(g):
    out = []
    for d in decisions(g):
        w = d.get("id")
        miss = [k for k in ("question", "criteria", "choice", "rationale", "summary") if blank(d.get(k))]
        if miss:
            out.append(f"{w}: no {', '.join(miss)}")
        crit = d.get("criteria") or []
        for o in options(d):
            ev = o.get("evaluation") or {}
            if blank(ev):
                out.append(f"{w}: option '{o.get('name')}' without evaluation against the criteria")
            elif crit and set(crit) - set(ev):
                out.append(f"{w}: option '{o.get('name')}' not evaluated against {sorted(set(crit) - set(ev))}")
            if blank(o.get("evidence")):
                out.append(f"{w}: option '{o.get('name')}' without an evidence anchor")
        if options(d) and not any(o.get("chosen") for o in options(d)):
            out.append(f"{w}: no option marked chosen")
    return out


EVIDENCE_REF = re.compile(r"\b(passage|item):\s*([A-Za-z0-9./-]+)")


def check_evidence(g, every, passages=None, tree_ids=()):
    """WI-033 I1d: an option's evidence of the form `passage:<id>` names a passage record of the SYR passage index;
    `item:<id>` an item of the model or of the product tree."""
    pids = {p.get("id") for p in passages or [] if isinstance(p, dict)}
    known = set(every) | set(tree_ids)
    out = []
    for d in decisions(g):
        for o in options(d):
            for kind, ref in EVIDENCE_REF.findall(str(o.get("evidence") or "")):
                ref = ref.rstrip(".,;")
                if (kind == "passage" and ref not in pids) or (kind == "item" and ref not in known):
                    out.append(f"{d.get('id')}: option '{o.get('name')}' evidence {kind}:{ref} names no "
                               f"{'passage record' if kind == 'passage' else 'item'} of the model")
    return out


def check_supersession(g, every):
    out = []
    for i in items_of(g):
        w = i.get("id")
        for t in i.get("supersedes") or []:
            if t in every and w not in (every[t].get("superseded_by") or []):
                out.append(f"{w} supersedes {t}, but {t} is not superseded_by {w}")
        for t in i.get("superseded_by") or []:
            if t in every and w not in (every[t].get("supersedes") or []):
                out.append(f"{w} is superseded_by {t}, but {t} does not supersede {w}")
    return out


def check_draft_cite(g, every):
    out = []
    for i in items_of(g):
        for t in i.get("derives-from") or []:
            d = every.get(t)
            if d and d.get("kind") == "decision" and d.get("status") == "draft" and t not in (i.get("held") or []):
                out.append(f"{i.get('id')}: cites draft decision {t} and is not marked held by it")
    return out


def anchor_in_source(it):
    return any(isinstance(a, dict) and a.get("role") != "placed" and "ref" not in a for a in it.get("source") or [])


def check_derivation(g):
    """A requirement or scenario at level pl or ps has no `derives-from`; a parameter this process writes (at level pl or
    ps) has neither an anchor to a passage of the source nor a `derives-from` (MF-59)."""
    out = [f"{i.get('id')}: {i.get('kind')} at level {level(i)} without derives-from"
           for i in items_of(g) if level(i) in ("pl", "ps") and i.get("kind") in ("requirement", "scenario")
           and not i.get("derives-from")]
    out += [f"{i.get('id')}: parameter at level {level(i)} with neither a source anchor nor a derives-from"
            for i in items_of(g) if level(i) in ("pl", "ps") and i.get("kind") == "parameter"
            and not i.get("derives-from") and not anchor_in_source(i)]
    return out


def is_register(s):
    if not isinstance(s, str):
        return False
    if "#" in s or re.search(r"\.ya?ml\b", s) or REG_NAME_RE.match(s):
        return True
    m = CALL_RE.match(s)
    return bool(m and m.group(2) in RAW_ACCESS)


class Modules:
    def __init__(self, tree):
        els = [i for i in tree_items(tree) if i.get("kind") == "element"]
        self.by = {i.get("id"): i for i in els}
        self.by.update({i["key"]: i for i in els if i.get("key")})

    def get(self, name):
        return self.by.get(name)

    def method(self, mod, name):
        """A method of a PL module or a function of a PS component."""
        return next((m for m in (mod.get("methods") or []) + (mod.get("functions") or [])
                     if isinstance(m, dict) and m.get("name") == name), None)


def _steps(g):
    for s in items_of(g):
        if s.get("kind") == "scenario":
            for n, st in enumerate(s.get("steps") or [], 1):
                if isinstance(st, dict):
                    yield s, n, st


def _where(s, n, st):
    return f"{s.get('id')} step {n}" + (f" ({st['id']})" if st.get("id") else "")


def check_step_register(g):
    out = []
    for s, n, st in _steps(g):
        named = [st.get("call"), (st.get("predicate") or {}).get("read")] + list((st.get("args") or {}).values())
        regs = [x for x in named if is_register(x)]
        if regs:
            out.append(f"{_where(s, n, st)}: names a register access '{regs[0]}'; a step calls a driver method or a flow")
    return out


def check_step_call(g, every, tree):
    mods, out = Modules(tree), []
    for s in items_of(g):
        if s.get("kind") != "scenario":
            continue
        scope = set()
        for x in s.get("scope") or []:
            m = mods.get(x) or next((e for e in tree_items(tree) if e.get("kind") == "external" and e.get("id") == x), None)
            if m is None:
                out.append(f"{s.get('id')}: scope names '{x}', not an element of the product tree")
            else:
                scope.add(m.get("id"))
        earlier = set()
        for n, st in enumerate(s.get("steps") or [], 1):
            if not isinstance(st, dict):
                continue
            w = _where(s, n, st)

            def method_call(c, read=False):
                m = CALL_RE.match(c)
                if not m:
                    return f"'{c}' is neither <module>.<method> nor the id of a flow"
                mod = mods.get(m.group(1))
                if mod is None:
                    return f"module '{m.group(1)}' is not an element of the product tree"
                if mod.get("id") not in scope:
                    return f"module '{m.group(1)}' is not in the scope of {s.get('id')}"
                meth = mods.method(mod, m.group(2))
                if meth is None:
                    return f"method '{m.group(2)}' is not declared under module '{m.group(1)}' ({mod.get('id')})"
                if read and not meth.get("returns"):
                    return f"'{c}' is not a read method (no returns)"
                return None

            if "element" in st:  # WI-033 I1d: a step of the system level (participant and the item it performs)
                out += system_step(s, w, st, scope, every, tree)
            c = st.get("call")
            if isinstance(c, str) and not is_register(c):
                if ID_RE.match(c):
                    if c not in every:
                        out.append(f"{w}: calls flow {c}, no such item")
                    elif every[c].get("kind") != "scenario":
                        out.append(f"{w}: calls {c}, a {every[c].get('kind')}, not a flow")
                else:
                    e = method_call(c)
                    if e:
                        out.append(f"{w}: {e}")
            r = (st.get("predicate") or {}).get("read")
            if isinstance(r, str) and not is_register(r):
                e = method_call(r, read=True)
                if e:
                    out.append(f"{w}: predicate {e}")
            for k, v in (st.get("args") or {}).items():
                if is_register(v):
                    continue
                if ID_RE.match(str(v)):
                    if v not in every:
                        out.append(f"{w}: argument {k} names {v}, no such item")
                elif str(v).startswith("@"):
                    if v[1:] not in earlier:
                        out.append(f"{w}: argument {k} names {v}, no earlier step")
                else:
                    out.append(f"{w}: argument {k} is '{v}', not a reference (a step states no value of its own)")
            if st.get("id"):
                earlier.add(st["id"])
    return out


STEP_ITEM_KINDS = ("requirement", "decision", "issue")


def system_step(s, w, st, scope, every, tree):
    """WI-033 I1d: a step of a scenario of functions at the system level names its participant (`element`, an element
    or external system of the product tree, by id or key, in the scope of the scenario), the item it performs
    (`item`: a requirement, child or decision; or the open issue of a request of proposals) and, where it crosses
    one, the interface (`via`)."""
    by = {i.get("id"): i for i in tree_items(tree)}
    by.update({i["key"]: i for i in tree_items(tree) if i.get("key")})
    out = []
    e = by.get(st.get("element"))
    if e is None or e.get("kind") not in ("element", "external"):
        out.append(f"{w}: participant '{st.get('element')}' is not an element or external system of the product tree")
    elif e.get("id") not in scope:
        out.append(f"{w}: participant '{st.get('element')}' is not in the scope of {s.get('id')}")
    it = st.get("item")
    if not it:
        out.append(f"{w}: system step without the item it performs")
    elif it not in every or every[it].get("kind") not in STEP_ITEM_KINDS:
        out.append(f"{w}: item {it} is no requirement, decision or issue of the model")
    v = st.get("via")
    if v and (by.get(v) or {}).get("kind") != "interface":
        out.append(f"{w}: via {v} is not an interface of the product tree")
    elif v and e is not None and e.get("id") not in (by[v].get("ends") or []):
        out.append(f"{w}: via {v}, an interface without the participant {st.get('element')} at one end")
    if st.get("call"):
        out.append(f"{w}: a system step calls no driver method ({st['call']})")
    return out


def check_wait(g, every):
    out = []
    for s, n, st in _steps(g):
        if "predicate" not in st:
            continue
        miss = [k for k in ("deadline", "on_expiry") if blank(st.get(k))]
        if miss:
            out.append(f"{_where(s, n, st)}: wait without {' and '.join(miss)}")
        dl = st.get("deadline")
        if isinstance(dl, str) and ID_RE.match(dl) and (every.get(dl) or {}).get("kind") != "parameter":
            out.append(f"{_where(s, n, st)}: deadline {dl} is not a parameter item")
    return out


def check_method(tree, every):
    out = []
    for i in tree_items(tree):
        for m in (i.get("methods") or []) + [f for f in i.get("functions") or [] if not f.get("ext-ref")
                                              or i.get("component", {}).get("class") != "given"]:
            if not isinstance(m, dict):
                continue
            w = f"{i.get('id')}.{m.get('name')}"
            if not m.get("derives-from"):
                out.append(f"{w}: method traced to no item (derives-from)")
            for t in m.get("derives-from") or []:
                if t not in every:
                    out.append(f"{w}: derives-from {t}, no such item")
    return out


def regrefs(tree):
    for i in tree_items(tree):
        for m in i.get("methods") or []:
            for r in (m.get("registers") or []) if isinstance(m, dict) else []:
                yield f"{i.get('id')}.{m.get('name')}", r
        for r in (i.get("hsi") or {}).get("registers") or []:
            yield f"{i.get('id')} hsi", r


def check_regref(tree, regs_dir):
    cache, out = {}, []
    for w, ref in regrefs(tree):
        path, _, name = str(ref).partition("#")
        parts = name.split(".")
        f = Path(regs_dir) / path
        if f not in cache:
            cache[f] = yaml.safe_load(f.read_text(encoding="utf-8")) if f.is_file() else None
        d = cache[f]
        if d is None:
            out.append(f"{w}: register list {path} not found under {regs_dir}")
            continue
        blk = d.get("block") or {}
        if len(parts) < 2 or blk.get("name") != parts[0]:
            out.append(f"{w}: '{ref}': block {parts[0]} is not the block of {path}")
            continue
        reg = next((r for r in blk.get("registers") or [] if r.get("name") == parts[1]), None)
        if reg is None:
            out.append(f"{w}: '{ref}': no register {parts[1]} in block {parts[0]}")
        elif len(parts) > 2 and not any(fl.get("name") == parts[2] for fl in reg.get("fields") or []):
            out.append(f"{w}: '{ref}': no field {parts[2]} in register {parts[1]}")
    return out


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


def check_spec_trace(spec, trace, known):
    """known: ids of graph items and product-tree items."""
    fields = (trace or {}).get("fields") or {}
    ids = (trace or {}).get("ids") or {}
    out, units = [], []
    for ptr, v in spec_units(spec):
        units.append(ptr)
        label = ptr + (f" ({v['id']})" if isinstance(v, dict) and v.get("id") else "")
        t = fields.get(ptr)
        if not t:
            out.append(f"{label}: no trace to an item of the model")
            continue
        bad = [x for x in t if x not in known]
        if bad:
            out.append(f"{label}: traced to {bad}, not items of the model")
    for ptr in fields:
        if ptr not in units:
            out.append(f"trace entry {ptr}: no such field in spec.yaml")
    for s in sorted({s for s in _strings(spec) if SPEC_ID_RE.match(s)}):
        if s not in ids:
            out.append(f"spec identifier {s}: not mapped to an item in the trace file")
        elif ids[s] not in known:
            out.append(f"spec identifier {s}: mapped to {ids[s]}, not an item of the model")
    return out


def check_spec_schema(spec, schema):
    return [f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message[:160]}"
            for e in sorted(jsonschema.Draft202012Validator(schema).iter_errors(spec), key=lambda e: list(map(str, e.path)))]


def run_graph(g, every, tree, regs_dir=None, spec=None, trace=None, spec_schema=None, passages=None):
    """-> {rule: failures, or None when the rule's input was not given}."""
    known = set(every) | {i.get("id") for i in tree_items(tree)}
    return {
        "allocation": check_allocation(g, every, tree),
        "decision-options": check_decision_options(g),
        "project-wide-options": check_project_wide_options(g),
        "decision-consequences": check_decision_consequences(g),
        "one-choice": check_one_choice(g),
        "pointer-choice": check_pointer_choice(g),
        "decision-fields": check_decision_fields(g),
        "evidence": check_evidence(g, every, passages if passages is not None else (g or {}).get("passages"),
                                   {i.get("id") for i in tree_items(tree)}),
        "supersession": check_supersession(g, every),
        "draft-cite": check_draft_cite(g, every),
        "derivation": check_derivation(g),
        "step-call": check_step_call(g, every, tree),
        "step-register": check_step_register(g),
        "wait": check_wait(g, every),
        "method": check_method(tree, every),
        "regref": check_regref(tree, regs_dir) if regs_dir else None,
        "spec-trace": check_spec_trace(spec, trace, known) if spec is not None else None,
        "spec-schema": check_spec_schema(spec, spec_schema) if (spec is not None and spec_schema is not None) else None,
    }


# ---- clocks, resets, crossings, modes, budgets (I3a) ------------------------------------------------------------

class Clocks:
    """The clock domains and resets of the model: a clock is a graph parameter item or a product-tree item carrying
    `clock`; a reset is declared under the element that generates it and named <key or id>.<name>."""

    def __init__(self, tree, every):
        self.clocks = {i.get("id"): i for i in every.values() if i.get("kind") == "parameter" and isinstance(i.get("clock"), dict)}
        self.clocks.update({i.get("id"): i for i in tree_items(tree) if isinstance(i.get("clock"), dict)})
        self.resets = {}
        for e in tree_items(tree):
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


def clock_uses(tree):
    for e in tree_items(tree):
        for n, u in enumerate(e.get("clocks") or []):
            if isinstance(u, dict):
                yield e, n, u


def check_clock_ref(tree, every):
    ck, out = Clocks(tree, every), []
    tids = {i.get("id") for i in tree_items(tree)}

    def dom(where, d):
        if d is not None and d not in ck.clocks:
            out.append(f"{where}: domain {d} is not a clock (a parameter item or a product-tree item carrying `clock`)")

    def items(where, ids):
        for t in ids or []:
            if t not in every:
                out.append(f"{where}: derives-from {t}, no such item")

    for cid, c in ck.clocks.items():
        cl = c["clock"]
        for s in cl.get("synchronous_with") or []:
            dom(f"{cid} clock synchronous_with", s)
        if cl.get("source") and cl["source"] not in tids:
            out.append(f"{cid} clock: source {cl['source']} is not an item of the product tree")
        if "frequency" in cl and (every.get(cl["frequency"]) or {}).get("kind") != "parameter":
            out.append(f"{cid} clock: frequency {cl['frequency']} is not a parameter item")
    for e, n, u in clock_uses(tree):
        w = f"{e.get('id')} clocks[{n}]"
        dom(w, u.get("domain"))
        if u.get("reset") and u["reset"] not in ck.resets:
            out.append(f"{w}: reset {u['reset']} is not declared under an element")
        items(w, u.get("derives-from"))
    for e in tree_items(tree):
        for r in e.get("resets") or []:
            if not isinstance(r, dict):
                continue
            w = f"{e.get('id')} reset {r.get('name')}"
            dom(w, r.get("domain"))
            if r.get("from") and r["from"] not in ck.resets:
                out.append(f"{w}: from {r['from']} is not declared under an element")
            items(w, r.get("derives-from"))
        for n, x in enumerate(e.get("crossings") or []):
            for d in (x.get("between") or []) if isinstance(x, dict) else []:
                dom(f"{e.get('id')} crossings[{n}]", d)
        for n, d in enumerate(e.get("domains") or []):
            dom(f"{e.get('id')} domains[{n}]", d)
    return out


def _crossing_refs(where, x, every, tids):
    out = []
    if x.get("at") and x["at"] not in tids:
        out.append(f"{where}: synchroniser at {x['at']}, not an element of the product tree")
    for t in x.get("derives-from") or []:
        if t not in every:
            out.append(f"{where}: derives-from {t}, no such item")
        elif every[t].get("kind") not in ("decision", "requirement"):
            out.append(f"{where}: derives-from {t}, a {every[t].get('kind')}; a crossing rests on a decision or requirement")
    return out


def check_crossing(tree, every):
    ck, out = Clocks(tree, every), []
    tids = {i.get("id") for i in tree_items(tree) if i.get("kind") == "element"}
    for i in tree_items(tree):
        if i.get("kind") == "interface":
            ds = [d for d in i.get("domains") or [] if d is not None]
            x = i.get("crossing")
            if len(ds) == 2 and not ck.synchronous(*ds) and not isinstance(x, dict):
                out.append(f"{i.get('id')}: ends run in clock domains {ck.name(ds[0])} ({ds[0]}) and {ck.name(ds[1])} "
                           f"({ds[1]}) with no crossing")
            if isinstance(x, dict):
                out += _crossing_refs(f"{i.get('id')} crossing", x, every, tids)
        for n, x in enumerate(i.get("crossings") or []):
            if isinstance(x, dict):
                out += _crossing_refs(f"{i.get('id')} crossings[{n}]", x, every, tids)
    return out


def check_modes(tree, every=None):
    """every None (tree_check without the graph): derives-from is not resolved."""
    out = []
    for e in tree_items(tree):
        for mc in e.get("modes") or []:
            if not isinstance(mc, dict):
                continue
            w = f"{e.get('id')} modes '{mc.get('name')}'"
            names = [s.get("name") for s in mc.get("states") or [] if isinstance(s, dict)]
            for s in sorted({s for s in names if names.count(s) > 1}, key=str):
                out.append(f"{w}: state {s} declared twice")
            for t in mc.get("transitions") or []:
                if not isinstance(t, dict):
                    continue
                for end in ("from", "to"):
                    if t.get(end) not in names:
                        out.append(f"{w}: transition {t.get('from')} -> {t.get('to')}: {end} state {t.get(end)} is not declared")
            if every is not None:
                refs = list(mc.get("derives-from") or []) + [r for t in mc.get("transitions") or [] if isinstance(t, dict)
                                                             for r in t.get("derives-from") or []]
                for r in refs:
                    if r not in every:
                        out.append(f"{w}: derives-from {r}, no such item")
    return out


def num(s):
    """A number from a parameter value ('2,620', '−512', '4096.000'); None when the value is no plain number."""
    if isinstance(s, (int, float)) and not isinstance(s, bool):
        return float(s)
    if not isinstance(s, str):
        return None
    t = s.strip().replace("−", "-").replace(",", "").replace(" ", "").replace(" ", "")
    try:
        return float(t)
    except ValueError:
        return None


def per_variant(v):
    """budget value -> {variant: number or None}; '*' for every variant."""
    if isinstance(v, dict):
        return {("*" if k in ALL_VARIANTS else k): num(x) for k, x in v.items()}
    return {"*": num(v)}


def budget_limit(item, every):
    """-> ({variant: number or None}, unit, parameter id or None) of the budget of a parameter item or a requirement."""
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
    """-> [(variant, sum, limit)] for every variant the limit or an allocation names ('*' when only one)."""
    lim, _, _ = budget_limit(item, every)
    allocs = [per_variant(a.get("value")) for a in (item.get("budget") or {}).get("allocations") or [] if isinstance(a, dict)]
    variants = sorted(({k for k in lim} | {k for a in allocs for k in a}) - {"*"}) or ["*"]
    out = []
    for v in variants:
        vals = [a.get(v, a.get("*")) for a in allocs]
        lv_ = lim.get(v, lim.get("*"))
        s = sum(x for x in vals if x is not None) if vals else 0.0
        out.append((v, s, lv_))
    return out


def budgets(g):
    return [i for i in items_of(g) if isinstance(i.get("budget"), dict)]


def check_budget(g, every, tree):
    els = {i.get("id") for i in tree_items(tree) if i.get("kind") == "element"}
    out = []
    for i in budgets(g):
        b, w = i["budget"], f"{i.get('id')} budget {i['budget'].get('quantity')}"
        lim = b.get("limit")
        if isinstance(lim, str) and ID_RE.match(lim) and (every.get(lim) or {}).get("kind") != "parameter":
            out.append(f"{w}: limit {lim} is not a parameter item")
        for a in b.get("allocations") or []:
            if not isinstance(a, dict):
                continue
            if a.get("element") not in els:
                out.append(f"{w}: allocation to {a.get('element')}, not an element of the product tree")
            for t in a.get("derives-from") or []:
                if t not in every:
                    out.append(f"{w}: allocation to {a.get('element')} derives-from {t}, no such item")
        for v, s, lv_ in budget_sums(i, every):
            if lv_ is not None and s > lv_:
                out.append(f"{w}: allocations sum to {s:g}, over the limit {lv_:g}" + ("" if v == "*" else f" (variant {v})"))
    return out


def run_clock(g, every, tree):
    return {"clock-ref": check_clock_ref(tree, every), "crossing": check_crossing(tree, every),
            "modes": check_modes(tree, every), "budget": check_budget(g, every, tree)}


# ---- instances (WI-033 I1a) ---------------------------------------------------------------------------------------

def check_instances(g, tree):
    """Each instance of an operational scenario or a scenario of functions names elements of the product tree, by id
    or key; instance names are unique in their item."""
    els = {i.get("id") for i in tree_items(tree) if i.get("kind") == "element"}
    els |= {i.get("key") for i in tree_items(tree) if i.get("kind") == "element" and i.get("key")}
    out = []
    for it in items_of(g):
        insts = [x for x in it.get("instances") or [] if isinstance(x, dict)]
        names = [x.get("name") for x in insts]
        for n in sorted({n for n in names if names.count(n) > 1}, key=str):
            out.append(f"{it.get('id')}: instance {n} named twice")
        for x in insts:
            for e in x.get("elements") or []:
                for part in str(e).split("/"):  # `<module>/<instance element>` names an instance with its module
                    if part not in els:
                        out.append(f"{it.get('id')} instance {x.get('name')}: '{part}' is no element of the product tree")
    return out


def info_cases(g, every, tree=None):
    """D-3: the cases the existing links and fields cannot hold, counted as information; AC-12: operational
    scenarios without a scenario of functions."""
    alloc_el = {}
    for d in every.values():
        if d.get("kind") == "decision" and d.get("subtype") == "allocation" and d.get("element"):
            for t in d.get("realizes") or []:
                alloc_el.setdefault(t, set()).add(d["element"])
    two, iface = [], []
    for r in items_of(g):
        if r.get("kind") != "requirement":
            continue
        els = ({r["element"]} if r.get("element") else set()) | alloc_el.get(r.get("id"), set())
        if len(els) > 1:
            two.append(r.get("id"))
        if r.get("type") == "interface" and r.get("element") and alloc_el.get(r.get("id"), set()) - {r["element"]}:
            iface.append(r.get("id"))
    several = []
    for d in items_of(g):
        if d.get("kind") == "decision":
            els = {every[t].get("element") for t in d.get("realizes") or [] if t in every and every[t].get("element")}
            if d.get("element"):
                els.add(d["element"])
            if len(els) > 1:
                several.append(d.get("id"))
    derived = {t for s in every.values() if s.get("kind") == "scenario" for t in s.get("derives-from") or []}
    ops = [c.get("id") for c in items_of(g) if c.get("kind") == "context" and c.get("subtype") == "operational-scenario"
           and c.get("id") not in derived]
    named = {r for e in tree_items(tree) for mc in e.get("modes") or [] if isinstance(mc, dict)
             for r in list(mc.get("derives-from") or []) + [x for t in mc.get("transitions") or [] if isinstance(t, dict)
                                                           for x in t.get("derives-from") or []]}
    cond = [r.get("id") for r in items_of(g) if r.get("kind") == "requirement" and level(r) in ("pl", "ps")
            and WHILE_RE.match(str(r.get("text") or "")) and r.get("id") not in named]
    return {"one requirement on two elements": two, "one decision on several elements": several,
            "interface requirement also allocated to a module": iface,
            "operational scenario without a scenario of functions": ops,
            "requirement conditioned on a state that no mode field names": cond}
