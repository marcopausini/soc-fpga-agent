"""The check runner and its registry (specification §3.3, SYRA.R32).

A check is a function of a `Context` that returns its findings; it is registered under its name and the work
product it checks (`graph`, `passages`, `issues`, `tree`, `areas`, `call`):

    from syr.checks import Finding, check

    @check("graph.dangling", "graph")
    def dangling(ctx):
        return [Finding("graph.dangling", "…", item="ABCDEF")]

`run(product, ctx)` runs the checks of a work product in registry order, holds the findings that an open issue
holds (SYRA.R217) and returns them; `report()` prints `OK <check>`, or one `FAIL <check>: <detail>` or
`HELD <check>: <detail> (<issue>)` per finding, and information as `INFO <check>: <detail>`; `exit_code()` gives
exit 2 when any finding is a failure (SYRA.R18). No check is registered here: the checks of §3.3 register in modules
of this package, imported by `load_checks()`.

Holding (SYRA.R217): a finding is `HELD` when it is on an item that an open issue concerns (an issue item of the
issue file whose number is open, SYRA.R70, SYRA-05), on a passage, a section or an area that the row of an open
issue names (`issues.ref`, SYRA.R216, SYRA.R186). An `INFO` finding is never held.
"""
import importlib
import pkgutil
from dataclasses import dataclass, field

from syr.common import CHECKS, OK

PRODUCTS = ("graph", "passages", "issues", "tree", "areas", "call")
_REGISTRY = {}  # name -> (product, function), in registration order


@dataclass
class Finding:
    check: str
    detail: str
    info: bool = False
    item: str = None        # identifier of the item the finding is on
    items: list = field(default_factory=list)  # further items it is on
    passage: str = None     # identifier of a passage
    section: str = None
    area: str = None
    key: str = None         # key of a reply item (call checks)
    held_by: str = None     # the open issue that holds it (SYRA.R217)

    @property
    def failure(self):
        return not self.info and not self.held_by

    def line(self):
        if self.info:
            return f"INFO {self.check}: {self.detail}"
        if self.held_by:
            return f"HELD {self.check}: {self.detail} ({self.held_by})"
        return f"FAIL {self.check}: {self.detail}"


def check(name, product):
    """Register a check function under its name and work product."""
    if product not in PRODUCTS:
        raise ValueError(f"unknown work product {product}")

    def deco(fn):
        _REGISTRY[name] = (product, fn)
        return fn

    return deco


def registered(product=None):
    """The names of the registered checks, of a work product or of all, in registration order."""
    return [n for n, (p, _) in _REGISTRY.items() if product is None or p == product]


def load_checks():
    """Import every module of this package, so that its checks register."""
    for m in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{m.name}")


class Context:
    """What the checks read: the store, the configuration, the issues (an `issues.IssueBook`), and any other value
    a caller gives (`extra`, read as attributes: `ctx.reply`, `ctx.request`, …)."""

    def __init__(self, store, book=None, **extra):
        self.store, self.cfg, self.book = store, store.cfg, book
        self.__dict__.update(extra)
        self._cache = {}

    def graph(self, rel):
        """A configured graph file (cached), or None where not yet written."""
        if rel not in self._cache:
            self._cache[rel] = self.store.read_graph(rel)
        return self._cache[rel]

    def graphs(self):
        """{rel: data} of the configured graph files that exist, in the configured order."""
        return {r: g for r in self.store.graph_files() if (g := self.graph(r)) is not None}


def held_index(ctx):
    """{(kind, value): issue number} of what open issues hold (SYRA.R217): items that an issue item with an open number
    concerns (`("item", id)`), and the passages, sections and areas the rows of open issues name."""
    book = ctx.book
    if book is None:
        return {}
    out = {}
    issues_file = ctx.cfg["graph"]["issues"]
    g = ctx.graph(issues_file) or {}
    for it in g.get("issues") or []:
        num = it.get("iss")
        if num and book.is_open(num):
            for c in it.get("concerns") or []:
                out.setdefault(("item", str(c)), num)
    for k, num in book.named().items():
        out.setdefault(k, num)
    return out


def hold(findings, index):
    """Set `held_by` on each failure that an open issue holds (SYRA.R217)."""
    for f in findings:
        if f.info:
            continue
        for k in [("item", f.item), *(("item", i) for i in f.items), ("passage", f.passage), ("section", f.section),
                  ("area", f.area)]:
            if k[1] is not None and k in index:
                f.held_by = index[k]
                break
    return findings


def run(product, ctx, names=None):
    """Run the registered checks of a work product (or the checks named), in registry order, and hold the findings
    that open issues hold. Returns (names run, findings)."""
    todo = [n for n in registered(product) if names is None or n in names]
    findings = []
    for n in todo:
        findings += list(_REGISTRY[n][1](ctx) or [])
    return todo, hold(findings, held_index(ctx))


def report(names, findings):
    """The output lines of SYRA.R32's format: per check, `OK <check>` when it has no finding other than information,
    else its findings; information as `INFO`."""
    out = []
    for n in names:
        fs = [f for f in findings if f.check == n]
        out += [f.line() for f in fs if not f.info]
        if not any(not f.info for f in fs):
            out.append(f"OK {n}")
        out += [f.line() for f in fs if f.info]
    other = [f for f in findings if f.check not in names]
    out += [f.line() for f in other]
    return "\n".join(out) + ("\n" if out else "")


def failures(findings):
    return [f for f in findings if f.failure]


def exit_code(findings):
    """SYRA.R18: 2 when any finding is a failure, else 0."""
    return CHECKS if failures(findings) else OK
