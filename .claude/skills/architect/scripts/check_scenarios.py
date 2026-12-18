# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Check the operational scenarios and flows of a thread (spec process.md §5, §7).

Usage:
  uv run check_scenarios.py <project> <thread>   # the thread's view (archmodel.py): arch/threads/<thread>.yaml, eli/opscon.yaml, arch/model/system.yaml
  uv run check_scenarios.py --selftest
Exit 0 OK, 2 failures, 1 error.
"""
import copy
import re
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel

REG = re.compile(r"\b(register|REG_[A-Z0-9_]+|0x[0-9A-Fa-f]+)\b", re.I)
KINDS = {"call", "message", "wait", "reply", "invoke"}


def graph_ids(project: Path) -> set[str]:
    ids: set[str] = set()
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        ids |= set(re.findall(r"^\s*-?\s*id:\s*['\"]?([A-Z0-9]{6})['\"]?\s*$", f.read_text(), re.M))
    return ids


def check(project: Path, thread: str) -> list[str]:
    F: list[str] = []
    if archmodel.load_thread(project, thread) is None:
        return [f"schema: arch/threads/{thread}.yaml missing"]
    if not (project / "arch/model/system.yaml").exists():
        return ["schema: arch/model/system.yaml missing"]
    th = archmodel.load_thread(project, thread) or {}
    m = archmodel.load_model(project)
    cat = archmodel.load_catalogue(project)
    v = archmodel.thread_view(project, thread)
    items = {x["id"]: x for x in (yaml.safe_load((project / "syr/context/product-tree.yaml").read_text()) or {}).get("items", [])}
    tree = {i: x for i, x in items.items() if x.get("kind") in ("external", "interface", "element")}  # actors, external interfaces; first-level elements are in level 1 (spec §4 done)
    ifs = [i for i in m.get("interfaces") or [] if len(i.get("ends") or []) == 2]
    els = {e["id"]: e for e in m.get("elements") or []}
    mts = {x["id"]: x for x in m.get("methods") or []}
    csc = {s.get("id"): s for s in cat.get("scenarios") or []}
    wsf = {w.get("id") for w in m.get("subfunctions") or []}
    flows = {f.get("scenario") for f in m.get("flows") or []}
    reqs = graph_ids(project)
    issues = set(re.findall(r"\bISS-\d+\b", (project / "syr/issues.md").read_text()))

    def passive(x: str) -> bool:  # external system or hardware part: may exchange plain messages
        e = els.get(x)
        if e:
            return e.get("kind") == "device"
        return x in tree

    def crosses(a: str, b: str, method: str | None) -> bool:
        """An interface of the model whose ends are a and b, or (a call) one that lists the method and has b as an end."""
        for i in ifs:
            if set(i["ends"]) == {a, b}:
                return True
            if method and method in (i.get("methods") or []) and b in i["ends"]:
                return True
        return False

    def trace_ok(owner: str, t) -> None:
        if not t:
            F.append(f"{owner}: no trace")
        for x in t or []:
            if x.startswith("ISS-"):
                if x not in issues:
                    F.append(f"{owner}: {x} not in syr/issues.md")
            elif x not in reqs:
                F.append(f"{owner}: {x} not in syr/graph")

    for i in v["unresolved"]:
        F.append(f"{i}: not in the catalogue" if not str(i).startswith("WSF-") else f"{i}: subfunction not in the model")
    for i in v["scenarios"]:
        if not i.startswith("WSF-") and csc[i].get("level") != "summary" and i not in flows:
            F.append(f"{i}: no flow in the model")
    ids = [f.get("scenario") for f in m.get("flows") or []] + [w.get("id") for w in m.get("subfunctions") or []]
    for x in sorted({i for i in v["scenarios"] if ids.count(i) > 1}):
        F.append(f"{x}: duplicate id")
    for j, e in enumerate(th.get("mapping") or [], 1):
        to = e.get("to")
        if to:
            if to not in csc and to not in wsf:
                F.append(f"mapping {e.get('was', j)}: to {to} not in the catalogue or the subfunctions of the model")
        elif not e.get("reason"):
            F.append(f"mapping {e.get('was', j)}: neither to nor reason")

    sids = set(v["scenarios"])
    bodies = [(f["scenario"], f) for f in v["flows"]] + [(w["id"], w) for w in v["subfunctions"]]
    for sid, sc in bodies:
        if sid.startswith("WSF-"):
            for k in ("name", "trigger", "outcome"):
                if not sc.get(k):
                    F.append(f"{sid}: no {k}")
            trace_ok(sid, sc.get("satisfies"))
        lifelines = sc.get("lifelines") or []
        for x in lifelines:
            if x not in els and x not in tree:
                F.append(f"{sid}: lifeline {x} not an item of the product tree nor an element of the model")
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
                if kind == "call" and a in els and b in els and not crosses(a, b, st["call"]):
                    F.append(f"{o}: call {st['call']} from {a} to {b} crosses no interface of the model")
                if kind in ("message", "reply") and (a in els) != (b in els) and not crosses(a, b, None):
                    F.append(f"{o}: {kind} between {a} and {b} goes over no interface of the model")
                if kind == "message" and not (passive(a) or passive(b)):
                    F.append(f"{o}: message between two software or PL elements: use a declared method")
                if kind == "invoke" and (st["invoke"] not in sids or st["invoke"] == sid):
                    F.append(f"{o}: invoke {st['invoke']} not another scenario of the thread's view")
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
        docs = archmodel.fixture()
        archmodel.write_fixture(p, docs)
        bad = check(p, "t")
        if bad:
            print("selftest: good input fails:", bad)
            return 1
        FL = lambda g: g["model"]["flows"][0]
        WS = lambda g: g["model"]["subfunctions"][0]
        seeds = {
            "not in the catalogue": lambda g: g["thr"]["scenarios"].append("OPS-77"),
            "no flow in the model": lambda g: g["model"].update(flows=g["model"]["flows"][1:]),
            "subfunction not in the model": lambda g: g["model"].update(subfunctions=[]),
            "neither to nor reason": lambda g: g["thr"].update(mapping=[{"was": "old-1", "to": None}]),
            "to OPS-88 not in the catalogue": lambda g: g["thr"].update(mapping=[{"was": "old-1", "to": "OPS-88"}]),
            "duplicate id": lambda g: g["model"]["flows"].append(copy.deepcopy(FL(g))),
            "no trigger": lambda g: WS(g).pop("trigger"),
            "no trace": lambda g: WS(g).update(satisfies=[]),
            "not in syr/graph": lambda g: WS(g).update(satisfies=["ZZZZZZ"]),
            "lifeline ghost": lambda g: FL(g)["lifelines"].append("ghost"),
            "no steps": lambda g: FL(g).update(steps=[]),
            "needs one of": lambda g: FL(g)["steps"][0].pop("message"),
            "not a lifeline": lambda g: FL(g)["steps"][0].update(to="mod2"),
            "crosses no interface": lambda g: g["model"]["interfaces"][0].update(ends=["app", "oth"], methods=[]),
            "goes over no interface": lambda g: g["model"]["interfaces"][2].update(ends=["EXTEXT", "oth"]),
            "not a declared method": lambda g: FL(g)["steps"][1].update(call="mod.nope"),
            "is not a method of": lambda g: FL(g)["steps"][1].update(to="app", **{"from": "mod"}),
            "use a declared method": lambda g: (FL(g)["steps"][1].pop("call"), FL(g)["steps"][1].update(message="poke")),
            "without a condition": lambda g: FL(g)["steps"][2]["wait"].pop("condition"),
            "deadline or a TBD": lambda g: FL(g)["steps"][2]["wait"].pop("issue"),
            "not another scenario of the thread's view": lambda g: FL(g)["steps"].append({"from": "app", "invoke": "OPS-99", "traces": ["AAAAAA"]}),
            "no on_call_failure": lambda g: FL(g).pop("on_call_failure"),
            "names a register": lambda g: FL(g)["steps"][0].update(message="write register ENABLE"),
            "not in syr/issues.md": lambda g: FL(g)["steps"][2].update(traces=["ISS-99"]),
            "alt 1: no condition": lambda g: FL(g)["steps"][1]["alt"][0].pop("when"),
        }
        ok = True
        for name, seed in seeds.items():
            g = copy.deepcopy(docs)
            seed(g)
            archmodel.write_fixture(p, g)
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
