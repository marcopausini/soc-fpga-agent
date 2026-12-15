"""The checker (ADA.R55): every rule over the model and the generated work products, the holds, the report.

`Inputs` gathers what the rules read: the model (input form, level files, product tree and its additions), the
folder register references are relative to, the generated `spec.yaml` files with their trace files and the `PLM`
schema, the views folder, the doubts files, the design-statement ledger, the thread's selection of the existing design,
the ledgers of applied answers, the folders of hand-written Markdown, the pointer documents of `pointer-choice`.

A failure is held, not failed, only where an open issue that concerns its item states that check's failure (the
issue's field `check` names the rule; AD §8, ADA.R60); an issue with an answer holds nothing (ADA.R51).

Report (`report(result)`): one line `OK <rule>`, `SKIP <rule>` or `FAIL <rule>: <detail>` per failure, `HELD <rule>:
<detail> (<issue>)` per held failure, the counts by rule and by holding issue, then the information lines `INFO`.

Provenance: `trial/graph_check.py` (`run`, `main`: the order, OK/FAIL/SKIP lines, counts, information lines), changed:
the holds by stating issue (the trial held an allocation failure by any open issue), the second table of AD §8, exit 2
on a failure (ADA.R16).
"""
from dataclasses import dataclass, field
from pathlib import Path

from archdef.checks import products as P
from archdef.checks import rules as R

SYR_RULES = ["schema", "vocabulary", "link-kind", "direction", "dangling", "cycle", "quote", "tree-ref"]
RULES = SYR_RULES + list(R.GRAPH_RULES) + list(P.PRODUCT_RULES)


@dataclass
class Inputs:
    model: object
    regs_root: Path = None
    specs: list = field(default_factory=list)          # [(name, spec, trace)]
    plm_schema: dict = None
    views_dir: Path = None
    doubts: list = field(default_factory=list)         # [(name, doc)]
    statements: dict = None
    pieces: dict = None
    applied: list = None                               # [doc]
    hand_dirs: list = field(default_factory=list)
    pointer_documents: list = field(default_factory=list)
    extra_files: list = field(default_factory=list)    # [(name, doc, form)] checked by schema only

    def files(self):
        """Every file the schema check reads, as written: [(name, document, schema name)]."""
        out = [(n, d, f) for n, d, f in self.model.files]
        t = self.model.tree
        if t.approved:
            out.append(("product-tree", t.approved, "product-tree"))
        for n, a in enumerate(t.additions):
            out.append((f"tree-additions-{n + 1}", a, "tree-additions"))
        for name, doc in self.doubts:
            out.append((name, doc, "doubts"))
        if self.statements is not None:
            out.append(("design-statements", self.statements, "design-statements"))
        if self.pieces is not None:
            out.append(("pieces", self.pieces, "pieces"))
        for n, doc in enumerate(self.applied or []):
            out.append((f"applied-{n + 1}", doc, "applied"))
        return out + list(self.extra_files)


def holders(model):
    """{(item, rule): [issue labels]} of the open issues that state a check's failure (ADA.R60)."""
    out = {}
    for i in model.open_issues():
        for rule in i.get("check") or []:
            # a failure that names no item (a generated file) is held only by the hold issue of ADA.R59 of its rule
            if str(i.get("text", "")).startswith("The check "):
                out.setdefault((None, rule), []).append(str(i.get("iss") or i.get("id")))
            for t in i.get("concerns") or []:
                out.setdefault((t, rule), []).append(str(i.get("iss") or i.get("id")))
    return out


def run(inp, only=None):
    """-> {"fail": {rule: [message] or None}, "held": {rule: [(message, issues)]}, "info": {name: [line]}}."""
    raw = {"schema": R.check_schema(inp), "vocabulary": R.check_vocabulary(inp)}
    raw.update(R.check_links(inp))
    raw["cycle"] = R.check_cycle(inp)
    raw["quote"] = R.check_quote(inp) if inp.model.passages or any(f == "input" for _, _, f in inp.model.files) else None
    raw["tree-ref"] = R.check_tree_ref(inp)
    for name, fn in list(R.GRAPH_RULES.items()) + list(P.PRODUCT_RULES.items()):
        try:
            raw[name] = fn(inp)
        except Exception as ex:            # a model shape the rule did not foresee is a failure, never a crash
            raw[name] = [(None, f"rule {name} could not run on the model: {type(ex).__name__}: {ex}")]
    hold = holders(inp.model)
    fail, held, items, every, held_items = {}, {}, {}, {}, {}
    for rule in RULES:
        if only and rule not in only:
            continue
        fs = raw.get(rule)
        if fs is None:
            fail[rule] = None
            continue
        fail[rule], held[rule], items[rule], held_items[rule] = [], [], [], []
        every[rule] = sorted({i for i, _ in fs if i})
        for item, msg in fs:
            by = hold.get((item, rule))
            if by:
                held[rule].append((msg, by))
                held_items[rule].append(item)       # the item of each held failure (ADA.R61; CA-10)
            else:
                fail[rule].append(msg)
                items[rule].append(item)
    info = {"same-question": P.info_same_question(inp), "changed-after-use": P.info_changed_after_use(inp),
            "specification-marks": P.info_specification_marks(inp), "stand-in approval": P.info_stand_in(inp),
            "doubt marked lacking": P.info_doubts_lacking(inp)}
    info.update({f"case: {k}": v for k, v in P.info_cases(inp).items()})
    return {"fail": fail, "held": held, "info": info, "items": items, "every": every, "held_items": held_items}


def failing_rules(result):
    return sorted(r for r, fs in result["fail"].items() if fs)


def report(result):
    lines = []
    for rule, fs in result["fail"].items():
        if fs is None:
            lines.append(f"SKIP {rule}")
            continue
        lines += [f"FAIL {rule}: {f}" for f in fs]
        lines += [f"HELD {rule}: {msg} ({', '.join(by)})" for msg, by in result["held"].get(rule) or []]
        if not fs:
            lines.append(f"OK {rule}")
    counts = ", ".join(f"{r} {len(fs) if fs is not None else '-'}" for r, fs in result["fail"].items())
    lines.append(f"counts: {counts}")
    by_issue = {}
    for rule, hs in result["held"].items():
        for _, by in hs:
            for i in by:
                by_issue.setdefault(i, {}).setdefault(rule, 0)
                by_issue[i][rule] += 1
    lines.append("held: " + ("; ".join(f"{i}: " + ", ".join(f"{r} {n}" for r, n in rs.items())
                                       for i, rs in sorted(by_issue.items())) or "none"))
    for name, xs in result["info"].items():
        lines.append(f"INFO {name}: {len(xs)}")
        lines += [f"  {x}" for x in xs]
    return "\n".join(lines) + "\n"
