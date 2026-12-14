"""`syr check graph`, `syr check tree <file>`, `syr check areas [--file <proposal>]` (specification §3.1, §3.3): the
checks of a work product run alone, the report printed, exit 2 when a finding is a failure no open issue holds
(SYRA.R18, SYRA.R217), else 0. The command writes no file.

- `graph`: the checks of the graph files, then `issues.number` (issues list and rulings, "run by `syr check graph`"),
  then `passages.schema` (the passage index, whose checks have no command of their own);
- `tree <file>`: the product-tree checks on the file named (a path of the project tree, or a path on disk);
- `areas`: the functional-area checks on the configured `areas` file, or with `--file` on the file named (a proposal
  of iteration 0), the run's `issues.md` beside it read as an issues file (SYRA.R162).
"""
from pathlib import Path

from syr import checks as C
from syr.common import Refused
from syr.issues import IssueBook
from syr.store import norm


def _rel(store, path):
    """A path given on the command line as a path of the project tree where it is one, else as an absolute path."""
    p = Path(path)
    for root in [store.out, store.project]:
        if root is None:
            continue
        try:
            return p.resolve().relative_to(root).as_posix() if p.is_absolute() else norm(path)
        except ValueError:
            continue
    return str(p.resolve())


def run_check(ctx):
    """The handler of `syr check` (`cli.COMMANDS`)."""
    a, store = ctx.args, ctx.store
    C.load_checks()
    if a.product == "graph":
        cctx = C.Context(store, book=IssueBook(store))
        names, findings = [], []
        for product in ("graph", "issues", "passages"):
            n, f = C.run(product, cctx)
            names += n
            findings += f
    elif a.product == "tree":
        rel = _rel(store, a.target)
        cctx = C.Context(store, book=IssueBook(store), tree_file=rel)
        names, findings = C.run("tree", cctx)
    else:
        extra = []
        rel = None
        if a.file:
            rel = _rel(store, a.file)
            if not Path(rel).is_absolute():
                beside = (Path(rel).parent / "issues.md").as_posix()
                extra = [beside]
        elif a.target:
            raise Refused("usage: syr check areas [--file <proposal>]")
        cctx = C.Context(store, book=IssueBook(store, extra=extra), areas_file=rel)
        names, findings = C.run("areas", cctx)
    print(C.report(names, findings), end="")
    return C.exit_code(findings)
