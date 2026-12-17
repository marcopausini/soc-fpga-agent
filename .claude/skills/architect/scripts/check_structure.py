# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Check the structure and allocation of a thread (spec process.md §4, §7).

Usage:
  uv run check_structure.py <project> <thread>   # reads arch/model/<thread>.yaml and arch/recovery/<thread>.yaml
  uv run check_structure.py --selftest
Exit 0 OK, 2 failures, 1 error.
"""
import copy
import re
import sys
import tempfile
from pathlib import Path

import yaml

KINDS = {"pl-module", "ps-component", "device", "external"}
ORIGINS = {"developed", "off-the-shelf"}
METHOD_FIELDS = {"purpose", "parameters", "precondition", "completion", "idempotent"}


def load(p: Path):
    return yaml.safe_load(p.read_text()) if p.exists() else None


def graph_ids(project: Path) -> set[str]:
    ids: set[str] = set()
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        ids |= set(re.findall(r"^\s*-?\s*id:\s*['\"]?([A-Z0-9]{6})['\"]?\s*$", f.read_text(), re.M))
    return ids


def check(project: Path, thread: str) -> list[str]:
    F: list[str] = []
    m = load(project / f"arch/model/{thread}.yaml")
    rec = load(project / f"arch/recovery/{thread}.yaml") or {}
    if not isinstance(m, dict):
        return [f"schema: arch/model/{thread}.yaml missing or not a mapping"]
    tree = load(project / "syr/context/product-tree.yaml") or {}
    tree_ids = {x["id"] for x in tree.get("items", [])}
    reqs = graph_ids(project)
    issues = set(re.findall(r"\bISS-\d+\b", (project / "syr/issues.md").read_text())) if (project / "syr/issues.md").exists() else set()
    rc = {c["id"]: c for c in rec.get("candidates", [])}
    els = {e.get("id"): e for e in m.get("elements") or []}
    ifs = {i.get("id"): i for i in m.get("interfaces") or []}
    mts = {x.get("id"): x for x in m.get("methods") or []}
    dcs = {d.get("id"): d for d in m.get("decisions") or []}
    clk = {c.get("id"): c for c in (m.get("clocks") or []) + (m.get("resets") or [])}
    all_ids = [x.get("id") for k in ("elements", "interfaces", "methods", "decisions", "clocks", "resets") for x in m.get(k) or []]
    for x in {i for i in all_ids if all_ids.count(i) > 1}:
        F.append(f"{x}: duplicate id")

    def basis(owner: str, b) -> None:
        if not b:
            F.append(f"{owner}: no basis")
        for x in b or []:
            if re.fullmatch(r"[A-Z0-9]{6}", x):
                if x not in reqs:
                    F.append(f"{owner}: basis {x} not in syr/graph")
            elif x.startswith("RC-"):
                c = rc.get(x)
                if not c:
                    F.append(f"{owner}: basis {x} not in the recovery list")
                elif c.get("level") != "system" or c.get("outcome") != "taken":
                    F.append(f"{owner}: basis {x} is not a taken system candidate")
            elif x.startswith("ISS-"):
                if x not in issues:
                    F.append(f"{owner}: basis {x} not in syr/issues.md")
            elif x not in dcs:
                F.append(f"{owner}: basis {x} unknown")

    for i, e in els.items():
        if e.get("kind") not in KINDS:
            F.append(f"{i}: kind '{e.get('kind')}' not in {sorted(KINDS)}")
        if e.get("origin") not in ORIGINS:
            F.append(f"{i}: origin '{e.get('origin')}' not in {sorted(ORIGINS)}")
        if e.get("parent") not in tree_ids and e.get("parent") not in els:
            F.append(f"{i}: parent {e.get('parent')} not in the product tree or the elements")
        if not e.get("function"):
            F.append(f"{i}: no function")
        basis(i, e.get("basis"))
    for i in els:  # cycles
        seen, p = set(), i
        while p in els:
            if p in seen:
                F.append(f"{i}: parent cycle")
                break
            seen.add(p)
            p = els[p].get("parent")
    ends_ok = set(els) | tree_ids
    for i, f in ifs.items():
        ends = f.get("ends") or []
        if len(ends) != 2:
            F.append(f"{i}: needs 2 ends")
        for e in ends:
            if e not in ends_ok:
                F.append(f"{i}: end {e} not an element or product-tree item")
        if not f.get("items"):
            F.append(f"{i}: no items")
        for x in f.get("methods") or []:
            if x not in mts:
                F.append(f"{i}: method {x} not declared")
            elif mts[x].get("element") not in ends:
                F.append(f"{i}: method {x} not on an end of the interface")
        basis(i, f.get("basis"))
    for i, x in mts.items():
        e = els.get(x.get("element"))
        if not e:
            F.append(f"{i}: element {x.get('element')} not declared")
        elif x.get("vendor"):
            if e.get("origin") != "off-the-shelf":
                F.append(f"{i}: vendor method on a developed element")
        else:
            if e.get("kind") != "pl-module" or e.get("origin") != "developed":
                F.append(f"{i}: a specified driver method must be on a developed pl-module (else cite a vendor)")
            miss = METHOD_FIELDS - set(x)
            if miss:
                F.append(f"{i}: lacks {sorted(miss)}")
        if re.search(r"\b(register|REG_|0x[0-9A-Fa-f]+)\b", str(x.get("purpose", ""))):
            F.append(f"{i}: purpose names a register (AD-05)")
        basis(i, x.get("basis"))
    for i, c in clk.items():
        if not c.get("source") or not c.get("consumers"):
            F.append(f"{i}: clock or reset without source or consumers")
        basis(i, c.get("basis"))
    for i, d in dcs.items():
        opts = d.get("options") or []
        if not 2 <= len(opts) <= 4:
            F.append(f"{i}: decision needs 2 to 4 options")
        if d.get("choice") not in opts:
            F.append(f"{i}: choice is not one of the options")
        for k in ("question", "rationale"):
            if not d.get(k):
                F.append(f"{i}: no {k}")
        if not d.get("anchors"):
            F.append(f"{i}: no anchor")
    targets = set(els) | set(ifs)
    allocated: set[str] = set()
    for a in m.get("allocations") or []:
        r = a.get("requirement")
        allocated.add(r)
        if r not in reqs:
            F.append(f"allocation: {r} not in syr/graph")
        if a.get("to"):
            for t in a["to"]:
                if t not in targets:
                    F.append(f"allocation {r}: target {t} not an element or interface")
        elif a.get("issue") not in issues:
            F.append(f"allocation {r}: neither targets nor an issue of syr/issues.md")
    for r in (rec.get("thread") or {}).get("requirements") or []:
        if r not in allocated:
            F.append(f"allocation: thread requirement {r} not allocated")
    return F


def selftest() -> int:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        for sub in ("syr/graph", "syr/context", "arch/model", "arch/recovery"):
            (p / sub).mkdir(parents=True)
        (p / "syr/graph/a.yaml").write_text("rows:\n- id: AAAAAA\n")
        (p / "syr/issues.md").write_text("| ISS-1 | x |\n")
        (p / "syr/context/product-tree.yaml").write_text(yaml.safe_dump({"items": [{"id": "PLPLPL"}, {"id": "PSPSPS"}]}))
        (p / "arch/recovery/t.yaml").write_text(yaml.safe_dump({"thread": {"requirements": ["AAAAAA"]}, "candidates": [
            {"id": "RC-001", "level": "system", "outcome": "taken"}, {"id": "RC-002", "level": "pl", "outcome": "taken"}]}))
        good = {
            "elements": [
                {"id": "mod", "name": "m", "parent": "PLPLPL", "kind": "pl-module", "origin": "developed", "function": "f", "basis": ["AAAAAA"]},
                {"id": "drv", "name": "d", "parent": "PSPSPS", "kind": "ps-component", "origin": "developed", "function": "f", "basis": ["RC-001"]},
                {"id": "dev", "name": "v", "parent": "PLPLPL", "kind": "device", "origin": "off-the-shelf", "function": "f", "basis": ["SD-001"]}],
            "interfaces": [{"id": "if1", "ends": ["drv", "mod"], "items": ["control"], "methods": ["mod.set"], "basis": ["AAAAAA"]}],
            "methods": [
                {"id": "mod.set", "element": "mod", "purpose": "set it", "parameters": [], "precondition": "p", "completion": "c", "idempotent": "yes", "basis": ["AAAAAA"]},
                {"id": "dev.init", "element": "dev", "purpose": "init", "vendor": "vendor driver", "basis": ["AAAAAA"]}],
            "clocks": [{"id": "clk", "source": "dev", "consumers": ["mod"], "basis": ["AAAAAA"]}],
            "decisions": [{"id": "SD-001", "question": "q", "options": ["a", "b"], "choice": "a", "rationale": "r", "anchors": ["RC-001"]}],
            "allocations": [{"requirement": "AAAAAA", "to": ["mod"]}],
        }
        f = p / "arch/model/t.yaml"
        f.write_text(yaml.safe_dump(good))
        bad = check(p, "t")
        if bad:
            print("selftest: good input fails:", bad)
            return 1
        seeds = {
            "duplicate id": lambda g: g["elements"].append(dict(g["elements"][0])),
            "kind": lambda g: g["elements"][0].update(kind="box"),
            "origin": lambda g: g["elements"][0].update(origin="bought"),
            "parent": lambda g: g["elements"][0].update(parent="NOPE"),
            "parent cycle": lambda g: (g["elements"][0].update(parent="drv"), g["elements"][1].update(parent="mod")),
            "no function": lambda g: g["elements"][0].pop("function"),
            "no basis": lambda g: g["elements"][0].update(basis=[]),
            "not in syr/graph": lambda g: g["elements"][0].update(basis=["ZZZZZZ"]),
            "not a taken system candidate": lambda g: g["elements"][0].update(basis=["RC-002"]),
            "needs 2 ends": lambda g: g["interfaces"][0].update(ends=["drv"]),
            "end ": lambda g: g["interfaces"][0].update(ends=["drv", "nowhere"]),
            "no items": lambda g: g["interfaces"][0].pop("items"),
            "not declared": lambda g: g["interfaces"][0].update(methods=["mod.nope"]),
            "not on an end": lambda g: g["interfaces"][0].update(methods=["dev.init"]),
            "vendor method on a developed": lambda g: g["methods"][0].update(vendor="x"),
            "must be on a developed pl-module": lambda g: g["methods"][1].pop("vendor"),
            "lacks": lambda g: g["methods"][0].pop("completion"),
            "names a register": lambda g: g["methods"][0].update(purpose="write register ENABLE"),
            "without source": lambda g: g["clocks"][0].pop("source"),
            "2 to 4 options": lambda g: g["decisions"][0].update(options=["a"], choice="a"),
            "choice is not": lambda g: g["decisions"][0].update(choice="c"),
            "no anchor": lambda g: g["decisions"][0].pop("anchors"),
            "target": lambda g: g["allocations"][0].update(to=["ghost"]),
            "neither targets": lambda g: g["allocations"][0].pop("to"),
            "not allocated": lambda g: g.update(allocations=[]),
        }
        ok = True
        for name, seed in seeds.items():
            g = copy.deepcopy(good)
            seed(g)
            f.write_text(yaml.safe_dump(g))
            hit = any(name in x for x in check(p, "t"))
            print(f"{'OK  ' if hit else 'MISS'} {name}")
            ok &= hit
        return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 3:
        print(__doc__)
        return 1
    F = check(Path(argv[1]), argv[2])
    for x in F:
        print("FAIL", x)
    print("OK" if not F else f"{len(F)} failure(s)")
    return 0 if not F else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
