"""`syr`: the commands of the driver (specification §3.1, SYRA.R18).

Exit statuses: 0 done, 1 error, 2 check failures (`syr check`), 3 stopped at a bound, 4 stopped on a failed or cut
call. Every command takes `--project <workspace>` and an optional `--out <folder>` (SYRA.R2).
"""
import argparse
import json
import re
import sys
from pathlib import Path

from syr import checks as C
from syr import config as CF
from syr import packet as PK
from syr.adapter import Backends, load_calls_map
from syr.common import CHECKS, ERROR, OK, Refused, Stop, dump_json, load_yaml, write


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused(f"usage: {message}")


def parser():
    ap = _Parser(prog="syr", description="Driver of the SYR method: calls, checks, views, answers, border builds.")
    sub = ap.add_subparsers(dest="command", metavar="<command>", parser_class=_Parser)

    def cmd(name, help_):
        p = sub.add_parser(name, help=help_, description=help_)
        p.add_argument("--project", default=".", help="the project workspace (default: the current folder)")
        p.add_argument("--out", help="write the files of the run under this folder; the project is only read")
        return p

    def backend(p):
        p.add_argument("--backend", choices=["cli", "replay", "fake"], default="cli", help="call backend (SYRA.R17)")
        p.add_argument("--calls", help="replay map or fake script: YAML, `calls:` call name -> entry")

    p = cmd("config", "Validate the project configuration (SYRA.R6)")
    p.add_argument("--check", action="store_true", required=True)
    p = cmd("chapter", "Run chapter <n> from its packet to its review page (§3.2)")
    p.add_argument("n")
    p.add_argument("--dry-run", action="store_true", help="run up to the first call; write its request and the input sizes")
    p.add_argument("--from", dest="from_stage", help="discard this stage and those after it, then run")
    backend(p)
    p = cmd("review", "Write the views and the review page of chapter <n> again from its graph file (§3.4)")
    p.add_argument("n")
    p = cmd("answers", "Apply the answers file of a gate (§3.5)")
    p.add_argument("gate")
    backend(p)
    p = cmd("check", "Run the checks of a work product (§3.3): graph <n>, tree <file>, areas")
    p.add_argument("product", choices=["graph", "tree", "areas"])
    p.add_argument("target", nargs="?")
    p = cmd("border", "One border build (§3.6)")
    p.add_argument("--form", required=True, choices=["pdf", "markdown"])
    p.add_argument("--build", required=True, type=int)
    backend(p)
    cmd("border-compare", "Compare the border builds (§3.6, evaluation §5)")
    p = cmd("border-diff", "Blocks of the selected pages that differ from another derived folder (SYRA.R61)")
    p.add_argument("--derived", required=True)
    p = cmd("migrate-status", "Replace the status `candidate` by `draft` in a graph file (SYRA.R9)")
    p.add_argument("graph")
    return ap


def backends_of(a, runner, injected=None):
    if injected is not None:
        return injected
    return Backends(a.backend, load_calls_map(a.calls) if a.calls else {}, runner)


def source_sections(cfg, ws):
    ps = PK.source_passages(cfg, ws)
    secs = sorted(PK.section_set(ps), key=lambda s: [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in s.split(".")])
    if any(p["section"] == "0" for p in ps):
        secs.insert(0, "0")
    return secs


def check(a, ws):
    cfg = CF.load(ws, reads=("source",) if a.product != "tree" else ())  # tree.document checks the documents of the tree
    if a.product == "graph":
        if not a.target:
            raise Refused("usage: syr check graph <n>")
        gp = ws.read(Path("syr", "graph", f"{a.target}.yaml"))
        if not gp.is_file():
            raise Refused(f"graph file {gp} not found")
        g = load_yaml(gp) or {}
        pk = PK.build(cfg, ws, a.target)
        f = C.graph_checks(g, PK.graph_context(cfg, ws, a.target, pk))
        names = C.GRAPH_CHECKS
    elif a.product == "tree":
        if not a.target:
            raise Refused("usage: syr check tree <file>")
        tp = Path(a.target) if Path(a.target).is_absolute() else ws.read(a.target)
        tree = load_yaml(tp)
        lists = (load_yaml(ws.read(cfg["lists"])) or {}).get("entries")
        guide = (cfg.get("border") or {}).get("guide")
        from syr.issues import IssueBook
        f = C.tree_checks(tree, {"root": ws.project, "lists": lists, "guide": guide, "book": IssueBook(cfg, ws)})
        names = C.TREE_CHECKS
    else:
        tree = load_yaml(ws.read(cfg["tree"])) or {}
        f = C.areas_checks(ws.read(cfg["areas"]).read_text(encoding="utf-8"), source_sections(cfg, ws),
                           {i.get("id") for i in tree.get("items") or []})
        names = C.AREAS_CHECKS
    sys.stdout.write(C.report(f, names))
    return CHECKS if C.failures(f) else OK


def review(a, ws):
    from syr import views as V
    from syr.common import dump_yaml
    cfg = CF.load(ws)
    rd_rel = Path("syr", "graph", a.n)
    rd = ws.read(rd_rel)
    if not ws.read(Path("syr", "graph", f"{a.n}.yaml")).is_file():
        raise Refused(f"graph file syr/graph/{a.n}.yaml not found")
    run_json = rd / "run.json"
    data = json.loads(run_json.read_text(encoding="utf-8")) if run_json.is_file() else {"seed": cfg.get("seed", 0)}
    ctx = V.load_context(ws, cfg, a.n, rd, data)
    out = ws.write(rd_rel)
    write(out / "views.md", V.views_md(ctx))
    page, qs, sampled = V.review_md(ctx)
    write(out / "review.md", page)
    write(out / "questions.yaml", dump_yaml(qs))
    data["sampled_section"] = sampled
    write(out / "run.json", dump_json(data))
    print(f"views and review page of chapter {a.n} written to {out}")
    return OK


STATUS_LINE = re.compile(r"^(\s*(?:-\s+)?status:\s*)(['\"]?)candidate\2(\s*(?:#.*)?)$")


def migrate(a, ws):
    """SYRA.R9: only the status lines change."""
    src = Path(a.graph) if Path(a.graph).is_absolute() else ws.read(a.graph)
    if not src.is_file():
        raise Refused(f"graph file {a.graph} not found")
    text = src.read_text(encoding="utf-8")
    lines = text.split("\n")
    k = 0
    for i, ln in enumerate(lines):
        m = STATUS_LINE.match(ln)
        if m:
            lines[i] = f"{m.group(1)}draft{m.group(3)}"
            k += 1
    dst = src if Path(a.graph).is_absolute() and not ws.out else ws.write(Path(a.graph).relative_to(ws.project) if Path(a.graph).is_absolute() else a.graph)
    write(dst, "\n".join(lines))
    print(f"{k} status lines changed from candidate to draft in {dst}")
    return OK


def main(argv=None, runner=None, backends=None):
    """The entry point; `runner` is the process runner of the `cli` backend (tests give a stub); `backends`, given
    in process by a test, replaces the backends of `--backend` and `--calls`."""
    try:
        a = parser().parse_args(sys.argv[1:] if argv is None else argv)
        if not a.command:
            parser().print_help()
            return ERROR
        ws = CF.Workspace(a.project, a.out)
        if a.command == "config":
            CF.load(ws, reads=("all",))
            print("OK config")
            return OK
        if a.command == "chapter":
            from syr.chapter import run_chapter
            cfg = CF.load(ws)
            return run_chapter(ws, cfg, a.n, backends_of(a, runner, backends), a.dry_run, a.from_stage)
        if a.command == "review":
            return review(a, ws)
        if a.command == "answers":
            from syr.answers import AnswersRun
            cfg = CF.load(ws)
            return AnswersRun(ws, cfg, a.gate, backends_of(a, runner, backends)).apply()
        if a.command == "check":
            return check(a, ws)
        if a.command == "border":
            from syr.border import run_border
            cfg = CF.load(ws, reads=("source", "border"))
            return run_border(ws, cfg, a.form, a.build, backends_of(a, runner, backends))
        if a.command == "border-compare":
            from syr.border import run_compare
            return run_compare(ws, CF.load(ws, reads=("source", "border")))
        if a.command == "border-diff":
            from syr.border import run_diff
            return run_diff(ws, CF.load(ws, reads=("source", "border")), a.derived)
        if a.command == "migrate-status":
            return migrate(a, ws)
    except Stop as e:
        print(f"syr: {e}", file=sys.stderr)
        return e.code
    return ERROR


if __name__ == "__main__":
    sys.exit(main())
