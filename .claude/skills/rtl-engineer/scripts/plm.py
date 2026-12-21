#!/usr/bin/env python3
"""Checks and generators of PLM (pl-micro-architecture-design/process.md) for one module.

Usage: python3 plm.py <project> <module> <command> [options]
  readiness [--dry-run]   activity 1, §4: specification, reference model, agreement, control rows
  stub                    port-only stub pl/<module>/stub/<module>.sv from spec.yaml (and the µarch's
                          bundles and reset ports once it exists)
  open-cases              activity 2: the combinations each control row must decide (YAML to stdout)
  doc                     activity 2: write the generated tables of uarch/UARCH.md and the gate page
  uarch [--dry-run]       activity 2, §5.2: schema, arithmetic, trace, document, properties, budgets, open cases
  tb [--dry-run]          activity 3, §6: compile against the stub, not vacuous, trace
Exit 0 pass, 2 fail, 1 broken tool or error. Results in pl/<module>/checks/<check>.json.
"""
import argparse
import itertools
import os
import json
import re
import sys
from pathlib import Path

import yaml

import common as C
import regs

DIMS = ["reset", "gap", "reg_write", "frame_end", "saturation"]
SPEC_KEYS = ["parameters", "clocks", "resets", "interfaces", "budgets"]


# ---------------------------------------------------------------- activity 1: input readiness
# the budgets of PLM §2.1 (samples per clock, maximum latency, DSP, LUT, FF, BRAM, part): held by an issue without
# a ruled value, each stops PLM; any other budget held by an issue (e.g. a cycle bound of a control row) is listed only
STOP_BUDGETS = {"DSP", "LUT", "FF", "BRAM", "LATENCY", "PART", "SAMPLES_PER_CLOCK", "SPC"}


def held_fields(spec, prov):
    """Fields whose value is an issue: [(field, issue, provisional value or None, stops PLM without a ruling)]."""
    out = []
    for p in spec.get("parameters") or []:
        if isinstance(p.get("value"), str) and C.ISSUE_RE.match(p["value"]):
            out.append((f"parameter {p['id']}", p["value"], prov.get(p["id"]), True))
    for b in spec.get("budgets") or []:
        if isinstance(b.get("value"), str) and C.ISSUE_RE.match(b["value"]):
            stops = re.sub(r"\W", "_", str(b["id"])).upper() in STOP_BUDGETS
            out.append((f"budget {b['id']}", b["value"], prov.get(b["id"]), stops))
    return out


def reg_list(doc):
    """The registers of a register file: `registers` at the top, or `block.registers` (the company generator's form)."""
    if not isinstance(doc, dict):
        return []
    regs = doc.get("registers")
    if regs is None and isinstance(doc.get("block"), dict):
        regs = doc["block"].get("registers")
    return [r for r in regs or [] if isinstance(r, dict)]


def reg_offset(r):
    v = next((r.get(k) for k in ("offset", "address", "addr") if r.get(k) is not None), None)
    if isinstance(v, str):
        try:
            return int(v, 0)
        except ValueError:
            return None
    return v


def spec_part(spec):
    if spec.get("part"):
        return str(spec["part"])
    for b in spec.get("budgets") or []:
        if str(b.get("id", "")).upper() == "PART" and b.get("value") is not None:
            return str(b["value"])
    return None


def check_config(pr, spec, prov):
    """The configuration PLM 1 writes for every later activity: the part (PLM §2.1, against the specification's),
    the reference model's vector and check commands (PLM 3), the CDC script (RTL §4.2), JasperGold (RTL §4.2)."""
    fails = []
    sp = spec_part(spec or {})
    held = sp is not None and C.ISSUE_RE.match(sp)
    if sp is None and not any(k.upper() == "PART" for k in prov):
        fails.append("part: not in the specification (§2.1) and no ruled provisional value")
    elif sp and not held and sp.lower() != str(pr.mcfg.get("part", "")).lower():
        fails.append(f"part: configuration {pr.mcfg.get('part')}, specification {sp}")
    rm = pr.cfg.get("refmodel") or {}
    fails += [f"refmodel.{k}: missing (PLM 3 needs it)" for k in ("gen", "check") if not rm.get(k)]
    if not (pr.mcfg.get("cdc") or {}).get("script"):
        fails.append("modules.<m>.cdc.script: missing (RTL §4.2 runs the company CDC script)")
    jg = (pr.cfg.get("tools") or {}).get("jasper")
    if not jg:
        fails.append("tools.jasper: missing (RTL §4.2 formal)")
    else:
        p = Path(os.path.expandvars(str(jg)))
        if p.is_dir() and not any((p / s / "jg").exists() for s in ("bin", "tools/bin")):
            fails.append(f"tools.jasper: {jg} is a folder of releases; name one release")
    return fails + regs.config_fails(pr)


def check_spec(pr, spec, md, tp):
    fails = []
    if spec is None:
        return ["spec.yaml missing"]
    for k in SPEC_KEYS:
        if not spec.get(k):
            fails.append(f"spec.yaml: no {k} (§2.1)")
    have = {str(b.get("id", "")).upper() for b in spec.get("budgets") or [] if isinstance(b.get("value"), (int, float)) or C.ISSUE_RE.match(str(b.get("value", "")))}
    fails += [f"budget {k} missing (§2.1)" for k in ("DSP", "LUT", "FF", "BRAM", "LATENCY") if k not in have]
    for c in spec.get("clocks") or []:
        if not c.get("period"):
            fails.append(f"clock {c.get('id')}: no period")
    if not C.requirements(md):
        fails.append("spec.md: no requirement rows")
    if not pr.regs():
        fails.append("regs/*.yaml: none")
    if tp is None:
        fails.append("testplan.yaml missing")
    else:
        fails += [f"testplan.yaml {e}" for e in C.validate(tp, "testplan")]
    if "reference model" not in (md + json.dumps(tp or {})).lower():
        fails.append("reference model not named by the specification or its testplan")
    _, perr = C.expected_ports(spec)
    fails += perr
    return fails


def check_refmodel(pr, dry):
    rm = pr.cfg.get("refmodel")
    if not rm:
        return ["no refmodel in pl/config.yaml"], None
    fails = []
    root = (pr.root / rm["path"]).resolve()
    if not root.exists():
        raise C.Broken(f"reference model {root} missing")
    import subprocess
    # the pin is the last commit that changed the model's path: later commits of the project elsewhere keep it
    head = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%H", "--", "."], capture_output=True, text=True).stdout.strip()
    if not head.startswith(str(rm["commit"])):
        fails.append(f"reference model last changed at {head[:7]}, pinned {rm['commit']}")
    dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--", "."], capture_output=True, text=True).stdout
    dirty = [l for l in dirty.splitlines() if "__pycache__" not in l]
    if dirty:
        fails.append(f"reference model has {len(dirty)} changed files")
    if rm.get("test"):
        rc = C.run(pr.fill(rm["test"]), cwd=pr.root, log=pr.checks / "refmodel-test.log", dry=dry)
        if rc not in (0, None):
            fails.append(f"reference model tests exit {rc} (log checks/refmodel-test.log)")
    else:
        fails.append("no refmodel.test command: its own tests not run (D-11)")
    facts = None
    if rm.get("facts"):
        out = pr.checks / "refmodel-facts.json"
        rc = C.run(pr.fill(rm["facts"], out=out), cwd=pr.root, log=pr.checks / "refmodel-facts.log", dry=dry)
        if rc not in (0, None):
            fails.append(f"reference model facts exit {rc}")
        elif not dry:
            facts = json.loads(out.read_text())
    else:
        fails.append("no refmodel.facts command: agreement not shown; an adapter (D-11) or an issue")
    return fails, facts


def check_agreement(spec, regs, facts, prov):
    """The model's parameters, stream ports and widths, and registers agree with the specification."""
    if facts is None:
        return ["no facts of the reference model"]
    fails = []
    fp = facts.get("parameters") or {}
    for p in spec.get("parameters") or []:
        v = p.get("value")
        if p["id"] in fp and isinstance(v, int) and fp[p["id"]] != v:
            fails.append(f"parameter {p['id']}: model {fp[p['id']]}, specification {v}")
    params = C.params_of(spec, {k: d["value"] for k, d in prov.items() if isinstance(d.get("value"), int)})
    params.update({k: v for k, v in fp.items() if isinstance(v, int) and k not in params})
    sports = {n: (d, w) for n, d, w in C.expected_ports(spec)[0]}
    for s in facts.get("streams") or []:
        if s["port"] not in sports:
            fails.append(f"model stream {s['port']}: no such port in the specification")
            continue
        w = C.width(sports[s["port"]][1], params)
        if w is not None and s.get("width") is not None and w != s["width"]:
            fails.append(f"stream {s['port']}: model width {s['width']}, specification {w}")
    spec_regs = {}
    for doc in regs.values():
        for r in reg_list(doc):
            spec_regs[r.get("name")] = reg_offset(r)
    if regs and not spec_regs:
        fails.append("regs/*.yaml: no register read (neither `registers` nor `block.registers`)")
    model_regs = {r["name"]: reg_offset(r) for r in facts.get("registers") or []}
    if spec_regs and not model_regs:
        fails.append("the model's facts list no registers: register agreement not shown")
    if model_regs and spec_regs:
        for n in sorted(set(model_regs) - set(spec_regs)):
            fails.append(f"register {n}: in the model, not in regs/*.yaml")
        for n in sorted(set(spec_regs) - set(model_regs)):
            fails.append(f"register {n}: in regs/*.yaml, not decoded by the model")
        for n in sorted(set(spec_regs) & set(model_regs)):
            if None not in (spec_regs[n], model_regs[n]) and spec_regs[n] != model_regs[n]:
                fails.append(f"register {n}: offset 0x{model_regs[n]:X} in the model, 0x{spec_regs[n]:X} in regs/*.yaml")
    return fails


def check_controls(pr, md, tp):
    ctl = pr.controls()
    if ctl is None:
        return ["controls.yaml missing (pl/<module>/controls.yaml, written in activity 1)"]
    fails = [f"controls.yaml {e}" for e in C.validate(ctl, "controls")]
    if fails:
        return fails
    reqs = C.requirements(md)
    ids = [r["id"] for r in ctl["rows"]]
    fails += [f"control row {i}: duplicate" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for r in ctl["rows"]:
        for k in r["requirement"]:
            if k not in reqs:
                fails.append(f"control row {r['id']}: requirement {k} not in spec.md")
        cb = r["cycle_bound"]
        if isinstance(cb, str) and not C.ISSUE_RE.match(cb) and not r.get("issue"):
            fails.append(f"control row {r['id']}: cycle bound '{cb}' is neither a number nor held by an issue")
    shown = {k for t in (tp or {}).get("testpoints", []) for k in t.get("shows", [])}
    for k, r in reqs.items():
        if r["verification"].lower() == "test" and k not in shown:
            fails.append(f"requirement {k} verified by test has no testpoint")
    for t in (tp or {}).get("testpoints", []):
        for k in t.get("shows", []):
            if k not in reqs and k not in C.spec_keys(md):
                fails.append(f"testpoint {t['id']}: shows {k}, not in spec.md")
    return fails


def cmd_readiness(pr, a):
    spec, md, tp = pr.spec(), pr.spec_md(), pr.testplan()
    prov = pr.mcfg.get("provisional") or {}
    res = {}
    res["specification"] = check_spec(pr, spec, md, tp)
    held = held_fields(spec or {}, prov)
    unresolved = [f"{f} held by {i}: stops PLM (no provisional value ruled)" for f, i, p, stops in held if p is None and stops]
    res["specification"] += unresolved
    res["configuration"] = check_config(pr, spec, prov)
    try:
        res["reference_model"], facts = check_refmodel(pr, a.dry_run)
    except C.Broken:
        raise
    res["agreement"] = [] if a.dry_run else check_agreement(spec or {}, pr.regs(), facts, prov)
    res["control_rows"] = check_controls(pr, md, tp)
    if a.dry_run:
        print("dry run: no verdict")
        return 0
    fails = [f"{k}: {f}" for k, v in res.items() for f in v]
    provisional = [{"field": f, "issue": i, "value": p["value"], "basis": p["basis"]} for f, i, p, _ in held if p]
    verdict = "pass" if not fails else "fail"
    rc = C.write_result(pr, "readiness", verdict, fails, {"checks": {k: ("pass" if not v else "fail") for k, v in res.items()},
                                                           "held": [{"field": f, "issue": i, "stops_plm": s and p is None} for f, i, p, s in held],
                                                           "provisional": provisional})
    held_by = json.loads((pr.checks / "readiness.json").read_text()).get("held_by_issue") or []
    lines = [f"# Readiness report: {pr.module}", "", "Generated by `plm.py readiness`; never edited.", "",
             "| Check | Verdict | Failures | Held by an issue |", "|---|---|---|---|"]
    for k, v in res.items():
        hk = [h for h in held_by if h.startswith(f"{k}: ")]
        open_k = [f for f in v if not any(h.startswith(f"{k}: {f} [held by") for h in hk)]
        verdict_k = "pass" if not v else ("pass, failures held" if not open_k else "fail")
        lines.append(f"| {k} | {verdict_k} | {'; '.join(open_k) or '-'} | {'; '.join(h[len(k) + 2:] for h in hk) or '-'} |")
    lines += ["", "## Fields held by an issue", ""]
    lines += [f"- {f}: {i}" + (f"; provisional value {p['value']} ({p['basis']})" if p else ("; stops PLM" if s else "; does not stop PLM (not a field of §2.1)"))
              for f, i, p, s in held] or ["- none"]
    pr.wp("readiness.md").write_text("\n".join(lines) + "\n")
    C.log_line(pr, "plm-1", {k: ("pass" if not v else "fail") for k, v in res.items()}, len(fails))
    return rc


# ---------------------------------------------------------------- port-only stub
def stub_text(pr):
    spec, ua = pr.spec(), pr.uarch()
    ports, errs = C.expected_ports(spec, ua)
    if errs:
        raise C.Broken("; ".join(errs))
    prov = pr.mcfg.get("provisional") or {}
    params = C.params_of(spec, {k: d["value"] for k, d in prov.items() if isinstance(d.get("value"), int)})
    if ua:
        params.update({k: v[0] for k, v in (ua.get("parameters") or {}).items()})
    names = set()
    for b in (ua or {}).get("bundles") or []:  # every bundle's address width is a parameter the properties may bind
        nm = f"{b['port'].upper()}_ADDR_W"
        names.add(nm)
        if isinstance(b.get("addr_width"), int):
            params.setdefault(nm, b["addr_width"])
    props = pr.wp("uarch", f"{pr.module}_props.sv")
    if props.is_file():
        code = re.sub(r"//.*", "", re.sub(r"/\*.*?\*/", "", props.read_text(), flags=re.S))
        for m in re.finditer(rf"\bbind\s+{re.escape(pr.module)}\b[^;]*?#\s*\((.*?)\)\s*\w+\s*\(", code, re.S):
            names |= set(re.findall(r"\.\s*([A-Za-z_]\w*)\s*\(", m.group(1)))
    for n, _, w in ports:
        s = C.sv_width(w)
        if C.width(w, params) is None and (not re.fullmatch(r"[\w\s+\-*/()]+", s) or re.search(r"N\s+N", re.sub(r"[A-Za-z_]\w*|\d+", "N", s))):
            raise C.Broken(f"port {n}: width '{w}' is not a number or an arithmetic expression of parameters")
        names |= set(re.findall(r"[A-Za-z_]\w*", C.sv_width(w)))
    plist = [f"  parameter int {n} = {params.get(n, 32 if n.endswith('_ADDR_W') else 0)}" for n in sorted(names)]
    body = []
    for n, d, w in ports:
        ww = "" if str(w) == "1" else f"[{C.sv_width(w)}-1:0] "
        body.append(f"  {'input ' if d == 'in' else 'output'} logic {ww}{n}")
    outs = [f"  assign {n} = '0;" for n, d, _ in ports if d == "out"]
    head = f"module {pr.module}" + (" #(\n" + ",\n".join(plist) + "\n)" if plist else "")
    return ("// Port-only stub of " + pr.module + ", generated by plm.py stub from spec.yaml; never edited.\n"
            + head + " (\n" + ",\n".join(body) + "\n);\n" + "\n".join(outs) + "\nendmodule\n")


def cmd_stub(pr, a):
    d = pr.wp("stub")
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{pr.module}.sv"
    p.write_text(stub_text(pr))
    print(f"written {p.relative_to(pr.root)}")
    return 0


# ---------------------------------------------------------------- activity 2: micro-architecture
def applicable_dims(spec, ua, regs):
    dims = ["reset", "gap"]
    if regs or (ua or {}).get("registers"):
        dims.append("reg_write")
    if any(p["name"].endswith("tlast") for i in spec.get("interfaces") or [] for p in i.get("ports") or []):
        dims.append("frame_end")
    if any(n.get("saturation") == "saturate" for n in (ua or {}).get("nodes") or []):
        dims.append("saturation")
    return dims


def all_cases(rows, dims):
    out = []
    for r in rows:
        for k in range(1, len(dims) + 1):
            for comb in itertools.combinations(dims, k):
                out.append((r, tuple(comb)))
    return out


def cmd_open_cases(pr, a):
    ctl = pr.controls() or {"rows": []}
    dims = applicable_dims(pr.spec(), pr.uarch(), pr.regs())
    covered = covered_cases(pr.uarch() or {})
    todo = [{"row": r, "case": list(c)} for r, c in all_cases([x["id"] for x in ctl["rows"]], dims) if (r, c) not in covered]
    yaml.safe_dump({"dimensions": dims, "undecided": todo}, sys.stdout, sort_keys=False)
    return 0


def covered_cases(ua):
    out = set()
    for oc in ua.get("open_cases") or []:
        if not any(oc.get(k) for k in ("decision", "declared_freedom", "issue")):
            continue
        for c in oc["cases"]:
            out.add((oc["row"], tuple(d for d in DIMS if d in c)))
    return out


def fmt_of(n, params):
    return (bool(n["signed"]), C.width(n["width"], params), C.width(n["frac"], params))


def param_sets(ua):
    ps = ua.get("parameters") or {}
    keys = sorted(ps)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(ps[k] for k in keys))] or [{}]


def check_arith(ua, facts):
    fails = []
    stages = {s["id"]: s for s in (facts or {}).get("stages") or []}
    for params in param_sets(ua):
        prev = None
        for n in ua.get("nodes") or []:
            s, w, f = fmt_of(n, params)
            if w is None or f is None:
                fails.append(f"node {n['id']}: width or fraction not evaluable with {params}")
                continue
            if n.get("ref_stage"):
                st = stages.get(n["ref_stage"])
                if st is None:
                    fails.append(f"node {n['id']}: reference stage {n['ref_stage']} not among the model's stages")
                else:
                    sp = {**params, **{k: v for k, v in (facts.get("parameters") or {}).items() if k not in params}}
                    want = (bool(st["signed"]), C.width(st["width"], sp), C.width(st["frac"], sp))
                    if want != (s, w, f):
                        fails.append(f"node {n['id']} with {params}: s/w/f {(s, w, f)}, model stage {n['ref_stage']} {want}")
            if prev:
                ps, pw, pf = prev[1]
                if (w - f) < (pw - pf) and n["saturation"] == "none":
                    fails.append(f"node {n['id']} with {params}: integer bits {w - f} < {pw - pf} of {prev[0]} with no saturation")
                if f < pf and n["rounding"] == "none":
                    fails.append(f"node {n['id']} with {params}: fraction {f} < {pf} of {prev[0]} with no rounding")
            prev = (n["id"], (s, w, f))
    cited = {n.get("ref_stage") for n in ua.get("nodes") or []}
    fails += [f"model stage {i} cited by no node's ref_stage" for i in stages if i not in cited]
    return fails


def check_trace(spec_md, ua, ctl, tp):
    fails = []
    keys = C.spec_keys(spec_md)
    reqs = C.requirements(spec_md)
    rows = {r["id"]: r for r in (ctl or {}).get("rows", [])}
    el_ids = {e["id"] for e in ua.get("elements") or []}
    covered = set()
    for e in ua.get("elements") or []:
        for k in e["satisfies"]:
            if k not in keys:
                fails.append(f"element {e['id']}: satisfies {k}, not in spec.md")
            covered.add(k)
    for c in ua.get("controls") or []:
        for r in c["rows"]:
            if r not in rows:
                fails.append(f"control {c['id']}: row {r} not in controls.yaml")
            else:
                covered |= set(rows[r]["requirement"])
    for r in rows:
        if not any(r in c["rows"] for c in ua.get("controls") or []):
            fails.append(f"control row {r}: no control decision")
    for m in ua.get("modules") or []:
        for i in m["implements"]:
            if i not in el_ids:
                fails.append(f"module {m['name']}: implements {i}, not an element")
    for k in reqs:
        if k not in covered:
            fails.append(f"requirement {k}: no element or control decision")
    shown = {k for t in (tp or {}).get("testpoints", []) for k in t.get("shows", [])}
    for k in keys:  # PLM §5.2: every specification item, not only the requirements; a testpoint shows an acceptance criterion
        if k not in reqs and k not in covered and k not in shown:
            fails.append(f"specification item {k}: no element, control decision or testpoint")
    for k, r in reqs.items():
        if r["verification"].lower() == "test" and k not in shown:
            fails.append(f"requirement {k}: no testpoint")
    for oc in ua.get("open_cases") or []:
        d = oc.get("decision")
        if d and d not in {c["id"] for c in ua.get("controls") or []}:
            fails.append(f"open case of {oc['row']}: decision {d} is not a control decision")
    return fails


def check_unique(ua):
    seen, fails = {}, []
    for rec in ("elements", "stages", "nodes", "crossings", "controls"):
        for x in ua.get(rec) or []:
            if x["id"] in seen:
                fails.append(f"identifier {x['id']} in {rec} and {seen[x['id']]}")
            seen[x["id"]] = rec
    return fails


def check_instances(ua):
    """PLM 2 states each instance path below the top: every module but the top gives its
    `instances`; every flag `path` and override `path` is one of them."""
    mods = ua.get("modules") or []
    fails = [f"module {m['name']}: no instances (its instance paths below the top)" for m in mods if not m.get("top") and not m.get("instances")]
    stated = {i for m in mods for i in m.get("instances") or []}
    for c in ua.get("controls") or []:
        for x in c.get("flags", []) + ([c["override"]] if c.get("override") else []):
            if x.get("path") and not any(within(x["path"], i) for i in stated):
                fails.append(f"control {c['id']}: path {x['path']} is not an instance path of modules[].instances")
    return fails


def within(path, stated):
    """A path names a stated instance path: equal, or the stated one with scopes added (`u_ch0.g_k[0].u_sat` within
    `u_ch0.u_sat`); RTL 1 checks it against the RTL's hierarchy."""
    p, s = path.split("."), stated.split(".")
    if p == s:
        return True
    it = iter(p)
    return p[0] == s[0] and p[-1] == s[-1] and all(x in it for x in s)


def budget_value(spec, bid):
    for b in spec.get("budgets") or []:
        if b["id"].upper() == bid and isinstance(b.get("value"), (int, float)):
            return b["value"]
    return None


def check_budgets(spec, ua, prov):
    fails = []
    res = ua.get("resources") or {}
    for k in ("dsp", "lut", "ff", "bram"):
        lim = C.budget_limit(spec, prov, k.upper())
        if lim is None:
            fails.append(f"{k.upper()}: no budget in the specification and no ruled provisional value (§5.2)")
        elif res.get(k, 0) > lim:
            fails.append(f"{k.upper()} {res.get(k)} above the budget {lim}")
    lim = C.budget_limit(spec, prov, "LATENCY")
    if lim is not None and ua["latency"]["cycles"] > lim:
        fails.append(f"latency {ua['latency']['cycles']} above the budget {lim}")
    return fails


def label(row):
    return re.sub(r"\W", "_", row)


def check_properties(pr, ua, ctl, dry):
    p = pr.wp("uarch", f"{pr.module}_props.sv")
    if not p.is_file():
        return [f"properties file {p.name} missing"]
    txt = p.read_text()
    code = re.sub(r"//.*", "", re.sub(r"/\*.*?\*/", "", txt, flags=re.S))
    fails = []
    for r in [x["id"] for x in (ctl or {}).get("rows", [])] + ["latency"]:
        for kind, word in (("a", "assert"), ("c", "cover")):
            if not re.search(rf"\b{kind}_{label(r)}\s*:\s*{word}\s+property", code):
                fails.append(f"no {word} labelled {kind}_{label(r)}")
    stub_ports = {n for n, _, _ in C.expected_ports(pr.spec(), ua)[0]}
    for m in re.finditer(r"\b([A-Za-z_]\w*)\s*\.\s*([A-Za-z_]\w*)", code):
        fails.append(f"hierarchical reference {m.group(0)}: ports only")
    mod = re.search(r"\bmodule\s+(\w+)\s*(?:#\s*\(.*?\))?\s*\((.*?)\)\s*;", code, re.S)
    if not mod:
        fails.append("no property module")
    else:
        for n in re.findall(r"\b([A-Za-z_]\w*)\s*(?:,|$)", mod.group(2).replace("\n", " ") + ","):
            if n not in stub_ports and n not in ("logic", "input", "wire"):
                fails.append(f"property module port {n} is not a port of {pr.module}")
    if not re.search(rf"\bbind\s+{re.escape(pr.module)}\b", code):
        fails.append(f"no bind to {pr.module}")
    stub = pr.wp("stub", f"{pr.module}.sv")
    if not stub.is_file():
        fails.append("no port-only stub: run plm.py stub")
    else:
        slang = pr.tool("slang")
        rc = C.run([slang, "--top", pr.module, str(stub), str(p)], log=pr.checks / "props-compile.log", dry=dry)
        if rc not in (0, None):
            fails.append(f"properties do not compile against the stub (slang exit {rc}, checks/props-compile.log)")
        # D-15: the subset both formal engines read, decided by the SymbiYosys front end
        script = "; ".join(C.formal_read(pr, [str(stub), str(p)], pr.module) + [f"prep -top {pr.module}"])
        rc = C.run([pr.tool("yosys_suite", "yosys"), "-q", "-p", script], log=pr.checks / "props-formal.log", dry=dry)
        if rc not in (0, None):
            fails.append(f"properties not read by the SymbiYosys front end (D-15; yosys exit {rc}, checks/props-formal.log)")
    fails += [f"D-15: {why} ({m.group(0).strip()[:40]})" for rx, why in D15 for m in re.finditer(rx, code)]
    return fails


# D-15: what the SymbiYosys front end refuses, named for the author (the front end decides)
D15 = [(r"\$past\s*\((?:[^()]|\([^()]*\))*@", "no clocking argument to $past"),
       (r"\[\s*(\*|=|->)", "no repetition"), (r"##", "no sequence delay"), (r"\|[-=]>", "no implication: !a || b on a helper register"),
       (r"\b(sequence|throughout|within|intersect|first_match)\b", "no sequence operator")]


DOC_TABLES = ["elements", "stages", "latency", "nodes", "stall", "crossings", "resets", "controls", "open_cases",
              "resources", "modules", "registers"]
GEN = re.compile(r"<!-- gen:(\w+) -->.*?<!-- /gen:\1 -->", re.S)


def tables(pr, ua):
    def t(head, rows):
        return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] +
                         ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])
    ctl_rows = {r["id"]: r for r in (pr.controls() or {}).get("rows", [])}
    return {
        "elements": t(["Element", "Does", "Satisfies", "Origin"],
                      [(e["id"], e["does"], ", ".join(e["satisfies"]), e["origin"] + (f" `{e['block']}`" if e.get("block") else "")) for e in ua["elements"]]),
        "stages": t(["Stage", "Registers at its boundary", "Logic levels"],
                    [(s["id"], ", ".join(s["registers"]), s["levels"]) for s in ua["stages"]]),
        "latency": t(["Cycles", "Register-write pickup", "Reason"],
                     [(ua["latency"]["cycles"], ua["latency"].get("write_pickup"), ua["latency"]["reason"])]),
        "nodes": t(["Node", "Stage", "Format", "Rounding", "Saturation", "Model stage"],
                   [(n["id"], n["stage"], f"{'s' if n['signed'] else 'u'}({n['width']},{n['frac']})", n["rounding"], n["saturation"], n.get("ref_stage") or "-") for n in ua.get("nodes") or []]),
        "stall": t(["Mechanism", "Signal", "Reason"], [(ua["stall"]["mechanism"], ua["stall"].get("signal") or "-", ua["stall"]["reason"])]),
        "crossings": t(["Crossing", "From", "To", "Signals", "Block"],
                       [(c["id"], c["from"], c["to"], ", ".join(c["signals"]), c["block"]) for c in ua.get("crossings") or []]),
        "resets": t(["Reset", "Port", "Active", "Clock", "Register groups", "Class"],
                    [(r["id"], r["port"], r["active"], r["clock"], ", ".join(r["groups"]), r["class"]) for r in ua.get("resets") or []]),
        "controls": t(["Decision", "Rows", "Mechanism", "Flags (next state)"],
                      [(c["id"], ", ".join(f"{r} ({', '.join(ctl_rows.get(r, {}).get('requirement', []))})" for r in c["rows"]), c["mechanism"],
                        "; ".join(f"`{f['name']}` = {f['next']} (reset {f['reset']})" for f in c["flags"]) or "-") for c in ua.get("controls") or []]),
        "open_cases": t(["Row", "Cases", "Answer"],
                        [(o["row"], "; ".join("+".join(c) for c in o["cases"]),
                          (f"decision {o['decision']}" if o.get("decision") else f"`declared_freedom`: {o['declared_freedom']}" if o.get("declared_freedom") else f"issue {o.get('issue')}"))
                         for o in ua.get("open_cases") or []]),
        "resources": t(["DSP", "LUT", "FF", "BRAM", "Reason"],
                       [tuple(ua["resources"][k] for k in ("dsp", "lut", "ff", "bram")) + (ua["resources"]["reason"],)]),
        "modules": t(["RTL module", "Implements", "Top"], [(m["name"], ", ".join(m["implements"]), "yes" if m.get("top") else "") for m in ua["modules"]]),
        "registers": t(["Register", "Offset", "Reset", "Access"],
                       [(r["name"], f"0x{r['offset']:04X}", r["reset"], r["access"]) for r in ua.get("registers") or []]),
    }


def render_doc(text, tabs):
    return GEN.sub(lambda m: f"<!-- gen:{m.group(1)} -->\n{tabs.get(m.group(1), '(no such table)')}\n<!-- /gen:{m.group(1)} -->", text)


def block_diagram(pr, ua):
    lines = ["@startuml", f"title {pr.module}: elements and RTL modules (generated from uarch.yaml)", "left to right direction"]
    for m in ua["modules"]:
        lines.append(f'package "{m["name"]}" {{')
        for i in m["implements"]:
            e = next((x for x in ua["elements"] if x["id"] == i), None)
            if e:
                lines.append(f'  rectangle "{e["id"]}\\n{e["origin"]}" as {re.sub(chr(92) + "W", "_", e["id"])}')
        lines.append("}")
    for c in ua.get("crossings") or []:
        lines.append(f'note "{c["id"]}: {c["from"]} -> {c["to"]} ({c["block"]})" as N_{re.sub(chr(92) + "W", "_", c["id"])}')
    lines.append("@enduml")
    return "\n".join(lines) + "\n"


def gate_page(pr, ua, results):
    spec = pr.spec()
    ro = json.loads((pr.checks / "readiness.json").read_text()) if (pr.checks / "readiness.json").exists() else {}
    tabs = tables(pr, ua)
    out = [f"# µarch gate: {pr.module}", "",
           "Generated by `plm.py doc` from `uarch.yaml`, `controls.yaml` and the check results; never edited.", "",
           f"Status of uarch.yaml: {ua['status']}", "",
           "## Block diagram", "", f"`uarch/{pr.module}-blocks.puml` (render with the plantuml skill)", "",
           "## Stages and latency", "", tabs["stages"], "", tabs["latency"], "",
           "## Fixed-point nodes", "", tabs["nodes"], "",
           "## Crossings and reset planes", "", tabs["crossings"] or "none", "", tabs["resets"], "",
           "## Control decisions", "", tabs["controls"], "", "### Open cases (`declared_freedom` marked)", "", tabs["open_cases"], "",
           "## Resources and logic-level budgets", "", tabs["resources"], "",
           "Budgets of the specification: " + ", ".join(f"{b['id']} = {b.get('value')}" for b in spec.get("budgets") or []), "",
           "## Checks", "", "| Check | Verdict | Failures |", "|---|---|---|"]
    for k, v in results.items():
        out.append(f"| {k} | {'pass' if not v else 'fail'} | {'; '.join(v[:5]) + (' …' if len(v) > 5 else '') or '-'} |")
    uncovered = [f for f in results.get("trace", []) if "no element" in f or "no testpoint" in f]
    out += ["", "## Uncovered specification items", ""] + ([f"- {u}" for u in uncovered] or ["- none"])
    out += ["", "## Open issues", ""]
    iss = list(ua.get("issues") or []) + [f"{h['issue']} ({h['field']})" for h in ro.get("held", [])]
    iss += [o["issue"] for o in ua.get("open_cases") or [] if o.get("issue")]
    iss += [f"{d['issue']} (provisional {k})" for k, d in (pr.mcfg.get("provisional") or {}).items() if isinstance(d, dict) and d.get("issue")]
    out += [f"- {i}" for i in sorted(set(iss))] or ["- none"]
    prov = pr.mcfg.get("provisional") or {}
    pv = [f"- {k}: {d.get('value')} ({d.get('issue')}; {d.get('basis')})" for k, d in prov.items() if isinstance(d, dict)]
    pv += [f"- {p['field']}: {p['value']} ({p['issue']}; {p['basis']})" for p in ro.get("provisional", [])
           if not any(p["field"].endswith(f" {k}") for k in prov)]
    out += ["", "## Provisional values", ""] + (pv or ["- none"])

    return "\n".join(out) + "\n"


def uarch_results(pr, ua, dry):
    spec, md, tp, ctl = pr.spec(), pr.spec_md(), pr.testplan(), pr.controls()
    facts_p = pr.checks / "refmodel-facts.json"
    facts = json.loads(facts_p.read_text()) if facts_p.exists() else None
    prov = pr.mcfg.get("provisional") or {}
    res = {"schema": C.validate(ua, "uarch")}
    if res["schema"]:
        return res
    res["schema"] += check_unique(ua) + check_instances(ua) + regs.uarch_fails(pr, ua)
    res["arithmetic"] = check_arith(ua, facts) if facts else ["no checks/refmodel-facts.json: run readiness"]
    res["trace"] = check_trace(md, ua, ctl, tp)
    doc = pr.wp("uarch", "UARCH.md")
    if not doc.is_file():
        res["document"] = ["uarch/UARCH.md missing"]
    else:
        txt = doc.read_text()
        res["document"] = [f"UARCH.md: no marker pair for table {t}" for t in DOC_TABLES
                           if f"<!-- gen:{t} -->" not in txt or f"<!-- /gen:{t} -->" not in txt]
        res["document"] += [] if render_doc(txt, tables(pr, ua)) == txt and GEN.search(txt) else ["generated tables of UARCH.md differ from the records: run plm.py doc"]
    res["properties"] = check_properties(pr, ua, ctl, dry)
    res["budgets"] = check_budgets(spec, ua, prov)
    dims = applicable_dims(spec, ua, pr.regs())
    cov = covered_cases(ua)
    res["open_cases"] = [f"row {r}: case {'+'.join(c)} undecided" for r, c in all_cases([x["id"] for x in (ctl or {}).get("rows", [])], dims) if (r, c) not in cov]
    return res


def cmd_doc(pr, a):
    ua = pr.uarch()
    if ua is None or C.validate(ua, "uarch"):
        print("uarch.yaml missing or invalid: run plm.py uarch for the errors", file=sys.stderr)
        return C.FAIL
    doc = pr.wp("uarch", "UARCH.md")
    if doc.is_file():
        doc.write_text(render_doc(doc.read_text(), tables(pr, ua)))
    pr.wp("uarch", f"{pr.module}-blocks.puml").write_text(block_diagram(pr, ua))
    res = uarch_results(pr, ua, dry=True)
    pr.wp("uarch", "gate.md").write_text(gate_page(pr, ua, res))
    print("written uarch/UARCH.md tables, uarch/gate.md, block diagram")
    return 0


def cmd_uarch(pr, a):
    ua = pr.uarch()
    if ua is None:
        return C.write_result(pr, "uarch", "fail", ["uarch/uarch.yaml missing"])
    res = uarch_results(pr, ua, a.dry_run)
    if a.dry_run:
        print("dry run: no verdict")
        return 0
    fails = [f"{k}: {f}" for k, v in res.items() for f in v]
    verdicts = {k: ("pass" if not v else "fail") for k, v in res.items()}
    C.log_line(pr, "plm-2", verdicts, len(fails))
    return C.write_result(pr, "uarch", "pass" if not fails else "fail", fails, {"checks": verdicts})


# ---------------------------------------------------------------- activity 3: unit testbench
def sim_tests(result):
    """Tests of a result file: [(name, verdict)] from `tests` or `checks`."""
    rows = result.get("tests") or result.get("checks") or []
    return [(str(r.get("name") or r.get("id")), str(r.get("verdict", "")).upper()) for r in rows]


def sim_verdict(result):
    tests = sim_tests(result)
    bad = [n for n, v in tests if v != "PASS"]
    ok = (str(result.get("result", "")).upper() == "PASS" and tests and not bad
          and not result.get("assertion_failures") and not result.get("tool_errors"))
    return ok, bad


def cmd_tb(pr, a):
    tp = pr.testplan() or {}
    sim = pr.mcfg.get("sim")
    tb_dir = pr.root / pr.mcfg.get("tb_dir", f"pl/{pr.module}/tb")
    stub = pr.wp("stub", f"{pr.module}.sv")
    res = {"compile": [], "not_vacuous": [], "trace": []}
    if not stub.is_file():
        res["compile"].append("no port-only stub: run plm.py stub")
    if not sim:
        raise C.Broken("no sim command in pl/config.yaml modules.<m>.sim")
    if pr.mcfg.get("tb_compile"):
        (pr.checks / "stub-files.f").write_text(f"{stub}\n")
        rc = C.run(pr.fill(pr.mcfg["tb_compile"], rtl=pr.checks / "stub-files.f", tb=tb_dir, out=pr.checks / "tb-compile"),
                   cwd=pr.root, log=pr.checks / "tb-compile.log", dry=a.dry_run)
        if rc not in (0, None):
            res["compile"].append(f"testbench does not compile against the stub (exit {rc}, checks/tb-compile.log)")
    out = pr.checks / "tb-on-stub"
    out.mkdir(exist_ok=True)
    (out / "rtl-files.f").write_text(f"{stub}\n")
    (out / "extra.f").write_text("\n")
    kw = dict(rtl=out / "rtl-files.f", tb=tb_dir, out=out, seed=1, extra=out / "extra.f")
    if sim.get("prepare"):
        C.run(pr.fill(sim["prepare"], **kw), cwd=pr.root, dry=a.dry_run)
    rp = Path(pr.fill(sim["result"], **kw))
    if rp.is_file() and not a.dry_run:
        rp.unlink()
    rc = C.run(pr.fill(sim["command"], **kw), cwd=pr.root, log=pr.checks / "tb-on-stub.log", dry=a.dry_run)
    sim_tests_by_tp = {t["test"]: t for t in tp.get("testpoints", []) if t.get("test")}
    if not a.dry_run:
        if not rp.is_file():
            raise C.Broken(f"no result file {rp} after the run on the stub (exit {rc})")
        result = json.loads(rp.read_text())
        if result.get("tool_errors"):
            raise C.Broken(f"the run on the stub reports {result['tool_errors']} tool errors: a broken tool, not a vacuity pass")
        ran = dict(sim_tests(result))
        for name, v in ran.items():
            if v == "PASS" and name in sim_tests_by_tp:
                res["not_vacuous"].append(f"test {name} passes on the port-only stub")
        for name in sim_tests_by_tp:
            if name not in ran:
                res["trace"].append(f"test {name} of the testplan did not run")
    if sim.get("coverage"):  # the runner's coverage command runs on the stub's database and gives figures
        res["coverage_command"] = []
        rc = C.run(pr.fill(sim["coverage"], out=out, rtl=out / "rtl-files.f"), cwd=pr.root, log=pr.checks / "tb-coverage.txt", dry=a.dry_run)
        if rc not in (0, None):
            res["coverage_command"].append(f"sim.coverage exit {rc} on the stub's run (checks/tb-coverage.txt)")
        elif rc == 0 and not (out / "coverage.json").is_file() and not re.search(r"\b(block|line|branch)\b[^\d%]*[\d.]+\s*%", (pr.checks / "tb-coverage.txt").read_text(errors="replace"), re.I):
            res["coverage_command"].append("sim.coverage gives no figures (neither coverage.json nor a block, line or branch percentage)")
    else:
        res["coverage_command"] = ["no sim.coverage command in pl/config.yaml (RTL §4.1 coverage)"]
    src = "\n".join(p.read_text(errors="replace") for p in tb_dir.rglob("*") if p.is_file() and p.suffix in (".sv", ".svh", ".py", ".yaml", ".v")) if tb_dir.is_dir() else ""
    for t in tp.get("testpoints", []):
        if t.get("test") and not re.search(rf"\b{re.escape(t['test'])}\b", src):
            res["trace"].append(f"testpoint {t['id']}: test {t['test']} not found in {tb_dir.name}/")
    if a.dry_run:
        print("dry run: no verdict")
        return 0
    fails = [f"{k}: {f}" for k, v in res.items() for f in v]
    verdicts = {k: ("pass" if not v else "fail") for k, v in res.items()}
    C.log_line(pr, "plm-3", verdicts, len(fails))
    return C.write_result(pr, "tb", "pass" if not fails else "fail", fails, {"checks": verdicts})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("module")
    ap.add_argument("command", choices=["readiness", "stub", "open-cases", "doc", "uarch", "tb"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--config")
    a = ap.parse_args()

    def go():
        pr = C.Project(a.project, a.module, a.config)
        return {"readiness": cmd_readiness, "stub": cmd_stub, "open-cases": cmd_open_cases, "doc": cmd_doc,
                "uarch": cmd_uarch, "tb": cmd_tb}[a.command](pr, a)
    C.main_guard(go)


if __name__ == "__main__":
    main()
