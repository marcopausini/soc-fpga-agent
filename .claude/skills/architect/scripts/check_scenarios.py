# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Check the operational scenarios and flows of a thread (spec process.md §5, §7).

Usage:
  uv run check_scenarios.py <project> <thread>   # arch/scenarios/<thread>.yaml against arch/model/<thread>.yaml
  uv run check_scenarios.py --selftest
Exit 0 OK, 2 failures, 1 error.
"""
import copy
import re
import sys
import tempfile
from pathlib import Path

import yaml

REG = re.compile(r"\b(register|REG_[A-Z0-9_]+|0x[0-9A-Fa-f]+)\b", re.I)
KINDS = {"call", "message", "wait", "reply", "invoke"}


def graph_ids(project: Path) -> set[str]:
    ids: set[str] = set()
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        ids |= set(re.findall(r"^\s*-?\s*id:\s*['\"]?([A-Z0-9]{6})['\"]?\s*$", f.read_text(), re.M))
    return ids


def check(project: Path, thread: str) -> list[str]:
    F: list[str] = []
    sp = project / f"arch/scenarios/{thread}.yaml"
    if not sp.exists():
        return [f"schema: {sp.relative_to(project)} missing"]
    s = yaml.safe_load(sp.read_text()) or {}
    m = yaml.safe_load((project / f"arch/model/{thread}.yaml").read_text()) or {}
    tree = {x["id"]: x for x in (yaml.safe_load((project / "syr/context/product-tree.yaml").read_text()) or {}).get("items", [])}
    els = {e["id"]: e for e in m.get("elements") or []}
    mts = {x["id"]: x for x in m.get("methods") or []}
    reqs = graph_ids(project)
    issues = set(re.findall(r"\bISS-\d+\b", (project / "syr/issues.md").read_text()))

    def passive(x: str) -> bool:  # external system or hardware part: may exchange plain messages
        e = els.get(x)
        if e:
            return e.get("kind") in {"external", "device"}
        return x in tree

    def trace_ok(owner: str, t) -> None:
        if not t:
            F.append(f"{owner}: no trace")
        for x in t or []:
            if x.startswith("ISS-"):
                if x not in issues:
                    F.append(f"{owner}: {x} not in syr/issues.md")
            elif x not in reqs:
                F.append(f"{owner}: {x} not in syr/graph")

    seen: set[str] = set()
    sids = {x.get("id") for x in s.get("scenarios") or []}
    for sc in s.get("scenarios") or []:
        sid = sc.get("id", "?")
        if sid in seen:
            F.append(f"{sid}: duplicate id")
        seen.add(sid)
        for k in ("name", "trigger", "outcome"):
            if not sc.get(k):
                F.append(f"{sid}: no {k}")
        trace_ok(sid, sc.get("satisfies"))
        lifelines = sc.get("lifelines") or []
        for x in lifelines:
            if x not in els and x not in tree:
                F.append(f"{sid}: lifeline {x} not an element or product-tree item")
        if not sc.get("steps"):
            F.append(f"{sid}: no steps")
        if "call: " in yaml.safe_dump(sc.get("steps") or []) and not sc.get("on_call_failure"):
            F.append(f"{sid}: no on_call_failure rule")

        def walk(steps, path: str) -> None:
            for i, st in enumerate(steps or [], 1):
                o = f"{sid} step {path}{i}"
                kind = next((k for k in KINDS if k in st), None)
                if kind is None:
                    F.append(f"{o}: needs one of {sorted(KINDS)}")
                    continue
                a, b = st.get("from"), st.get("to")
                for x in (a, b) if kind not in ("wait", "invoke") else (a,):
                    if x not in lifelines:
                        F.append(f"{o}: {x} not a lifeline")
                if kind == "call":
                    mt = mts.get(st["call"])
                    if not mt:
                        F.append(f"{o}: call {st['call']} not a declared method")
                    elif mt.get("element") != b:
                        F.append(f"{o}: call {st['call']} is not a method of {b}")
                if kind == "message" and not (passive(a) or passive(b)):
                    F.append(f"{o}: message between two software or PL elements: use a declared method")
                if kind == "invoke" and (st["invoke"] not in sids or st["invoke"] == sid):
                    F.append(f"{o}: invoke {st['invoke']} not another scenario of the thread")
                if kind == "wait":
                    w = st["wait"] or {}
                    if not w.get("condition"):
                        F.append(f"{o}: wait without a condition")
                    if not w.get("deadline") and not str(w.get("issue", "")).startswith("ISS-"):
                        F.append(f"{o}: wait without a deadline or a TBD issue")
                if REG.search(yaml.safe_dump(st)):
                    F.append(f"{o}: names a register (AD-05)")
                trace_ok(o, st.get("traces"))
                for j, alt in enumerate(st.get("alt") or [], 1):
                    if not alt.get("when"):
                        F.append(f"{o} alt {j}: no condition")
                    walk(alt.get("steps"), f"{path}{i}.{j}.")

        walk(sc.get("steps"), "")
    return F


def selftest() -> int:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        for sub in ("syr/graph", "syr/context", "arch/model", "arch/scenarios"):
            (p / sub).mkdir(parents=True)
        (p / "syr/graph/a.yaml").write_text("rows:\n- id: AAAAAA\n")
        (p / "syr/issues.md").write_text("| ISS-1 | x |\n")
        (p / "syr/context/product-tree.yaml").write_text(yaml.safe_dump({"items": [{"id": "MGRMGR"}]}))
        (p / "arch/model/t.yaml").write_text(yaml.safe_dump({
            "elements": [{"id": "app", "kind": "ps-component"}, {"id": "mod", "kind": "pl-module"}],
            "methods": [{"id": "mod.set", "element": "mod"}]}))
        good = {"scenarios": [{"id": "OS-01", "name": "n", "trigger": "t", "outcome": "o", "satisfies": ["AAAAAA"], "on_call_failure": "X_ACCESS; stop",
                               "lifelines": ["MGRMGR", "app", "mod"],
                               "steps": [{"from": "MGRMGR", "to": "app", "message": "enable", "traces": ["AAAAAA"]},
                                         {"from": "app", "to": "mod", "call": "mod.set", "traces": ["AAAAAA"],
                                          "alt": [{"when": "fails", "steps": [{"from": "app", "to": "MGRMGR", "reply": "error", "traces": ["ISS-1"]}]}]},
                                         {"from": "app", "wait": {"condition": "locked", "issue": "ISS-1"}, "traces": ["ISS-1"]}]}]}
        f = p / "arch/scenarios/t.yaml"
        f.write_text(yaml.safe_dump(good))
        bad = check(p, "t")
        if bad:
            print("selftest: good input fails:", bad)
            return 1
        S = lambda g: g["scenarios"][0]
        seeds = {
            "duplicate id": lambda g: g["scenarios"].append(copy.deepcopy(S(g))),
            "no trigger": lambda g: S(g).pop("trigger"),
            "no trace": lambda g: S(g).update(satisfies=[]),
            "not in syr/graph": lambda g: S(g).update(satisfies=["ZZZZZZ"]),
            "lifeline": lambda g: S(g)["lifelines"].append("ghost"),
            "no steps": lambda g: S(g).update(steps=[]),
            "needs one of": lambda g: S(g)["steps"][0].pop("message"),
            "not a lifeline": lambda g: S(g)["steps"][0].update(to="mod2"),
            "not a declared method": lambda g: S(g)["steps"][1].update(call="mod.nope"),
            "is not a method of": lambda g: S(g)["steps"][1].update(to="app", **{"from": "mod"}),
            "use a declared method": lambda g: S(g)["steps"][1].update(message="poke"),
            "without a condition": lambda g: S(g)["steps"][2]["wait"].pop("condition"),
            "deadline or a TBD": lambda g: S(g)["steps"][2]["wait"].pop("issue"),
            "not another scenario": lambda g: S(g)["steps"].append({"from": "app", "invoke": "OS-99", "traces": ["AAAAAA"]}),
            "no on_call_failure": lambda g: S(g).pop("on_call_failure"),
            "names a register": lambda g: S(g)["steps"][0].update(message="write register ENABLE"),
            "not in syr/issues.md": lambda g: S(g)["steps"][2].update(traces=["ISS-99"]),
            "alt 1: no condition": lambda g: S(g)["steps"][1]["alt"][0].pop("when"),
        }
        ok = True
        for name, seed in seeds.items():
            g = copy.deepcopy(good)
            seed(g)
            if "use a declared method" in name:
                S(g)["steps"][1].pop("call")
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
