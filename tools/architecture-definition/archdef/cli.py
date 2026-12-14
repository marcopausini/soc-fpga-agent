"""archdef: the driver command (ADA.R16). Part 1 builds `check`, `generate` and `compare`; the commands that issue calls or
write the gate files (`config`, `inputs`, `place`, `run`, `gate`, `answers`) are part 2 and answer with exit 1.

Exit status: 0 done, 1 error before any call or write, 2 check failures (`archdef check`), 4 a stage stopped on a call that
failed twice or could not be split further (part 2).
"""
import argparse
import sys
from pathlib import Path

from archdef import config as C
from archdef import modelio as M
from archdef.checks import runner
from archdef.common import DEFAULT_PROTECTED, Refused, Writer, load_yaml, project_allowed
from archdef.generators import compare as GC
from archdef.generators import listings, spec as GS, views as GV

SCHEMAS = Path(__file__).resolve().parent / "schemas"
PART2 = ("config", "inputs", "place", "run", "gate", "answers")


def cmd_check(a):
    rep = runner.run(a.graph, tree=a.tree, context=a.context, regs=a.regs, spec=a.spec, spec_trace=a.spec_trace,
                     spec_schema=a.spec_schema or (SCHEMAS / "plm-spec.schema.json" if a.spec else None),
                     passages=a.passages, views=a.views, markdown=a.markdown, selection=a.selection, doubts=a.doubts,
                     ledger=a.ledger,
                     passage_ids=[p.get("id") for p in (load_yaml(a.passages).get("passages") or [])] if (a.ledger and a.passages) else [],
                     ruling_ids=[r.get("id") for r in (load_yaml(a.rulings).get("rulings") or [])] if a.rulings else [],
                     applied=a.applied, config=C.load(a.config) if a.config else None)
    print("\n".join(rep.lines()))
    if a.failures_out:
        Path(a.failures_out).write_text(rep.failures_file(), encoding="utf-8")
    return 2 if rep.failed else 0


def _writer(a):
    allowed = project_allowed(a.thread, a.spec_pattern.replace("{module}", "*") + "/*")
    return Writer(a.out, allowed, DEFAULT_PROTECTED)


def cmd_generate(a):
    g = M.load_model(a.graph)
    tree = load_yaml(a.tree)
    items = g["items"]
    ctx = [i for c in a.context for i in M.normalize(load_yaml(c))["items"]]
    w = _writer(a)
    base = f"architecture/{a.thread}"
    empty = GV.generate(GV.Model({"items": items}, tree, [{"items": ctx}] if ctx else (), a.regs), w, f"{base}/views")
    for f in empty:
        print(f"EMPTY VIEW {f}")
    listings.generate(items + ctx, tree, a.regs, w, base)
    for m in tree.get("items", []):
        if m.get("kind") == "element" and m.get("level") == "pl" and m.get("key") and not m.get("instance-of") \
                and m.get("origin") == "developed" and m.get("methods"):
            GS.generate(m["key"], items + ctx, tree, a.regs, w, a.spec_pattern.format(module=m["key"]))
    print(f"generated {len(w.trace)} file(s) under {a.out}; {len(empty)} empty view(s)")
    return 0


def cmd_compare(a):
    items = M.load_model(a.graph)["items"]
    w = Writer(a.out, [f"architecture/{a.thread}/compare/*"], DEFAULT_PROTECTED)
    judg = load_yaml(a.judgements) if a.judgements else {}
    GC.generate(load_yaml(a.pieces), load_yaml(a.outcomes) if a.outcomes else {}, items, w, f"architecture/{a.thread}/compare", judg)
    print(f"comparison written: {', '.join(w.trace)}")
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="archdef", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="the checks of the model, alone (ADA.R55)")
    c.add_argument("graph", nargs="+", help="graph files of the levels, checked together")
    for k in ("tree", "regs", "spec", "spec-trace", "spec-schema", "passages", "views", "markdown", "selection", "doubts",
              "ledger", "rulings", "config", "failures-out"):
        c.add_argument(f"--{k}")
    c.add_argument("--context", action="append", default=[])
    c.add_argument("--applied", action="append", default=[])
    g = sub.add_parser("generate", help="views, spec.yaml with its trace, register access layer listings, software component specifications")
    g.add_argument("graph", nargs="+")
    g.add_argument("--tree", required=True)
    g.add_argument("--regs", required=True)
    g.add_argument("--out", required=True)
    g.add_argument("--thread", required=True)
    g.add_argument("--spec-pattern", default="specs/{module}")
    g.add_argument("--context", action="append", default=[])
    m = sub.add_parser("compare", help="the comparison with the existing design")
    m.add_argument("graph", nargs="+")
    for k in ("pieces", "out", "thread"):
        m.add_argument(f"--{k}", required=True)
    m.add_argument("--outcomes")
    m.add_argument("--judgements")
    for name in PART2:
        sub.add_parser(name, help="part 2 of the build").add_argument("rest", nargs="*")
    return ap


def main(argv=None):
    a = build_parser().parse_args(argv)
    if a.cmd in PART2:
        print(f"archdef {a.cmd}: not built yet (part 2 of increment I3a)", file=sys.stderr)
        return 1
    try:
        return {"check": cmd_check, "generate": cmd_generate, "compare": cmd_compare}[a.cmd](a)
    except (Refused, FileNotFoundError, ValueError) as e:
        print(f"archdef {a.cmd}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
