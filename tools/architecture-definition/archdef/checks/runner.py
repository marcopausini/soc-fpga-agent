"""runner: runs the checks on a model and reports them (ADA.R55, ADA.R60, ADA.R61).

A failure is counted as held only where an open issue that states that check's failure (its `check` field) concerns the
item, or the issue of ADA.R59 (also a `check` issue); an open issue that concerns the item for another cause does not hold
it, and an answered issue holds nothing (ADA.R60). The report gives the failures by rule and by the cause of the issue
that holds them, the failures of placed pieces held apart from the others, and counts the information cases without
failing (ADA.R61).
"""
import json
from pathlib import Path

from archdef import modelio as M
from archdef.checks import graph as G
from archdef.checks import products as P
from archdef.checks import rules as A
from archdef.common import dump_yaml, load_yaml

CHECK_ORDER = (G.GRAPH_CHECKS + A.TREE_RULES + A.GRAPH_RULES + A.CLOCK_RULES + A.WI033_RULES + P.PRODUCT_RULES)
PLACED_CAUSE = "placed-hold"


def open_check_issues(items):
    """{rule: {item id: [issue]}} of the open issues that state a check's failure."""
    out = {}
    for i in items:
        if i.get("kind") == "issue" and i.get("check") and i.get("status") not in ("rejected", "superseded") and not i.get("answer"):
            for t in i.get("concerns") or []:
                out.setdefault(i["check"], {}).setdefault(t, []).append(i)
    return out


class Report:
    def __init__(self):
        self.rules = {}      # rule -> {"failed": [msg], "held": [(msg, issue id, cause)]} ; None when skipped
        self.info = []       # information lines, printed and never failed
        self.counts = {}

    @property
    def failed(self):
        return sum(len(v["failed"]) for v in self.rules.values() if v)

    @property
    def held(self):
        return sum(len(v["held"]) for v in self.rules.values() if v)

    def lines(self):
        out = []
        for name in CHECK_ORDER:
            v = self.rules.get(name, "absent")
            if v == "absent":
                continue
            if v is None:
                out.append(f"SKIP {name}")
                continue
            for h, iid, cause in v["held"]:
                out.append(f"HELD {name}: {h} (issue {iid}, {cause})")
            for f in v["failed"]:
                out.append(f"FAIL {name}: {f}")
            if not v["failed"]:
                out.append(f"OK {name}")
        out.append("counts: " + ", ".join(f"{n} {len(self.rules[n]['failed']) if self.rules.get(n) else '-'}"
                                          for n in CHECK_ORDER if n in self.rules) + f"; held {self.held}")
        out += [f"INFO {x}" for x in self.info]
        return out

    def failures_file(self):
        """The record of `architecture/<thread>/check/failures.yaml`: every failure with the issue that holds it, by rule and
        holding cause (ADA.R61); the failures of placed pieces apart."""
        doc = {}
        for name in CHECK_ORDER:
            v = self.rules.get(name)
            if not v or not (v["failed"] or v["held"]):
                continue
            by = {"unheld": list(v["failed"])}
            for msg, iid, cause in v["held"]:
                by.setdefault(cause, []).append({"failure": msg, "issue": iid})
            doc[name] = by
        return dump_yaml(doc)


def split_held(rule, failures, held_map):
    failed, held = [], []
    for iid, msg in failures:
        hs = held_map.get(rule, {}).get(iid) if iid else None
        if hs:
            i = hs[0]
            held.append((msg, i.get("iss") or i["id"], i.get("cause") or "check"))
        else:
            failed.append(msg)
    return {"failed": failed, "held": held}


def load_inputs(graphs, tree=None, context=(), regs=None, spec=None, spec_trace=None, spec_schema=None, passages=None):
    raws = [(str(p), load_yaml(p)) for p in graphs]
    g = M.load_model(graphs)
    ctx = {}
    for c in context:
        ctx.update({i.get("id"): i for i in M.normalize(load_yaml(c))["items"]})
    return {"g": g, "raws": raws, "tree": load_yaml(tree) if tree else None, "context": ctx, "regs": regs,
            "spec": load_yaml(spec) if spec else None, "trace": load_yaml(spec_trace) if spec_trace else {},
            "spec_schema": json.loads(Path(spec_schema).read_text(encoding="utf-8")) if spec_schema else None,
            "passages": (load_yaml(passages).get("passages") or []) if passages else None}


def run(graphs, tree=None, context=(), regs=None, spec=None, spec_trace=None, spec_schema=None, passages=None,
        views=None, markdown=None, selection=None, doubts=None, ledger=None, passage_ids=None, ruling_ids=None,
        applied=(), config=None):
    """Run every check whose input is given. Returns a Report."""
    if config:
        A.configure(config)
    if spec and not spec_schema:
        spec_schema = Path(__file__).resolve().parent.parent / "schemas" / "plm-spec.schema.json"
    x = load_inputs(graphs, tree, context, regs, spec, spec_trace, spec_schema, passages)
    g, rep = x["g"], Report()
    res = G.run(g, x["raws"], x["tree"], x["context"], x["passages"], regs, x["spec"], x["trace"], x["spec_schema"], tree_path=Path(str(tree)).name if tree else "")
    items = G.items_of(g)
    held_map = open_check_issues(items + list(x["context"].values()))
    for name, f in res.items():
        rep.rules[name] = None if f is None else split_held(name, f, held_map)
    tree = x["tree"] or {}
    known = {i.get("id") for i in items} | set(x["context"]) | {i.get("id") for i in A.tree_items(tree)}

    def put(name, msgs):
        rep.rules[name] = None if msgs is None else split_held(name, [(G._lead(m), m) for m in msgs], held_map)

    put("empty-view", P.check_empty_views(views) if views else None)
    put("fact-twice", P.check_fact_twice(items, regs, markdown) if (items) else None)
    if x["spec"] is not None:
        f, info = P.spec_marks(x["spec"], x["trace"], items, tree)
        put("spec-marks", f)
        rep.info += [f"spec-marks: {i}" for i in info]
    else:
        rep.rules["spec-marks"] = None
    put("selection-coverage", P.check_selection_coverage(load_yaml(selection)) if selection else None)
    put("doubt-form", P.check_doubt_form(load_yaml(doubts), known) if doubts else None)
    if ledger:
        put("ledger-coverage", P.check_ledger_coverage(load_yaml(ledger), passage_ids or [], ruling_ids or []))
    else:
        rep.rules["ledger-coverage"] = None
    ap = [load_yaml(a) for a in applied]
    f, info = P.check_approval_record(items, ap) if ap or any(i.get("status") == "approved" for i in items) else ([], [])
    put("approval-record", f)
    rep.info += [f"approval-record: {i}" for i in info]
    # information (never failed)
    qs, ps = P.same_question_info(items)
    rep.info.append(f"same-question: {len(qs)} question(s) asked by several open issues; {len(ps)} value(s) shared by several parameters")
    tb = G.tbx_items(g)
    rep.info.append(f"tbx: {len(tb)} item(s) holding a TBD, TBC, TBR or TBX marker")
    rep.info.append(f"placement: {len(G.placement_flags(g))} parameter(s) used by decision items and by no requirement")
    every = dict(x["context"])
    every.update({i.get("id"): i for i in items})
    for k, v in A.info_cases(g, every, tree).items():
        rep.info.append(f"cases {k}: {len(v)}")
    rep.info.append(f"stale-links: {len(stale_links(items))} link(s) to an item changed after it was used")
    return rep


def stale_links(items):
    """ADA.R55: links to items that changed after they were used. An item carries `changed: [<item id>, ...]` written by
    the assembly when it changes an item that another item cites (`cites-rev`); here a link is stale when the item holds
    `used-rev` for a target whose `rev` differs."""
    rev = {i.get("id"): i.get("rev") for i in items if i.get("rev") is not None}
    out = []
    for i in items:
        for t, r in (i.get("used-rev") or {}).items():
            if t in rev and rev[t] != r:
                out.append((i.get("id"), t))
    return out
