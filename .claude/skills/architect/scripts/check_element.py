# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Check the module specification of one PL module (spec process.md §6, §7).

A parameter naming a profile item (`profile: <element>#<item>`) holds a value chosen for a held or wrapped
off-the-shelf part, checked within its device model's range.
Form: arch/modules/<module>/spec.md (master: sections and ID'd statements), spec.yaml (structured
data), regs/*.yaml (regassist registers), testplan.yaml (verification scenarios, testplan/1). Template: ../assets/module-spec/.

Usage:
  uv run check_element.py <project> <thread> <module>   # model: level 1 (archmodel.py); scope: the thread's view and eli/opscon.yaml coverage.uncovered
  uv run check_element.py --selftest
Exit 0 OK, 2 failures, 1 error.
"""
import copy
import re
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel

SECTIONS = ["Overview", "Context", "Parameters", "Clock domains", "Interfaces", "Register map", "Operation",
            "Features", "Methods", "Error and status", "Performance", "Requirements", "Verification", "Decisions"]
DATA_KEYS = ["parameters", "clocks", "resets", "interfaces", "methods", "budgets", "decisions"]
KINDS = {"allocated", "apportioned", "derived"}
VERIFICATION = {"test", "analysis", "inspection", "demonstration"}
DIRS = {"in", "out"}


def load(p: Path):
    return yaml.safe_load(p.read_text()) if p.exists() else None


def graph_ids(project: Path) -> set[str]:
    ids: set[str] = set()
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        ids |= set(re.findall(r"^\s*-?\s*id:\s*['\"]?([A-Z0-9]{6})['\"]?\s*$", f.read_text(), re.M))
    return ids


def parse_md(text: str):
    """Sections in order, table rows per section (cell lists), pointers of Data:/Held lines."""
    secs: list[str] = []
    rows: dict[str, list[list[str]]] = {}
    ptrs: list[str] = []
    cur = None
    for line in text.splitlines():
        m = re.match(r"^## (.+?)\s*$", line)
        if m:
            cur = m.group(1)
            secs.append(cur)
            rows[cur] = []
            continue
        if cur and line.startswith("|") and not re.match(r"^\|[\s\-|:]+\|$", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells and cells[0] != "Key":
                rows[cur].append(cells)
        if line.startswith(("Data:", "Held")):
            ptrs += re.findall(r"`((?:spec\.yaml#[a-z_]+)|(?:regs/[\w.\-]+\.ya?ml))`", line)
    return secs, rows, ptrs


def reg_names(files: list[Path]) -> set[str]:
    names: set[str] = set()
    for f in files:
        b = (load(f) or {}).get("block") or {}
        for r in b.get("registers") or []:
            names.add(r.get("name"))
            for fl in r.get("fields") or []:
                names.add(f"{r.get('name')}.{fl.get('name')}")
    return names


def check(project: Path, thread: str, module: str) -> list[str]:
    F: list[str] = []
    m = archmodel.load_model(project)
    if not m["elements"]:
        return ["schema: level 1 missing (arch/model/elements/)"]
    try:
        view = archmodel.thread_view(project, thread)
    except ValueError as ex:
        return [f"schema: {ex}"]
    if any(x.get("element") == module for x in view["excluded"]):
        return [f"schema: {module} is excluded by the thread {thread} (spec §1.1)"]
    e = {x["id"]: x for x in m.get("elements") or []}.get(module)
    if not e or e.get("kind") != "pl-module" or e.get("origin") != "developed":
        return [f"schema: {module} is not a developed pl-module of the model"]
    if module not in view["elements"]:
        return [f"schema: {module} is not an element of the thread {thread}: no kept step reaches it (spec §1.1)"]
    d = project / f"arch/modules/{module}"
    if not (d / "spec.md").exists() or not isinstance(load(d / "spec.yaml"), dict):
        return [f"schema: {d}/spec.md or spec.yaml missing"]
    y = load(d / "spec.yaml")
    text = (d / "spec.md").read_text()
    secs, rows, ptrs = parse_md(text)
    if y.get("module") != module:
        F.append(f"schema: spec.yaml module '{y.get('module')}' is not {module}")
    if secs != SECTIONS:
        F.append(f"sections: {secs} differ from the template order {SECTIONS}")
    P = y.get("key_prefix") or "?"

    reqs = graph_ids(project)
    iss_f = project / "syr/issues.md"
    issues = set(re.findall(r"\bISS-\d+\b", iss_f.read_text())) if iss_f.exists() else set()
    rcs = {x for f in sorted((project / "arch/recovery").glob("*.yaml")) for x in re.findall(r"\bRC-\d+\b", f.read_text())}  # every list
    sds = {x["id"] for x in m.get("decisions") or []}
    my_ifs = {i["id"] for i in m.get("interfaces") or [] if module in (i.get("ends") or [])}
    my_mts = {x["id"] for x in m.get("methods") or [] if x.get("element") == module}
    eds = {x.get("id"): x for x in y.get("decisions") or []}
    keys = [r[0] for s in rows for r in rows[s] if r]
    for k in {k for k in keys if keys.count(k) > 1}:
        F.append(f"{k}: duplicate key")
    known = set(keys) | set(eds) | sds | my_ifs | my_mts | reqs | issues | rcs

    def basis(owner: str, b) -> None:
        if not b:
            F.append(f"{owner}: no basis")
        for x in b or []:
            if x not in known:
                F.append(f"{owner}: basis {x} does not resolve")

    covered: set[str] = set()
    for s, rs in rows.items():
        for r in rs:
            k = r[0]
            if not re.fullmatch(rf"{re.escape(P)}-[A-Z]?\d+", k):
                F.append(f"{k}: key not of the form {P}-<n>")
            ncol = 5 if s == "Requirements" else 3
            if len(r) != ncol:
                F.append(f"{k}: table row needs {ncol} columns in section {s}")
                continue
            if not r[1]:
                F.append(f"{k}: no statement")
            b = [x.strip(" `") for x in r[-1].split(",") if x.strip(" `-")]
            basis(k, b)
            if s == "Requirements":
                kind, ver = r[2], r[3]
                if kind not in KINDS:
                    F.append(f"{k}: kind '{kind}' not in {sorted(KINDS)}")
                if ver not in VERIFICATION:
                    F.append(f"{k}: verification '{ver}' not in {sorted(VERIFICATION)}")
                if any(x in keys for x in b):
                    F.append(f"{k}: a requirement derives from the system level or a decision, not from a statement")
                if kind == "allocated" and not any(x in reqs for x in b):
                    F.append(f"{k}: allocated requirement without a system subrequirement")
                if kind in {"apportioned", "derived"} and not any(x in sds or x in eds for x in b):
                    F.append(f"{k}: {kind} requirement without a decision in its basis")
                covered |= set(b)
    if not rows.get("Requirements"):
        F.append("Requirements: no requirement")
    if not rows.get("Verification"):
        F.append("Verification: no acceptance statement")

    held = {h.get("requirement"): h.get("issue") for h in y.get("held") or []}
    for r, iss in held.items():
        if iss not in issues:
            F.append(f"held {r}: issue {iss} not in syr/issues.md")
    targets = {module} | my_ifs
    uncovered = {u.get("requirement") for u in (archmodel.load_catalogue(project).get("coverage") or {}).get("uncovered") or []}
    scope = set(view["requirements"]) | uncovered
    for a in m.get("allocations") or []:
        if set(a.get("to") or []) & targets and a.get("requirement") in scope:
            r = a.get("requirement")
            if r not in covered and r not in held:
                F.append(f"coverage: {r} allocated to {module} or its interfaces, neither covered by a requirement nor held")

    pointed = {p.split("#")[1] for p in ptrs if p.startswith("spec.yaml#")}
    for k in sorted(pointed - set(y)):
        F.append(f"pointer spec.yaml#{k}: no such key")
    for k in DATA_KEYS:
        if y.get(k) and k not in pointed:
            F.append(f"spec.yaml#{k}: not pointed to by any section")
    reg_files = [d / p for p in ptrs if p.startswith("regs/")]
    for f in reg_files:
        if not f.exists():
            F.append(f"pointer {f.relative_to(d)}: file missing")
    if not reg_files:
        F.append("Register map: no regs/*.yaml pointer")
    regs = reg_names([f for f in reg_files if f.exists()])

    for i, dc in eds.items():
        opts = dc.get("options") or []
        if not 2 <= len(opts) <= 4:
            F.append(f"{i}: decision needs 2 to 4 options")
        if dc.get("choice") not in opts:
            F.append(f"{i}: choice is not one of the options")
        for k in ("question", "rationale", "anchors"):
            if not dc.get(k):
                F.append(f"{i}: no {k}")
    for p in y.get("parameters") or []:
        if not p.get("range"):
            F.append(f"{p.get('id')}: parameter without a legal range")
        basis(p.get("id"), p.get("basis"))
    allels = {x["id"]: x for x in m.get("elements") or []}
    for prm in y.get("parameters") or []:  # a value chosen for a held or wrapped off-the-shelf part (AD-18)
        ref = prm.get("profile")
        if ref is None:
            continue
        oid = str(ref).partition("#")[0]
        oe = allels.get(oid) or {}
        up, seen = oe.get("parent"), set()
        while up in allels and up not in seen and up != module:
            seen.add(up)
            up = allels[up].get("parent")
        if oe and up != module:
            F.append(f"{prm.get('id')}: profile {ref}: {oid} is not held or wrapped by {module} (below it)")
            continue
        item = str(ref).partition("#")[2]
        prof = {x.get("id"): x for x in (m["parts"].get(oe.get("part_type")) or {}).get("profile") or []}
        if oe.get("origin") != "off-the-shelf" or item not in prof:
            F.append(f"{prm.get('id')}: profile {ref} not a profile item of the device model of an off-the-shelf element")
            continue
        v = prm.get("value")
        for x in (v.values() if isinstance(v, dict) and "tbd" not in v else [v]):
            why = archmodel.within(x, prm.get("unit"), prof[item].get("range"))
            if why:
                F.append(f"{prm.get('id')}: value {why} (device model range of {ref})")
    for c in (y.get("clocks") or []) + (y.get("resets") or []) + (y.get("budgets") or []):
        basis(c.get("id"), c.get("basis"))
    sifs = {i.get("id"): i for i in y.get("interfaces") or []}
    for i in sorted(my_ifs - set(sifs)):
        F.append(f"interface {i} of the model missing from spec.yaml")
    for i, f in sifs.items():
        if i not in my_ifs:
            F.append(f"interface {i}: not an interface of {module} in the model")
        if not f.get("ports"):
            F.append(f"interface {i}: no ports")
        for pt in f.get("ports") or []:
            if not pt.get("name") or pt.get("direction") not in DIRS or not pt.get("width"):
                F.append(f"interface {i}: port {pt.get('name')} needs name, direction in/out, width")
        basis(f"interface {i}", f.get("basis"))
    smts = {x.get("id"): x for x in y.get("methods") or []}
    for x in sorted(my_mts - set(smts)):
        F.append(f"method {x}: in the model, missing from spec.yaml")
    used: set[str] = set()
    for i, x in smts.items():
        if i not in my_mts:
            F.append(f"method {i}: not in the model (add it there first, flagged for the gate)")
        rr = x.get("registers") or []
        if not rr and x.get("issue") not in issues:
            F.append(f"method {i}: no registers and no issue")
        for n in rr:
            if n not in regs:
                F.append(f"method {i}: register {n} not in regs/*.yaml")
            used.add(n.split(".")[0])
        basis(i, x.get("basis"))
    for n in sorted(r for r in regs if "." not in r):
        if n not in used and not re.search(rf"\b{re.escape(n)}\b", text):
            F.append(f"register {n}: realizes no method and no statement names it")
    tp = load(d / "testplan.yaml")
    rkeys = {r[0] for r in rows.get("Requirements") or [] if r}
    if not isinstance(tp, dict) or tp.get("format") != "testplan/1":
        F.append("testplan.yaml: missing or not format testplan/1 (verification scenarios)")
    else:
        tids = [t.get("id") for t in tp.get("testpoints") or []]
        for t in {t for t in tids if tids.count(t) > 1}:
            F.append(f"{t}: duplicate scenario id")
        shown: set[str] = set()
        for t in tp.get("testpoints") or []:
            if not re.fullmatch(rf"{re.escape(P)}-T\d+", str(t.get("id"))):
                F.append(f"{t.get('id')}: scenario id not of the form {P}-T<n>")
            for k in ("name", "stimulus"):
                if not t.get(k):
                    F.append(f"{t.get('id')}: scenario without {k}")
            if not (t.get("test") or t.get("check")):
                F.append(f"{t.get('id')}: scenario without test or check")
            for x in t.get("shows") or []:
                if x not in rkeys:
                    F.append(f"{t.get('id')}: shows {x}, not a requirement of spec.md")
            shown |= set(t.get("shows") or [])
        for r in sorted(rkeys - shown):
            F.append(f"{r}: shown by no verification scenario")
    return F


GOOD_MD = """# mod: module specification

## Overview

Does a thing.

## Context

| Key | Statement | Basis |
|---|---|---|
| M-1 | Owns the thing. | AAAAAA, RC-001 |

## Parameters

Data: `spec.yaml#parameters`

## Clock domains

Data: `spec.yaml#clocks`, `spec.yaml#resets`

## Interfaces

Data: `spec.yaml#interfaces`

## Register map

Data: `regs/mod.yaml`

| Key | Statement | Basis |
|---|---|---|
| M-2 | STAT resets to 0. | M-R1 |

## Operation

| Key | Statement | Basis |
|---|---|---|
| M-3 | On reset the module is idle. | M-R1 |

## Features

| Key | Statement | Basis |
|---|---|---|
| M-F1 | Tone. | M-R1 |

## Methods

Data: `spec.yaml#methods`

## Error and status

| Key | Statement | Basis |
|---|---|---|

## Performance

Data: `spec.yaml#budgets`

## Requirements

| Key | Statement | Kind | Verification | Basis |
|---|---|---|---|---|
| M-R1 | The mod shall do it. | allocated | test | AAAAAA |
| M-R2 | The mod shall be fast. | derived | analysis | M-D1 |

Held by an issue: `spec.yaml#held`

## Verification

| Key | Statement | Basis |
|---|---|---|
| M-V1 | Acceptance: bit-exact; oracle: ISS-1; testplan: ISS-1. | M-R1 |

## Decisions

Data: `spec.yaml#decisions`
"""


def selftest() -> int:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        docs = archmodel.fixture()
        docs["model"]["elements"].append({"id": "wrapped", "name": "W", "parent": "mod", "kind": "ip", "origin": "off-the-shelf",
                                          "function": "f", "basis": ["AAAAAA"], "part_type": "xchip"})
        archmodel.write_fixture(p, docs)
        (p / "arch/modules/mod/regs").mkdir(parents=True)
        (p / "arch/recovery/mod.yaml").write_text(yaml.safe_dump({"element": "mod", "thread": "t", "candidates": [{"id": "RC-001"}]}))
        (p / "arch/modules/mod/regs/mod.yaml").write_text(yaml.safe_dump({"block": {"name": "MOD", "registers": [
            {"name": "CTRL", "fields": [{"name": "EN"}]}, {"name": "STAT", "fields": [{"name": "X"}]}]}}))
        good = {
            "module": "mod", "key_prefix": "M",
            "parameters": [{"id": "N", "value": 3, "range": "1 to 4", "unit": "-", "basis": ["M-R1"]},
                           {"id": "RATE", "value": {"a": 2, "b": 3}, "range": "1 to 4 GHz", "unit": "GHz", "profile": "wrapped#rate", "basis": ["M-R1"]}],
            "clocks": [{"id": "clk", "period": "ISS-1", "basis": ["ISS-1"]}],
            "resets": [{"id": "rst", "clock": "clk", "basis": ["M-R1"]}],
            "interfaces": [{"id": "if1", "protocol": "AXI4-Lite", "ports": [{"name": "s_axi", "direction": "in", "width": 32}], "basis": ["M-R1"]}],
            "methods": [{"id": "mod.set", "purpose": "p", "registers": ["CTRL.EN"], "basis": ["M-R1"]}],
            "budgets": [{"id": "LAT", "value": 10, "unit": "cycles", "basis": ["M-R2"]}],
            "held": [{"requirement": "BBBBBB", "issue": "ISS-1"}, {"requirement": "DDDDDD", "issue": "ISS-1"}],
            "decisions": [{"id": "M-D1", "question": "q", "options": ["a", "b"], "choice": "a", "rationale": "r", "anchors": ["SD-001"]}],
        }
        (p / "arch/modules/mod/testplan.yaml").write_text(yaml.safe_dump({"format": "testplan/1", "testpoints": [
            {"id": "M-T1", "name": "n", "shows": ["M-R1", "M-R2"], "test": "test_x", "stimulus": "s"}]}))
        md = p / "arch/modules/mod/spec.md"
        ym = p / "arch/modules/mod/spec.yaml"

        def run(g, text, mod="mod"):
            ym.write_text(yaml.safe_dump(g))
            md.write_text(text)
            return check(p, "t", mod)

        bad = run(good, GOOD_MD)
        if bad:
            print("selftest: good input fails:", bad)
            return 1

        def R(a, b):
            return lambda g, t: (g, t.replace(a, b))

        def Y(f):
            def seed(g, t):
                f(g)
                return g, t
            return seed

        cat_f = p / "eli/opscon.yaml"

        def C(f):  # a seed on the catalogue: the scope of the subrequirements
            def seed(g, t):
                c = copy.deepcopy(docs["cat"])
                f(c)
                cat_f.write_text(yaml.safe_dump(c))
                return g, t
            return seed

        thr_f = p / "arch/threads/t.yaml"

        def T(f):  # a seed on the thread file
            def seed(g, t):
                th = copy.deepcopy(docs["thr"])
                f(th)
                thr_f.write_text(yaml.safe_dump(th))
                return g, t
            return seed

        seeds = {
            "not a developed pl-module": None,
            "mod is excluded by the thread t": T(lambda th: th.update(excludes=[{"element": "mod", "ruling": "r"}])),
            "mod is not an element of the thread t": T(lambda th: th.update(scenarios=[])),
            "differ from the template order": R("## Features", "## Feature list"),
            "duplicate key": R("| M-3 |", "| M-2 |"),
            "key not of the form": R("| M-3 |", "| X-3 |"),
            "needs 5 columns": R("| allocated | test |", "| allocated |"),
            "does not resolve": R("| M-1 | Owns the thing. | AAAAAA, RC-001 |", "| M-1 | Owns the thing. | RC-999 |"),
            "no basis": R("| M-1 | Owns the thing. | AAAAAA, RC-001 |", "| M-1 | Owns the thing. |  |"),
            "kind '": R("| allocated | test |", "| copied | test |"),
            "verification '": R("| allocated | test |", "| allocated | review |"),
            "not from a statement": R("| allocated | test | AAAAAA |", "| allocated | test | AAAAAA, M-1 |"),
            "without a system subrequirement": R("| allocated | test | AAAAAA |", "| allocated | test | SD-001 |"),
            "without a decision": R("| derived | analysis | M-D1 |", "| derived | analysis | AAAAAA |"),
            "no acceptance": R("| M-V1 | Acceptance: bit-exact; oracle: ISS-1; testplan: ISS-1. | M-R1 |\n", ""),
            "neither covered": Y(lambda g: g.update(held=[])),
            "coverage: EEEEEE": C(lambda c: c["coverage"]["uncovered"].append({"requirement": "EEEEEE", "group": "constraint", "reason": "r"})),
            "held BBBBBB": Y(lambda g: g["held"][0].update(issue="ISS-9")),
            "no such key": R("`spec.yaml#budgets`", "`spec.yaml#budget`"),
            "not pointed to": R("Data: `spec.yaml#budgets`", "Budgets above."),
            "file missing": R("`regs/mod.yaml`", "`regs/none.yaml`"),
            "2 to 4 options": Y(lambda g: g["decisions"][0].update(options=["a"], choice="a")),
            "choice is not": Y(lambda g: g["decisions"][0].update(choice="z")),
            "legal range": Y(lambda g: g["parameters"][0].pop("range")),
            "(device model range of wrapped#rate)": Y(lambda g: g["parameters"][1].update(unit="MHz")),
            "not a profile item of the device model": Y(lambda g: g["parameters"][1].update(profile="wrapped#nope")),
            "is not held or wrapped by mod": Y(lambda g: g["parameters"][1].update(profile="DEVDEV#rate")),
            "missing from spec.yaml": Y(lambda g: g.update(interfaces=[])),
            "no ports": Y(lambda g: g["interfaces"][0].pop("ports")),
            "needs name, direction": Y(lambda g: g["interfaces"][0]["ports"][0].update(direction="both")),
            "in the model, missing": Y(lambda g: g.update(methods=[])),
            "not in the model": Y(lambda g: g["methods"].append({"id": "mod.get", "registers": ["STAT"], "basis": ["M-R1"]})),
            "no registers and no issue": Y(lambda g: g["methods"][0].pop("registers")),
            "not in regs": Y(lambda g: g["methods"][0].update(registers=["NOPE"])),
            "shown by no verification scenario": R("| M-R2 | The mod shall be fast. | derived | analysis | M-D1 |", "| M-R2 | The mod shall be fast. | derived | analysis | M-D1 |\n| M-R3 | The mod shall be small. | derived | analysis | M-D1 |"),
            "realizes no method": R("| M-2 | STAT resets to 0. | M-R1 |", "| M-2 | It resets to 0. | M-R1 |"),
        }
        ok = True
        for name, seed in seeds.items():
            if seed is None:
                res = run(good, GOOD_MD, "drv")
            else:
                g, t = seed(copy.deepcopy(good), GOOD_MD)
                res = run(g, t)
            cat_f.write_text(yaml.safe_dump(docs["cat"]))
            thr_f.write_text(yaml.safe_dump(docs["thr"]))
            hit = any(name in x for x in res)
            print(f"{'OK  ' if hit else 'MISS'} {name}" + ("" if hit else f"  {res}"))
            ok &= hit
        return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 4:
        print(__doc__)
        return 1
    F = check(Path(argv[1]), argv[2], argv[3])
    for x in F:
        print("FAIL", x)
    print("OK" if not F else f"{len(F)} failure(s)")
    return 0 if not F else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
