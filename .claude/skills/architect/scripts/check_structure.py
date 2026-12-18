# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Check the structure and allocation of level 1, the whole system (spec process.md §4, §7).

Usage:
  uv run check_structure.py <project>   # reads arch/model/system.yaml, every file of arch/recovery/, arch/threads/*.yaml
  uv run check_structure.py --selftest
Exit 0 OK, 2 failures, 1 error.
"""
import copy
import re
import sys
import tempfile
from pathlib import Path

import yaml

import req_texts

KINDS = {"pl-module", "ps-component", "device"}
ORIGINS = {"developed", "off-the-shelf"}
METHOD_FIELDS = {"purpose", "parameters", "precondition", "completion", "idempotent"}
THREAD_KEYS = {"thread", "scope", "scenarios", "agrees_with", "mapping"}


def load(p: Path):
    return yaml.safe_load(p.read_text()) if p.exists() else None


def graph_ids(project: Path) -> set[str]:
    ids: set[str] = set()
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        ids |= set(re.findall(r"^\s*-?\s*id:\s*['\"]?([A-Z0-9]{6})['\"]?\s*$", f.read_text(), re.M))
    return ids


def check(project: Path) -> list[str]:
    F: list[str] = []
    m = load(project / "arch/model/system.yaml")
    if not isinstance(m, dict):
        return ["schema: arch/model/system.yaml missing or not a mapping"]
    tree = load(project / "syr/context/product-tree.yaml") or {}
    tree_ids = {x["id"] for x in tree.get("items", [])}
    reqs = graph_ids(project)
    pf = load(project / "syr/stated/passages.yaml")
    passages = {x.get("id") for x in (pf.get("passages") or [] if isinstance(pf, dict) else []) if isinstance(x, dict)}
    issues = set(re.findall(r"\bISS-\d+\b", (project / "syr/issues.md").read_text())) if (project / "syr/issues.md").exists() else set()
    rc = {c["id"]: c for f in sorted((project / "arch/recovery").glob("*.yaml")) for c in (load(f) or {}).get("candidates") or []}
    els = {e.get("id"): e for e in m.get("elements") or []}
    ifs = {i.get("id"): i for i in m.get("interfaces") or []}
    mts = {x.get("id"): x for x in m.get("methods") or []}
    dcs = {d.get("id"): d for d in m.get("decisions") or []}
    clk = {c.get("id"): c for c in (m.get("clocks") or []) + (m.get("resets") or [])}
    all_ids = [x.get("id") for k in ("elements", "interfaces", "methods", "decisions", "clocks", "resets", "crossings") for x in m.get(k) or []]
    for x in {i for i in all_ids if all_ids.count(i) > 1}:
        F.append(f"{x}: duplicate id")

    def basis(owner: str, b) -> None:
        if not b:
            F.append(f"{owner}: no basis")
        for x in b or []:
            if re.fullmatch(r"[A-Z0-9]{6}", x):
                if x not in reqs and x not in passages:
                    F.append(f"{owner}: basis {x} not in syr/graph or syr/stated/passages.yaml")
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
        if len(opts) < 2:
            F.append(f"{i}: decision needs at least 2 options")
        if d.get("choice") not in opts:
            F.append(f"{i}: choice is not one of the options")
        for k in ("question", "rationale"):
            if not d.get(k):
                F.append(f"{i}: no {k}")
        if not d.get("anchors"):
            F.append(f"{i}: no anchor")
    for c in m.get("crossings") or []:
        i = c.get("id")
        for k in ("from", "to"):
            if c.get(k) not in clk:
                F.append(f"{i}: crossing {k} {c.get(k)} not a clock or reset of the model")
        if c.get("at") not in els and c.get("at") not in ifs:
            F.append(f"{i}: crossing at {c.get('at')} not an element or interface")
        basis(i, c.get("basis"))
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
    count: dict[str, int] = {}
    for a in m.get("allocations") or []:
        count[a.get("requirement")] = count.get(a.get("requirement"), 0) + 1
    for r, n in count.items():
        if n > 1:
            F.append(f"allocation: {r} has {n} allocation records, needs exactly one")
    for r, (kind, _, _, _) in sorted(req_texts.collect(project).items()):
        if kind in ("row", "sub", "reworded") and r not in count:
            F.append(f"allocation: subrequirement {r} has no allocation record and no issue")
    for t in tree.get("items", []):  # every first-level element of the product tree is represented
        if t.get("kind") == "element":
            reached = False
            for i in els:
                p, seen = i, set()
                while p in els and p not in seen:
                    seen.add(p)
                    p = els[p].get("parent")
                if p == t["id"]:
                    reached = True
                    break
            if not reached:
                F.append(f"{t['id']}: first-level element of the product tree has no element in the model")
    for f in sorted((project / "arch/threads").glob("*.yaml")):  # no allocation outside level 1
        extra = set(load(f) or {}) - THREAD_KEYS
        if extra:
            F.append(f"{f.name}: thread file holds {sorted(extra)}, outside {sorted(THREAD_KEYS)} (no allocation outside level 1)")
    return F


def selftest() -> int:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        for sub in ("syr/graph", "syr/stated", "syr/context", "arch/model", "arch/recovery", "arch/threads"):
            (p / sub).mkdir(parents=True)
        (p / "syr/graph/a.yaml").write_text("rows:\n- id: AAAAAA\n  sid: S1\n  text: t\n  subrequirements:\n  - id: BBBBBB\n    text: u\nparameters:\n- id: PPPPPP\n  name: n\n  value: 1\n")
        (p / "syr/stated/passages.yaml").write_text(yaml.safe_dump({"passages": [{"id": "QQQQQQ", "text": "t"}]}))
        (p / "syr/issues.md").write_text("| ISS-1 | x |\n")
        (p / "syr/context/product-tree.yaml").write_text(yaml.safe_dump({"items": [
            {"id": "PLPLPL", "kind": "element"}, {"id": "PSPSPS", "kind": "element"}, {"id": "EXTEXT", "kind": "external"}]}))
        (p / "arch/recovery/system.yaml").write_text(yaml.safe_dump({"candidates": [{"id": "RC-001", "level": "system", "outcome": "taken"}]}))
        (p / "arch/recovery/mod.yaml").write_text(yaml.safe_dump({"element": "mod", "thread": "t", "candidates": [{"id": "RC-002", "level": "pl", "outcome": "taken"}]}))
        thread = {"thread": "t", "scope": "s", "scenarios": ["OPS-01"], "mapping": []}
        tf = p / "arch/threads/t.yaml"
        good = {
            "elements": [
                {"id": "mod", "name": "m", "parent": "PLPLPL", "kind": "pl-module", "origin": "developed", "function": "f", "basis": ["AAAAAA"]},
                {"id": "drv", "name": "d", "parent": "PSPSPS", "kind": "ps-component", "origin": "developed", "function": "f", "basis": ["RC-001"]},
                {"id": "sub", "name": "s", "parent": "mod", "kind": "pl-module", "origin": "developed", "function": "f", "basis": ["AAAAAA"]},
                {"id": "dev", "name": "v", "parent": "PLPLPL", "kind": "device", "origin": "off-the-shelf", "function": "f", "basis": ["SD-001", "QQQQQQ"]}],
            "interfaces": [{"id": "if1", "ends": ["drv", "mod"], "items": ["control"], "methods": ["mod.set"], "basis": ["AAAAAA"]}],
            "methods": [
                {"id": "mod.set", "element": "mod", "purpose": "set it", "parameters": [], "precondition": "p", "completion": "c", "idempotent": "yes", "basis": ["AAAAAA"]},
                {"id": "dev.init", "element": "dev", "purpose": "init", "vendor": "vendor driver", "basis": ["AAAAAA"]}],
            "clocks": [{"id": "clk", "source": "dev", "consumers": ["mod"], "basis": ["AAAAAA"]}],
            "resets": [{"id": "rst", "source": "dev", "consumers": ["mod"], "basis": ["AAAAAA"]}],
            "crossings": [{"id": "X-1", "from": "clk", "to": "rst", "at": "mod", "basis": ["AAAAAA"]}],
            "decisions": [{"id": "SD-001", "question": "q", "options": ["a", "b"], "choice": "a", "rationale": "r", "anchors": ["RC-001"]}],
            "allocations": [{"requirement": "AAAAAA", "to": ["mod"]}, {"requirement": "BBBBBB", "issue": "ISS-1"}],
        }
        f = p / "arch/model/system.yaml"

        def put(g, th=thread):
            f.write_text(yaml.safe_dump(g))
            tf.write_text(yaml.safe_dump(th))

        put(good)
        bad = check(p)
        if bad:
            print("selftest: good input fails:", bad)
            return 1
        seeds = {
            "duplicate id": lambda g: g["elements"].append(dict(g["elements"][0])),
            "kind": lambda g: g["elements"][0].update(kind="box"),
            "origin": lambda g: g["elements"][0].update(origin="bought"),
            "parent": lambda g: g["elements"][0].update(parent="NOPE"),
            "parent cycle": lambda g: (g["elements"][0].update(parent="sub"), g["elements"][2].update(parent="mod")),
            "no function": lambda g: g["elements"][0].pop("function"),
            "no basis": lambda g: g["elements"][0].update(basis=[]),
            "not in syr/graph or syr/stated/passages.yaml": lambda g: g["elements"][0].update(basis=["ZZZZZZ"]),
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
            "at least 2 options": lambda g: g["decisions"][0].update(options=["a"], choice="a"),
            "choice is not": lambda g: g["decisions"][0].update(choice="c"),
            "no anchor": lambda g: g["decisions"][0].pop("anchors"),
            "crossing from ghost": lambda g: g["crossings"][0].update({"from": "ghost"}),
            "crossing at nowhere": lambda g: g["crossings"][0].update(at="nowhere"),
            "target": lambda g: g["allocations"][0].update(to=["ghost"]),
            "neither targets": lambda g: g["allocations"][0].pop("to"),
            "has no allocation record": lambda g: g.update(allocations=g["allocations"][:1]),
            "needs exactly one": lambda g: g["allocations"].append({"requirement": "AAAAAA", "to": ["drv"]}),
            "has no element in the model": lambda g: [e.update(parent="PSPSPS") for e in g["elements"] if e["parent"] == "PLPLPL"] and g["elements"][2].update(parent="drv"),
        }
        ok = True
        for name, seed in seeds.items():
            g = copy.deepcopy(good)
            seed(g)
            put(g)
            hit = any(name in x for x in check(p))
            print(f"{'OK  ' if hit else 'MISS'} {name}")
            ok &= hit
        put(good, {**thread, "allocations": [{"requirement": "AAAAAA", "to": ["mod"]}]})
        hit = any("outside level 1" in x for x in check(p))
        print(f"{'OK  ' if hit else 'MISS'} thread file holds an allocation (outside level 1)")
        ok &= hit
        return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 2:
        print(__doc__)
        return 1
    F = check(Path(argv[1]))
    for x in F:
        print("FAIL", x)
    print("OK" if not F else f"{len(F)} failure(s)")
    return 0 if not F else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
