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

Provenance: the command layout of `tools/syr/syr/cli.py` (argparse, `Stop` to an exit status), written for this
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


def g1_applied(cfg, store):
    """ADA.R42: the G1 answers applied, with the approval row (a stand-in's, marked, in evaluation mode)."""
    led = store.read(LY.Layout(cfg).applied("g1"))
    if not led:
        return "the answers of G1 are not applied"
    d = load_yaml(led, text=True) or {}
    appr = d.get("approval") or {}
    if not appr:
        return "the G1 answers file holds no approval of the gate"
    if cfg.evaluation and appr.get("by") != "stand-in":
        return "in evaluation mode the approval row of G1 is a stand-in's, marked as such"
    if not cfg.evaluation and appr.get("by") != "project-authority":
        return "the G1 answers file holds no approval of the project authority"
    return None


def start(a, command):
    """The common start of a command that issues calls: configuration, run mode, run folder, issuer."""
    from archdef import calls as K, config as CF
    cfg = CF.require(a.project, a.out, getattr(a, "config", None))
    project_run = a.out is None and not getattr(a, "evaluation", False)
    if project_run and cfg["method"]["status"] != "approved":
        raise Stop(f"the method revision {cfg['method']['revision']} is {cfg['method']['status']}: no project run "
                   "(ADA.R94)")
    if project_run:
        from archdef import gitops
        gitops.require_branch(cfg, command)
    store = Store(a.project, cfg, a.out)
    run = K.RunFolder(cfg.calls_dir(), cfg.thread, command, cfg.get("seed"), fresh=getattr(a, "fresh", False))
    b = K.Backends.from_option(getattr(a, "backend", None) or "cli")
    iss = K.Issuer(run, cfg, b, command, "archdef " + " ".join(sys.argv[1:]) + f" (run {run.run_id})",
                   dry=getattr(a, "dry_run", False), echo=print)
    return cfg, store, run, iss, project_run


def trailer(cfg, run, iss):
    """ADA.R95: the run id, the driver's Git revision, the SHA-256 of each prompt, the model, the effort, the seed, the
    summed tokens of the event's calls and the path of its run folder."""
    import subprocess
    from archdef.common import PKG, sha256_text
    rev = subprocess.run(["git", "-C", str(PKG), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    prompts = " ".join(f"{p.stem}={sha256_text(p.read_text(encoding='utf-8'))[:12]}"
                       for p in sorted((PKG / "prompts").glob("*.md")))
    return {"Archdef-Run": run.run_id, "Archdef-Driver": rev or "unknown", "Archdef-Prompts": prompts,
            "Archdef-Model": json.dumps(cfg.get("model") or {}, sort_keys=True),
            "Archdef-Effort": json.dumps(cfg.get("effort") or {}, sort_keys=True), "Archdef-Seed": str(cfg.get("seed")),
            "Archdef-Tokens": str(iss.logged()), "Archdef-Run-Folder": str(run.dir)}


def commit_event(cfg, store, run, iss, event, project_run):
    """ADA.R95: in a project run, one commit of the files the driver event wrote, and only those."""
    if not project_run or iss.dry:
        return None
    from archdef import gitops
    rels = sorted({rel for rel, _ in store.trace})
    sha = gitops.commit(cfg, rels, event, trailer(cfg, run, iss))
    if sha:
        print(f"commit: {sha[:12]} {event} ({len(rels)} files)")
    return sha


def finish(run, iss, lines, store=None):
    o = [f"# Summary: {run.run_id}", ""] + lines + iss.summary_lines()
    if iss.dry:
        o.append(f"- Dry run: expected summed tokens {iss.dry_summary()} (an estimate; dry-run/sizes.json)")
    (run.dir / "summary.md").write_text("\n".join(o) + "\n", encoding="utf-8")
    if not iss.dry:
        run.finish()
    print(f"summary: {run.dir / 'summary.md'}")


def cmd_run(a):
    from archdef import levels as LV
    cfg, store, run, iss, project_run = start(a, f"run-{a.level}")
    if a.level in ("pl", "ps"):
        why = g1_applied(cfg, store)
        if why:
            raise Stop(f"archdef run {a.level} refused: {why} (ADA.R42)")
    lv = LV.Level(cfg, store, iss, a.level, project_run=project_run)
    try:
        rep = lv.run(start=a.from_stage, only=a.only or None)
        finish(run, iss, [f"- Level {a.level}: stages {', '.join(rep) or 'none (all recorded)'}"] +
               [f"- {k}: {v}" for k, v in rep.items()])
        commit_event(cfg, store, run, iss, f"run {a.level} ({run.run_id})", project_run)   # before the release
    finally:
        lv.release()                       # after the level's last driver event (ADA.R120)
    return OK


def cmd_place(a):
    from archdef import place as PL
    cfg, store, run, iss, project_run = start(a, "place")
    rep = PL.Placement(cfg, store, iss, project_run=project_run).run()
    finish(run, iss, [f"- Placement: {rep}", "- The sample for the lead's reading: "
                      f"{LY.Layout(cfg).placement('sample.yaml')} (ADA.R39, ADA.R89)"])
    commit_event(cfg, store, run, iss, f"place ({run.run_id})", project_run)
    return OK


def cmd_gate(a):
    from archdef import answers as AN, gate as G
    gname = G.norm_gate(a.gate)
    cfg, store, run, iss, project_run = start(a, "gate")
    gt = G.Gate(cfg, store, iss, gname, project_run=project_run)
    with AN.Lock(cfg):
        rep = gt.run()
    finish(run, iss, [f"- Gate {gname.upper()}: {rep['doubts']} doubts, {rep['withdrawn']} withdrawn, "
                      f"{rep['notes']} notes"] + gt.lines + gt.warnings)
    for w in gt.warnings:
        print(w)
    commit_event(cfg, store, run, iss, f"gate {gname.upper()} ({run.run_id})", project_run)
    return OK


def cmd_answers(a):
    from archdef import answers as AN
    if a.gate.lower() == "g1-proposals":
        cfg, store, run, iss, project_run = start(a, "answers")
        rep = AN.apply_proposals(cfg, store, run, project_run)
        finish(run, iss, [f"- G1 proposals: syr {rep['syr']}; requests answered {', '.join(rep['released']) or 'none'};"
                          f" left open {', '.join(rep['left open']) or 'none'} (ADA.R104)"])
        commit_event(cfg, store, run, iss, f"answers G1-proposals ({run.run_id})", project_run)
        return OK
    from archdef import gate as G
    gname = G.norm_gate(a.gate)
    cfg, store, run, iss, project_run = start(a, "answers")
    an = AN.Answers(cfg, store, iss, gname, project_run=project_run)
    rep = an.run()
    finish(run, iss, [f"- Answers of {gname.upper()}: {rep}"] + an.lines + [f"- Refused (ADA.R82): {q}" for q in an.refusals])
    commit_event(cfg, store, run, iss, f"answers {gname.upper()} ({run.run_id})", project_run)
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
    g = sub.add_parser("run")
    g.add_argument("level", choices=("system", "pl", "ps"))
    g.add_argument("--project", default=".")
    g.add_argument("--out")
    g.add_argument("--config", help=cfg_help)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--from", dest="from_stage")
    g.add_argument("--only", nargs="+", default=[])
    g.add_argument("--backend")
    g.add_argument("--fresh", action="store_true", help="a new run folder, not the resume of the last")
    g.add_argument("--evaluation", action="store_true")
    g = sub.add_parser("place")
    g.add_argument("--project", default=".")
    g.add_argument("--out")
    g.add_argument("--config", help=cfg_help)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--from", dest="from_stage")
    g.add_argument("--backend")
    g.add_argument("--fresh", action="store_true")
    g.add_argument("--evaluation", action="store_true")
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
    g = sub.add_parser("gate")
    g.add_argument("gate", help="G1 or G2")
    g.add_argument("--project", default=".")
    g.add_argument("--out")
    g.add_argument("--config", help=cfg_help)
    g.add_argument("--backend")
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--fresh", action="store_true")
    g.add_argument("--evaluation", action="store_true")
    g = sub.add_parser("answers")
    g.add_argument("gate", help="G1, G2 or G1-proposals")
    g.add_argument("--project", default=".")
    g.add_argument("--out")
    g.add_argument("--config", help=cfg_help)
    g.add_argument("--backend")
    g.add_argument("--fresh", action="store_true")
    g.add_argument("--evaluation", action="store_true")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    a.config = getattr(a, "config", None)
    try:
        return {"gate": cmd_gate, "answers": cmd_answers, "run": cmd_run, "place": cmd_place, "config": cmd_config, "inputs": cmd_inputs, "check": cmd_check, "generate": cmd_generate, "compare": cmd_compare}[a.cmd](a)
    except Stop as e:
        print(f"archdef {a.cmd}: {e}", file=sys.stderr)
        return e.code
    except (OSError, ValueError) as e:
        print(f"archdef {a.cmd}: {e}", file=sys.stderr)
        return ERROR


if __name__ == "__main__":
    sys.exit(main())
