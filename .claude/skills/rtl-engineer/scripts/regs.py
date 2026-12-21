"""Register generation by the company register flow (RTL §1: the register block is generated, never written).

Generation is the default for a module with registers (`regs/*.yaml` in its specification). A hand-written block is
refused unless `modules.<m>.regs.hand_written` cites the answer that allows it (`basis`). The flow runs by configured
paths only (`pl/config.yaml`): `tools.reg_generator`, the roles `rules.reg_common` (the common register folder) and
`rules.reg_control` (the design's control-file template), and the commands of `reg_flow`. It runs on a copy, never in
a company checkout: `pl/<m>/gen/regs/flow/` mirrors the layout of the control template's checkout (the template's
folder copied, the common register folder linked at its place, so the relative paths of the company files resolve;
the link is removed at the end). Steps, in the work folder `reg_flow.workdir`:
  1. `to_json`  YAML to JSON, on copies of the specification's register YAMLs (`{yamls}`);
  2. `control`  the control-file build; prints the blocks to install, one per line (none printed: every YAML's stem);
  3. `generate` the generator, with `reg_flow.env` (such as its template-folder variable); its output in `generator.log`;
     the generator may exit 0 on failure, so a line of the log holding a pattern of `reg_flow.errors` fails it,
     and `log_check` (optional) runs on `{log}`;
  4. each block's files (`reg_flow.blocks`, a glob with `{block}`, from the work folder) are installed in
     `pl/<m>/gen/regs/` under the generator's names (`.v` or `.sv`; `reg_flow.suffix` renames the extension), then
     `clean` (optional) runs on each `{file}`.
A module with several register blocks (a block per reset, under a map-only root) installs each block the control
build prints. Result: `checks/regs.json`.
"""
import re
import shlex
import shutil
from pathlib import Path

import common as C

FLOW_KEYS = ("workdir", "to_json", "control", "generate", "errors", "blocks")


def yaml_names(pr):
    return [n for n in pr.spec_list("regs") if n.endswith((".yaml", ".yml"))]


def hand_written(pr):
    """The answer that allows a hand-written register block, or None."""
    return ((pr.mcfg.get("regs") or {}).get("hand_written") or {}).get("basis")


def required(pr):
    """True when the module has registers and no answer allows a hand-written block."""
    return bool(yaml_names(pr)) and not hand_written(pr)


def config_fails(pr):
    """What PLM 1 must write for the flow (empty when the module has no registers or a hand-written block is allowed)."""
    if not required(pr):
        return []
    fails = []
    if not (pr.cfg.get("tools") or {}).get("reg_generator"):
        fails.append("tools.reg_generator: missing (the module has registers: generation is the default)")
    for role in ("reg_common", "reg_control"):
        if not (pr.cfg.get("rules") or {}).get(role):
            fails.append(f"rules.{role}: missing (register flow)")
    flow = pr.cfg.get("reg_flow") or {}
    fails += [f"reg_flow.{k}: missing" for k in FLOW_KEYS if not flow.get(k)]
    return fails


def uarch_fails(pr, ua):
    if not required(pr):
        return []
    if any(e.get("origin") == "generated" for e in ua.get("elements") or []):
        return []
    return ["registers: no element of origin `generated` (the register block comes from the company register "
            "generator; a hand-written block needs an answer in modules.<m>.regs.hand_written)"]


def files(pr):
    """The installed register files: `modules.<m>.regs.files` (default `*.v`, `*.sv`) directly under gen/regs."""
    out = pr.wp("gen", "regs")
    if not out.is_dir():
        return []
    pats = (pr.mcfg.get("regs") or {}).get("files") or ["*.v", "*.sv"]
    return sorted({p for pat in pats for p in out.glob(pat) if p.is_file()})


def check_fails(pr):
    """RTL 1: a module with registers needs its generated block, unless an answer allows a hand-written one."""
    if required(pr) and not files(pr):
        return ["registers: no generated register block under gen/regs (run rtl.py gen; a hand-written block is "
                "refused without an answer in modules.<m>.regs.hand_written)"]
    return []


def unset_vars(text, env):
    """`$NAME` or `${NAME}` references, outside comment lines, that a YAML-to-JSON step with variable substitution
    would blank."""
    body = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    return sorted({v for v in re.findall(r"\$\{?([A-Za-z_]\w*)", body) if v not in env})


def generate(pr, dry=False):
    """Run the flow; returns (installed files, failures). Configuration or tool out of reach: C.Broken."""
    if not yaml_names(pr):
        return [], []
    if hand_written(pr):
        print(f"register generation: not run; hand-written block allowed ({hand_written(pr)})")
        return [], []
    miss = config_fails(pr)
    if miss:
        raise C.Broken("register flow: " + "; ".join(miss))
    flow = pr.cfg["reg_flow"]
    ctl, common = pr.role("reg_control"), pr.role("reg_common")
    root = pr.role_root("reg_control")
    try:
        ctl_rel, common_rel = ctl.parent.relative_to(root), common.relative_to(root)
    except ValueError:
        raise C.Broken(f"rules.reg_common ({common}) and rules.reg_control's folder must lie in the checkout of "
                       f"reg_control ({root}): the control file reaches the common folder by a relative path")
    if not ctl.is_file() or not common.is_dir():
        raise C.Broken(f"register flow: {ctl if not ctl.is_file() else common} not found")
    out = pr.wp("gen", "regs")
    shutil.rmtree(out, ignore_errors=True)
    S = out / "flow"
    shutil.copytree(ctl.parent, S / ctl_rel)
    link = S / common_rel
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(common, target_is_directory=True)
    wd = S / flow["workdir"]
    wd.mkdir(parents=True, exist_ok=True)
    for d in flow.get("dirs") or []:
        (wd / d).mkdir(parents=True, exist_ok=True)
    env = {k: pr.fill(str(v), work=wd) for k, v in (flow.get("env") or {}).items()}
    yamls, fails = [], []
    (S / "yaml").mkdir()
    for n in yaml_names(pr):
        txt = pr.spec_file(f"regs/{n}") or ""
        bad = unset_vars(txt, env)
        if bad:
            fails.append(f"regs/{n}: variables {', '.join(bad)} not set in reg_flow.env (would be blanked)")
        (S / "yaml" / n).write_text(txt)
        yamls.append(S / "yaml" / n)
    if fails:
        return [], fails
    log = wd / "generator.log"
    kw = {"yamls": " ".join(shlex.quote(str(y)) for y in yamls), "control": S / ctl_rel / ctl.name, "work": wd,
          "log": log}
    logs = pr.checks / "gen"
    logs.mkdir(exist_ok=True)
    try:
        for step, lg in (("to_json", logs / "regs-json.log"), ("control", logs / "regs-control.log"),
                         ("generate", log)):
            rc = C.run(pr.fill(flow[step], **kw), cwd=wd, log=lg, env=env, dry=dry)
            if rc not in (0, None):
                return [], [f"{step}: exit {rc} ({lg})"]
        if dry:
            return [], []
        blocks = [x for x in (logs / "regs-control.log").read_text().split() if re.fullmatch(r"\w+", x)]
        blocks = blocks or [Path(y).stem for y in yamls]
        errs = [ln.strip() for ln in log.read_text(errors="replace").splitlines() if any(p in ln for p in flow["errors"])]
        fails += [f"generator log: {e}" for e in errs[:20]]
        if flow.get("log_check"):
            rc = C.run(pr.fill(flow["log_check"], **kw), cwd=wd, log=logs / "regs-logcheck.log", env=env)
            if rc:
                fails.append(f"log_check: exit {rc} ({logs / 'regs-logcheck.log'})")
        if fails:
            return [], fails
        installed = []
        for b in blocks:
            found = sorted(p for p in wd.glob(flow["blocks"].format(block=b)) if p.is_file())
            if not found:
                fails.append(f"block {b}: no file matching {flow['blocks'].format(block=b)}")
            for p in found:
                dst = out / (p.stem + flow["suffix"] if flow.get("suffix") else p.name)
                shutil.copyfile(p, dst)
                if flow.get("clean"):
                    rc = C.run(pr.fill(flow["clean"], file=dst, **kw), cwd=wd, log=logs / "regs-clean.log", env=env)
                    if rc:
                        fails.append(f"clean {dst.name}: exit {rc}")
                installed.append(dst)
        return installed, fails
    finally:
        if link.is_symlink():
            link.unlink()


def cmd(pr, a):
    """`rtl.py gen` (and `gen --regs` alone, in PLM 2): the register step and its result `checks/regs.json`."""
    if not yaml_names(pr):
        return 0
    installed, fails = generate(pr, getattr(a, "dry_run", False))
    if getattr(a, "dry_run", False):
        return 0
    rel = [str(p.relative_to(pr.dir)) for p in installed]
    verdict = "pass" if not fails and (installed or hand_written(pr)) else "fail"
    if verdict == "fail" and not fails:
        fails = ["no register file installed"]
    print(f"register generation: {len(installed)} files under gen/regs")
    return C.write_result(pr, "regs", verdict, fails, {"files": rel, "hand_written": hand_written(pr)})
