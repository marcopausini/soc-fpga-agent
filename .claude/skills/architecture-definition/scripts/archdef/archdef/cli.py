"""`archdef`: the commands of specification §3.1 (ADA.R16). Part 1 of I3a offers `check`, `generate` and `compare`;
the other commands (`config`, `inputs`, `place`, `run`, `gate`, `answers`) are part 2 and stop with exit 1.

  archdef check [<graph file> ...] [--inputs F ...] [--tree F] [--additions F ...] [--regs DIR] [--spec F ...]
                [--plm-schema F] [--views DIR] [--doubts F ...] [--statements F] [--pieces F] [--applied F ...]
                [--hand DIR ...] [--pointer-document NAME ...] [--only RULE ...] [--project DIR]
      The checks of §3.6 on the model, runnable alone. With `--project`, every input not given is read from the
      project's configuration (`--config`) and the paths of its `layout`. The trace file of a `spec.yaml` is the
      sibling `spec.trace.yaml`. Exit 0 every rule passes or is held; 2 a rule fails; 1 an input cannot be read.
  archdef generate --project DIR [--out DIR] [--config FILE]
      Views, `spec.yaml` with its trace file per developed PL module, register access layer listings, software
      component specifications (§3.7), written through the write guard (ADA.R4, ADA.R5).
  archdef compare --project DIR [--out DIR] [--config FILE]
      The comparison with the existing design (ADA.R68).
Every command takes `--config <project-relative path>`, the configuration file (default `layout.CONFIG`); the paths it
writes are those of the configuration's `layout` (`archdef/layout.py`).

Provenance: the command layout of `.claude/skills/requirements-engineer/scripts/syr/syr/cli.py` (argparse, `Stop` to an exit status), written for this
package; `trial/graph_check.py` `main` for the options of `check`.
"""
import argparse
import json
import sys
from pathlib import Path

from archdef import compare as C, layout as LY
from archdef.checks import run as CR
from archdef.common import CHECKS, ERROR, OK, Stop, dump_yaml, load_yaml
from archdef.generate import listings, spec as S, views as V
from archdef.model import Model
from archdef.store import Store



def config(project, rel=None):
    p = Path(project) / (rel or LY.CONFIG)
    if not p.is_file():
        raise Stop(f"no configuration at {p}")
    d = load_yaml(p) or {}
    errs = LY.errors(d)
    if errs:
        raise Stop(f"configuration {p}: the field layout is refused (ADA.R11): " + "; ".join(errs))
    return d


def thread(cfg):
    return (cfg.get("thread") or {}).get("name")


def eff_path(project, out, rel):
    """A file the driver writes, read under `--out` where written there, else in the project (ADA.R4, §2.3)."""
    for b in ([Path(out)] if out else []) + [Path(project)]:
        if (b / rel).exists():
            return b / rel
    return None


def eff_glob(project, out, reldir, pattern):
    """The files of a folder the driver writes: those under `--out` and those of the project the run folder lacks."""
    found = {}
    for b in [Path(project)] + ([Path(out)] if out else []):
        d = b / reldir
        if d.is_dir():
            found.update({p.name: p for p in d.glob(pattern)})
    return [found[n] for n in sorted(found)]


def project_files(project, cfg, out=None):
    """The files of the model of the thread in a project (specification §2.3); with `out`, each one the driver wrote
    there is the one under `--out`."""
    root, lay = Path(project), LY.Layout(cfg)
    graphs = [eff_path(root, out, lay.graph(lv)) for lv in ("system", "pl", "ps")]
    adds = eff_path(root, out, lay.graph("tree"))
    inputs = [p for p in eff_glob(root, out, lay.inputs(), "*.yaml") if p.name != "manifest.yaml"]
    return ([g for g in graphs if g], inputs, root / cfg["tree"] if cfg.get("tree") else None,
            [adds] if adds else [])


def spec_dir(cfg, key):
    return LY.spec_dir(cfg, key)


def project_model(project, cfg, out=None):
    graphs, inputs, tree, adds = project_files(project, cfg, out)
    return Model.load(graphs, inputs, tree, adds)


def read_specs(paths):
    out = []
    for p in paths:
        p = Path(p)
        tr = p.with_name(p.stem + ".trace.yaml")
        out.append((str(p), load_yaml(p) or {}, load_yaml(tr) if tr.is_file() else {}))
    return out


def cmd_check(a):
    cfg = config(a.project, a.config) if a.project else {}
    root = Path(a.project) if a.project else None
    lay = LY.Layout(cfg)
    graphs, inputs, tree, adds = a.graphs, a.inputs, a.tree, a.additions
    if root is not None:
        pg, pi, pt, pa = project_files(root, cfg, a.out)
        graphs, inputs, tree, adds = graphs or pg, inputs or pi, tree or pt, adds or pa
    if not graphs and not inputs:
        raise Stop("no graph file and no input file to check")
    m = Model.load(graphs, inputs, tree, adds)
    regs = Path(a.regs) if a.regs else root
    specs = a.spec
    if not specs and root is not None:
        specs = [eff_path(root, a.out, spec_dir(cfg, k) + "/spec.yaml") for k in S.modules(m, cfg)]
        specs = [s for s in specs if s is not None]
    plm = a.plm_schema or (root / cfg["plm_schema"] if root is not None and cfg.get("plm_schema") else None)
    def opt(given, rel):
        if given:
            return Path(given)
        return eff_path(root, a.out, rel) if root is not None else None

    views = opt(a.views, lay.views())
    statements = opt(a.statements, lay.ledger("design-statements.yaml"))
    pieces = opt(a.pieces, lay.placement("pieces.yaml"))
    doubts = a.doubts or (eff_glob(root, a.out, lay.folder("gate"), "*-doubts.yaml") if root is not None else [])
    applied = a.applied or (eff_glob(root, a.out, lay.folder("ledgers"), "applied-*.yaml")
                            if root is not None else [])
    inp = CR.Inputs(model=m, regs_root=regs, specs=read_specs(specs),
                    plm_schema=json.loads(Path(plm).read_text(encoding="utf-8")) if plm else None,
                    views_dir=views, doubts=[(str(d), load_yaml(d) or {}) for d in doubts],
                    statements=load_yaml(statements) if statements else None,
                    pieces=load_yaml(pieces) if pieces else None,
                    applied=[load_yaml(x) or {} for x in applied] if applied else None,
                    hand_dirs=[Path(h) for h in a.hand], pointer_documents=list(a.pointer_document))
    res = CR.run(inp, only=set(a.only) if a.only else None)
    sys.stdout.write(CR.report(res))
    return CHECKS if CR.failing_rules(res) else OK


def check_inputs(project, cfg, out=None):
    """The inputs of the checks of a project, each file read under `--out` where written there (ADA.R55)."""
    root, lay = Path(project), LY.Layout(cfg)

    def eff(rel):
        for b in ([Path(out)] if out else []) + [root]:
            if (b / rel).exists():
                return b / rel
        return None
    graphs = [p for p in (eff(lay.graph(lv)) for lv in ("system", "pl", "ps")) if p]
    inputs = [p for p in [eff(lay.input_form())] if p]
    adds = [p for p in [eff(lay.graph("tree"))] if p]
    m = Model.load(graphs, inputs, root / cfg["tree"], adds)
    specs = [p for p in (eff(spec_dir(cfg, k) + "/spec.yaml") for k in S.modules(m, cfg)) if p]
    st, pc = eff(lay.ledger("design-statements.yaml")), eff(lay.placement("pieces.yaml"))
    return CR.Inputs(model=m, regs_root=root, specs=read_specs(specs),
                     plm_schema=json.loads((root / cfg["plm_schema"]).read_text(encoding="utf-8")),
                     views_dir=eff(lay.views()),
                     doubts=[(str(d), load_yaml(d) or {}) for d in eff_glob(root, out, lay.folder("gate"), "*-doubts.yaml")],
                     statements=load_yaml(st) if st else None, pieces=load_yaml(pc) if pc else None,
                     applied=[load_yaml(x) or {} for x in eff_glob(root, out, lay.folder("ledgers"), "applied-*.yaml")] or None)


def generate_all(project, cfg, out=None, store=None):
    """Writes every generated work product of the thread; -> the Store (its `trace` the file-write trace). `store`: the
    command's own, so that its commit holds the generated files (ADA.R95)."""
    m = check_inputs(project, cfg, out).model
    store = store or Store(project, cfg, out)
    lay = LY.Layout(cfg)
    V.write(m, store, lay.views())
    plm = json.loads((Path(project) / cfg["plm_schema"]).read_text(encoding="utf-8")) if cfg.get("plm_schema") else None
    for key in S.modules(m, cfg):
        spec, trace = S.generate(m, key, plm)
        d = spec_dir(cfg, key)
        store.write(f"{d}/spec.yaml", dump_yaml(spec))
        store.write(f"{d}/spec.trace.yaml", dump_yaml(trace))
        store.write(lay.ral(key), listings.ral_listing(m, key, Path(project)))
    for cid in listings.ps_components(m):
        name = m.tree.by[cid].get("key") or cid
        store.write(lay.swc(name), listings.swc_spec(m, cid))
    return store


def cmd_generate(a):
    cfg = config(a.project, a.config)
    store = generate_all(a.project, cfg, a.out)
    for rel, sha in store.trace:
        print(f"wrote {rel} {sha[:12]}")
    return OK


def cmd_compare(a):
    cfg = config(a.project, a.config)
    rel = LY.Layout(cfg).placement("pieces.yaml")
    p = eff_path(a.project, a.out, rel)      # written by `place`, under --out
    if p is None or not p.is_file():
        raise Stop(f"no selection of the existing design at {Path(a.out or a.project) / rel}")
    store = Store(a.project, cfg, a.out)
    rel = C.write(store, load_yaml(p), project_model(a.project, cfg, a.out))
    print(f"wrote {rel}")
    if a.out is None and (Path(a.project) / ".git").exists():          # a project run: one commit (ADA.R95)
        from archdef import config as CF, gitops
        from archdef.common import PKG, sha256_text
        import subprocess
        c = CF.Config(a.project, cfg, None)
        rev = subprocess.run(["git", "-C", str(PKG), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        gitops.commit(c, sorted({r for r, _ in store.trace}), "compare", {
            "Archdef-Run": "compare", "Archdef-Driver": rev or "unknown", "Archdef-Prompts": "none (no call)",
            "Archdef-Model": "none", "Archdef-Effort": "none", "Archdef-Seed": str(cfg.get("seed")),
            "Archdef-Tokens": "0", "Archdef-Run-Folder": "none"})
    return OK


def cmd_config(a):
    from archdef import config as CF
    if not a.check:
        raise Stop("archdef config: give --check")
    cfg = CF.require(a.project, a.out, a.config)
    print(f"configuration of {cfg.thread}: valid; paths exist; inputs unchanged; call records outside the work tree")
    return OK


def cmd_inputs(a):
    from archdef import config as CF, inputs as IN
    cfg = CF.Config(a.project, CF.load(a.project, a.config), a.out)
    fails = [f for f in CF.check(cfg) if not f.startswith("input ")]   # the SYR files are read again here
    if fails:
        raise Stop("configuration check failed (ADA.R11, ADA.R8):\n  " + "\n  ".join(fails))
    store = Store(a.project, cfg, a.out)
    form, paths, summary, left = IN.run(cfg, store, project_run=a.out is None and not a.evaluation)
    n = sum(len(x["rows"]) for x in form["areas"])
    print(f"wrote the input form: {n} stated requirements, {len(form['issues'])} issues, "
          f"{len(form['parameters'])} parameters, {len(form['passages'])} passage records (reader {cfg['syr']['reader']})")
    if summary:
        print(f"reader {cfg['syr']['reader']}: {IN.summary_line(summary)}; details in the manifest")
    if left:                                           # CA-17: nothing left out silently
        print(f"{len(left)} items rejected at their items gate of SYR left out of the input form (listed in the "
              "manifest, `left out`): " + ", ".join(f"{x['id']} (row {x['sid'] or x['row']})" for x in left))
    return OK


def parser():
    ap = argparse.ArgumentParser(prog="archdef", description="Architecture definition of the SoC-FPGA agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    cfg_help = f"the configuration file, relative to the project (default {LY.CONFIG})"
    c = sub.add_parser("check", help="the checks of the model (ADA.R55)")
    c.add_argument("graphs", nargs="*", help="graph files (level files)")
    c.add_argument("--project")
    c.add_argument("--inputs", nargs="+", default=[])
    c.add_argument("--tree")
    c.add_argument("--additions", nargs="+", default=[])
    c.add_argument("--regs", help="the folder register references are relative to")
    c.add_argument("--spec", nargs="+", default=[], help="spec.yaml files; the trace file is the sibling spec.trace.yaml")
    c.add_argument("--plm-schema")
    c.add_argument("--views")
    c.add_argument("--doubts", nargs="+", default=[])
    c.add_argument("--statements")
    c.add_argument("--pieces")
    c.add_argument("--applied", nargs="+", default=[])
    c.add_argument("--hand", nargs="+", default=[], help="folders of hand-written Markdown (Fact stated twice)")
    c.add_argument("--pointer-document", nargs="+", default=[])
    c.add_argument("--only", nargs="+", default=[])
    c.add_argument("--out")
    c.add_argument("--config", help=cfg_help)
    g = sub.add_parser("inputs")
    g.add_argument("--project", default=".")
    g.add_argument("--out")
    g.add_argument("--config", help=cfg_help)
    g.add_argument("--evaluation", action="store_true", help="evaluation mode in place (tests): no gating")
    g = sub.add_parser("config")
    g.add_argument("--check", action="store_true")
    g.add_argument("--project", default=".")
    g.add_argument("--out")
    g.add_argument("--config", help=cfg_help)
    for name in ("generate", "compare"):
        g = sub.add_parser(name)
        g.add_argument("--project", required=True)
        g.add_argument("--out")
        g.add_argument("--config", help=cfg_help)
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    a.config = getattr(a, "config", None)
    try:
        return {"config": cmd_config, "inputs": cmd_inputs, "check": cmd_check, "generate": cmd_generate, "compare": cmd_compare}[a.cmd](a)
    except Stop as e:
        print(f"archdef {a.cmd}: {e}", file=sys.stderr)
        return e.code
    except (OSError, ValueError) as e:
        print(f"archdef {a.cmd}: {e}", file=sys.stderr)
        return ERROR


if __name__ == "__main__":
    sys.exit(main())
