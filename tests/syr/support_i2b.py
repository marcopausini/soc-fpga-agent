"""Helpers of the tests of part I2b (import and checks): a stand-in for the function of §3.9 that the import calls
(I2d's `syr.earlier`), the import of the made-up project, the checks run in process. No project content (SYRA.R57)."""
import sys
import types

from syr import checks as C
from syr import forms as F
from syr.issues import IssueBook

ISSUES = "syr/graph/issues.yaml"


def stand_in_earlier(monkeypatch):
    """Put in place of I2d's `syr.earlier` a stand-in for its import function: SYRA.R170 only (each file of
    `earlier.replace` removed, its identifiers that no new file holds reserved), so that the import's checks run on
    the files as they are once the import ends. The tests of §3.9 itself are I2d's."""
    from syr import ids as I
    from syr.importer import EARLIER_HOOK

    def import_earlier(imp):
        st = imp.store
        held = set()
        for rel in [I.PASSAGES, *st.graph_files()]:
            if st.exists(rel):
                held |= set(F.ids_in(st.read_yaml(rel)))
        for rel in (imp.cfg.get("earlier") or {}).get("replace") or []:
            if st.exists(rel):
                I.reserve(st, [(i, rel) for i in F.ids_in(st.read_yaml(rel)) if i not in held], imp.date)
                st.remove(rel)

    mod = types.ModuleType(EARLIER_HOOK[0])
    setattr(mod, EARLIER_HOOK[1], import_earlier)
    monkeypatch.setitem(sys.modules, EARLIER_HOOK[0], mod)
    return mod


def no_earlier(monkeypatch):
    """No `syr.earlier`: the import reports §3.9 as not built."""
    from syr.importer import EARLIER_HOOK
    monkeypatch.setitem(sys.modules, EARLIER_HOOK[0], None)


def run_checks(project, product, names=None, out=None, **extra):
    """The checks of a work product on the project as it is: (findings, report text)."""
    C.load_checks()
    st = project.store(out=out)
    ctx = C.Context(st, book=IssueBook(st), **extra)
    ran, findings = C.run(product, ctx, names)
    return findings, C.report(ran, findings)


def lines(findings, check=None, kind=None):
    """The report lines of the findings of a check: kind `FAIL`, `HELD`, `INFO` or all."""
    out = []
    for f in findings:
        if check and f.check != check:
            continue
        ln = f.line()
        if kind and not ln.startswith(kind + " "):
            continue
        out.append(ln)
    return out


def fails(findings, check=None):
    return lines(findings, check, "FAIL")


def rows_by_sid(project, root=None):
    """{sid: (graph file, row)} of the configured area files."""
    root = root or project.root
    import yaml
    cfg = project.config
    out = {}
    for rel in cfg["graph"]["areas"].values():
        p = root / rel
        if p.is_file():
            for r in (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("rows") or []:
                out[r["sid"]] = (rel, r)
    return out


def import_project(project, monkeypatch, close=True):
    """`syr import` in a project run on the made-up project, with the stand-in of §3.9; with `close`, the issues the
    import raised then closed in the issues list, so that the checks report failures rather than held findings."""
    stand_in_earlier(monkeypatch)
    assert project.syr("import") == 0
    # The adopted graph is gone once the import ends (SYRA.R170), and `config.load` requires it (the I2a defect the
    # report names): the commands after the import run with `adopt.graph` taken out of the configuration.
    project.edit_config(lambda c: c["adopt"].pop("graph", None))
    if close:
        close_import_issues(project)
    return project


def close_import_issues(project):
    text = project.read("syr/issues.md")
    out = [ln.replace("| open |", "| closed |") if "| syr import:" in ln else ln for ln in text.splitlines()]
    project.write("syr/issues.md", "\n".join(out) + "\n")


def edit(project, rel, fn, root=None):
    """Read a YAML file of the project, change it with `fn(data)`, write it back."""
    import yaml
    from syr.common import dump_yaml
    p = (root or project.root) / rel
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    fn(data)
    p.write_text(dump_yaml(data), encoding="utf-8")
    return data


def row(g, sid):
    return next(r for r in g["rows"] if r.get("sid") == sid)


def add_issue_row(project, num, question, status="open", rel="syr/issues.md"):
    text = project.read(rel)
    project.write(rel, text.rstrip("\n") + f"\n| {num} | {question} | test | project authority | {status} | |\n")
