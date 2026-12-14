"""graph: the checks of the `SYR` requirement graph, extended to the kinds, fields and links of AD 7 (ADA.R55).

Provenance: the trial's `graph_check.py`, ported (WI-016, WI-025, WI-033 I1a, I1d). Changed: the file formats of the
WI-029 trial are dropped (the revised format only); the quote check reads the passage index records (the HTML parser is
the `syr` agent's and the input adapter's, part 2); the links `allocated-to` and `governs` are added (P-1), a parameter
may derive from an item (MF-59); what an open issue holds is decided by the runner (ADA.R60), not by each check; the
`coverage` check of an SYR chapter is not part of this capability.
"""
import json
import re
from pathlib import Path

import jsonschema

from archdef import modelio as M
from archdef.checks import rules as A

SCHEMAS = Path(__file__).resolve().parent.parent / "schemas"

LINKS = {  # link: (kinds it starts at, kinds it ends at)
    "derives-from": ({"requirement", "scenario", "parameter"}, {"context", "requirement", "decision"}),
    "uses": ({"requirement", "decision"}, {"parameter"}),
    "realizes": ({"decision", "scenario"}, {"requirement"}),
    "concerns": ({"issue"}, {"requirement", "parameter", "decision", "context", "issue", "scenario", "element", "interface", "external"}),
    "assumptions": ({"decision"}, {"context", "issue"}),
    "supersedes": ({"decision"}, {"decision"}),
    "superseded_by": ({"decision"}, {"decision"}),
    "held": ({"requirement", "parameter", "decision", "context", "issue", "scenario"}, {"decision", "issue"}),
    "allocated-to": ({"requirement"}, {"element", "interface"}),
    "governs": ({"decision"}, {"requirement", "parameter", "decision", "context", "issue", "scenario", "element", "interface"}),
}
CYCLE_LINKS = ("derives-from", "uses", "realizes")
TBX_RE = re.compile(r"\b(TBD|TBC|TBR|TBX)\b")
EARS_RE = re.compile(r"^\s*(While|When|Where|If)\b", re.I)
# the checks, in the order they are printed
GRAPH_CHECKS = ["schema", "vocabulary", "link-kind", "direction", "dangling", "cycle", "quote", "tree-ref"]


def load_schema(name="graph"):
    return json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))


def items_of(g):
    return [i for i in (g.get("items") or []) if isinstance(i, dict)]


def check_schema(raw, schema, label=""):
    """Failures of the schema of one file as written; enum errors are left to `vocabulary`."""
    out = []
    for e in sorted(jsonschema.Draft202012Validator(schema).iter_errors(raw), key=lambda e: list(map(str, e.path))):
        if e.validator == "enum":
            continue
        out.append(f"{label}{'/'.join(map(str, e.path)) or '(root)'}: {e.message[:200]}")
    return out


def schema_failures_by_item(raw, schema, label=""):
    """[(item id or None, message)] so that the runner can name the item of each failure."""
    items = raw.get("items") if isinstance(raw.get("items"), list) else []
    out = []
    for e in sorted(jsonschema.Draft202012Validator(schema).iter_errors(raw), key=lambda e: list(map(str, e.path))):
        if e.validator == "enum":
            continue
        path = list(e.path)
        iid = items[path[1]].get("id") if (len(path) > 1 and path[0] == "items" and isinstance(path[1], int)
                                           and isinstance(items[path[1]], dict)) else None
        msg = f"{label}{'/'.join(map(str, path)) or '(root)'}: {e.message[:200]}"
        out.append((iid, msg))
    return out


def check_vocabulary(g, schema, area_ids=None):
    d = schema["$defs"]
    out = []

    def val(where, v, name):
        if v is not None and v not in d[name]["enum"]:
            out.append(f"{where}: '{v}' is not in {name}")

    for it in items_of(g):
        w = it.get("id", "?")
        val(w + " kind", it.get("kind"), "vocab-kind")
        val(w + " type", it.get("type"), "vocab-type")
        val(w + " status", it.get("status"), "vocab-status")
        val(w + " level", it.get("level"), "vocab-level")
        for kind, vocab in (("decision", "vocab-subtype-decision"), ("context", "vocab-subtype-context"),
                            ("issue", "vocab-subtype-issue")):
            if it.get("kind") == kind:
                val(w + " subtype", it.get("subtype"), vocab)
        if it.get("kind") == "requirement":
            val(w + " basis", it.get("basis"), "vocab-basis")
        if isinstance(it.get("verification"), dict):
            val(w + " verification", it["verification"].get("method"), "vocab-verification")
        if isinstance(it.get("tbx"), dict):
            val(w + " tbx", it["tbx"].get("value"), "vocab-tbx")
        for a in it.get("source") or []:
            if isinstance(a, dict):
                val(w + " anchor role", a.get("role"), "vocab-role")
        if area_ids is not None and "area" in it and it["area"] not in area_ids:
            out.append(f"{w} area: '{it['area']}' is not an id of the areas file")
    return out


def _kinds(g, context=None):
    out = {i.get("id"): i.get("kind") for i in (context or {}).values()}
    out.update({i.get("id"): i.get("kind") for i in items_of(g)})
    return out


def _links(g):
    for it in items_of(g):
        for ln in LINKS:
            for t in it.get(ln) or []:
                yield it, ln, t


def check_links(g, context=None):
    """-> (link-kind failures, direction failures, dangling failures). context: id -> item of other files and the tree."""
    every = dict(context or {})
    every.update({i.get("id"): i for i in items_of(g)})
    kinds = _kinds(g, context)
    kk, dr, dg = [], [], []
    for it, ln, t in _links(g):
        frm, to = LINKS[ln]
        a = it.get("kind")
        if t not in kinds:
            dg.append(f"{it.get('id')} {ln} -> {t}: no such item")
            continue
        b = kinds[t]
        if a in frm and b in to:
            if a == "scenario" and ln == "derives-from" and every[t].get("subtype") != "operational-scenario":
                kk.append(f"{it.get('id')} (scenario) derives-from {t} ({b}): a scenario derives from an operational scenario")
            if ln == "assumptions" and every[t].get("subtype") != "assumption":
                kk.append(f"{it.get('id')} assumptions {t} ({b}, subtype {every[t].get('subtype')}): an assumption is an "
                          "issue of subtype assumption")
            continue
        if b in frm and a in to:
            dr.append(f"{it.get('id')} ({a}) {ln} {t} ({b}): reversed, the link runs from {sorted(frm)} to {sorted(to)}")
        else:
            kk.append(f"{it.get('id')} ({a}) {ln} {t} ({b}): allowed from {sorted(frm)} to {sorted(to)}")
    return kk, dr, dg


def check_cycle(g, context=None):
    """Cycles among derives-from, uses and realizes over the checked and the context items; reported when the cycle
    passes through a checked item."""
    own = {i.get("id") for i in items_of(g)}
    every = {i.get("id"): i for i in (context or {}).values() if isinstance(i, dict) and "kind" in i}
    every.update({i.get("id"): i for i in items_of(g)})
    ids = set(every)
    adj = {i: [t for ln in CYCLE_LINKS for t in every[i].get(ln) or [] if t in ids] for i in ids}
    out, state = [], {}

    def visit(n, path):
        state[n] = 1
        for m in adj[n]:
            if state.get(m) == 1:
                cyc = path[path.index(m):] if m in path else [m]
                if own & set(cyc):
                    out.append("cycle: " + " -> ".join(cyc + [m]))
            elif m not in state:
                visit(m, path + [m])
        state[n] = 2

    for n in sorted(ids, key=str):
        if n not in state:
            visit(n, [n])
    return out


def find_passages(passages, section, exact):
    """Passage records of `section` and its subsections whose text holds `exact` (whitespace collapsed)."""
    ex = " ".join(str(exact).split())
    sec = str(section)
    return [p for p in passages if (str(p.get("section")) == sec or str(p.get("section", "")).startswith(sec + "."))
            and ex in " ".join(str(p.get("text", "")).split())]


def check_quote(g, passages):
    out = []
    for it in items_of(g):
        for a in it.get("source") or []:
            if isinstance(a, dict) and "ref" not in a and a.get("exact") is not None:
                if not find_passages(passages, a.get("section", ""), a.get("exact", "")):
                    out.append(f"{it.get('id', '?')}: '{str(a.get('exact'))[:60]}' not found at section {a.get('section')}")
    return out


def check_tree_ref(g, tree_ids):
    return [f"{i.get('id')} element: '{i['element']}' is not in the product-tree file" for i in items_of(g)
            if "element" in i and i["element"] not in tree_ids]


def tbx_items(g):
    out = []
    for i in items_of(g):
        hay = str(i.get("text", ""))
        m = TBX_RE.findall(hay)
        if m or i.get("tbx"):
            out.append((i.get("id"), sorted(set(m)) or [(i.get("tbx") or {}).get("value", "tbx")]))
    return out


def placement_flags(g):
    kinds = _kinds(g)
    by = {}
    for it, ln, t in _links(g):
        if ln == "uses" and kinds.get(t) == "parameter":
            by.setdefault(t, set()).add(it.get("kind"))
    return sorted(t for t, ks in by.items() if "decision" in ks and "requirement" not in ks)


def ears_counts(g):
    out = {}
    for i in items_of(g):
        c = out.setdefault(i.get("kind"), {"items": 0, "While": 0, "When": 0, "Where": 0, "If": 0})
        c["items"] += 1
        m = EARS_RE.match(str(i.get("text", "")))
        if m:
            c[m.group(1).capitalize()] += 1
    return out


def run(g, raws, tree=None, context=None, passages=None, regs=None, spec=None, trace=None, spec_schema=None, tree_path="product tree"):
    """The checks of the SYR graph, then the rules of the first table of AD 8. -> {check: [(item id or None, message)]}, or
    None for a check whose input was not given. g: the joined model (items with level and status); raws: [(path, file as
    written)]; context: id -> item of further files."""
    context = context or {}
    schema = load_schema()
    tree = tree or {}
    tids = {i.get("id") for i in A.tree_items(tree)}
    link_ctx = dict(context)
    link_ctx.update({i.get("id"): i for i in A.tree_items(tree)})
    kk, dr, dg = check_links(g, link_ctx)
    every = dict(context)
    every.update({i.get("id"): i for i in items_of(g)})

    def ided(msgs):
        return [(_lead(m), m) for m in msgs]

    res = {
        "schema": [x for path, raw in raws for x in schema_failures_by_item(raw, schema, f"{Path(path).name}: " if len(raws) > 1 else "")]
        + ([(None, f"{tree_path}: {m}") for _, m in schema_failures_by_item(tree, load_schema("product-tree"))] if tree else []),
        "vocabulary": ided(check_vocabulary(g, schema)),
        "link-kind": ided(kk), "direction": ided(dr), "dangling": ided(dg),
        "cycle": ided(check_cycle(g, context)),
        "quote": ided(check_quote(g, passages)) if passages is not None else None,
        "tree-ref": ided(check_tree_ref(g, tids)) if tree else None,
    }
    for name, f in A.run_tree(tree, every).items():
        res[name] = ided(f) if tree else None
    for name, f in A.run_graph(g, every, tree, regs, spec, trace, spec_schema, passages).items():
        res[name] = None if f is None else ided(f)
    for name, f in A.run_clock(g, every, tree).items():
        res[name] = ided(f)
    res["instances"] = ided(A.check_instances(g, tree)) if tree else None
    return res


ID_LEAD = re.compile(r"^([A-Z2-9]{6})\b")


def _lead(msg):
    m = ID_LEAD.match(msg)
    return m.group(1) if m else None
