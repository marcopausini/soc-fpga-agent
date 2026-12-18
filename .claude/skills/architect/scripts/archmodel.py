# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Read the model of level 1, the catalogue and a thread file; slice the model (spec process.md §4, §5).

Module: load_model, load_catalogue, load_thread, iter_steps, thread_view (used by the checks and views).
Command (YAML on stdout):
  uv run archmodel.py <project> --thread <thread>     # the thread's view: scenarios, flows, subfunctions, elements, actors, interfaces, requirements (ids)
  uv run archmodel.py <project> --element <id>        # the element, its interfaces, methods, clocks, resets, allocations, decisions
  uv run archmodel.py <project> --scenario <id>       # a catalogue entry with its flow, or a subfunction
  uv run archmodel.py --selftest
Files: arch/model/system.yaml, eli/opscon.yaml, arch/threads/<thread>.yaml. Exit 0 OK, 1 error.
"""
import sys
import tempfile
from pathlib import Path

import yaml


def _load(p: Path):
    return yaml.safe_load(p.read_text()) if p.exists() else None


def load_model(project: Path) -> dict:
    return _load(project / "arch/model/system.yaml") or {}


def load_catalogue(project: Path) -> dict:
    return _load(project / "eli/opscon.yaml") or {}


def load_thread(project: Path, thread: str) -> dict | None:
    return _load(project / f"arch/threads/{thread}.yaml")


def iter_steps(steps):
    """Every step of a list, the steps of every `alt` branch included."""
    for st in steps or []:
        yield st
        for alt in st.get("alt") or []:
            yield from iter_steps(alt.get("steps"))


def thread_view(project: Path, thread: str) -> dict:
    """The thread's scenarios (its OPS ids, then every OPS or WSF they invoke, transitively), with flows,
    subfunctions, elements, actors (lifelines that are product-tree items), interfaces (both ends among its
    elements and actors) and requirements. `unresolved` lists ids reached but not found."""
    th = load_thread(project, thread)
    if th is None:
        raise ValueError(f"arch/threads/{thread}.yaml missing")
    m, cat = load_model(project), load_catalogue(project)
    sc = {s.get("id"): s for s in cat.get("scenarios") or []}
    flows: dict = {}
    for f in m.get("flows") or []:
        flows.setdefault(f.get("scenario"), f)
    wsf = {w.get("id"): w for w in m.get("subfunctions") or []}
    order: list[str] = []
    unresolved: list[str] = []
    seen: set[str] = set()
    queue = list(th.get("scenarios") or [])
    while queue:
        i = queue.pop(0)
        if i in seen:
            continue
        seen.add(i)
        entry = wsf.get(i) if str(i).startswith("WSF-") else sc.get(i)
        if entry is None:
            unresolved.append(i)
            continue
        order.append(i)
        body = entry if str(i).startswith("WSF-") else flows.get(i)
        queue += list(entry.get("invokes") or [])
        queue += [st["invoke"] for st in iter_steps((body or {}).get("steps")) if "invoke" in st]
    fl = [flows[i] for i in order if not i.startswith("WSF-") and i in flows]
    sf = [wsf[i] for i in order if i.startswith("WSF-")]
    mel = {e.get("id") for e in m.get("elements") or []}
    tf = project / "syr/context/product-tree.yaml"
    tree = {x.get("id") for x in ((_load(tf) or {}).get("items") or [])}
    lifelines = {x for b in fl + sf for x in b.get("lifelines") or []}
    elements = sorted(lifelines & mel)
    actors = sorted((lifelines & tree) - mel)
    ends = set(elements) | set(actors)
    interfaces = [i["id"] for i in m.get("interfaces") or [] if len(i.get("ends") or []) == 2 and set(i["ends"]) <= ends]
    reqs: set[str] = set()
    for i in order:
        entry = wsf[i] if i.startswith("WSF-") else sc[i]
        reqs |= set(entry.get("satisfies") or [])
    for b in fl + sf:
        for st in iter_steps(b.get("steps")):
            reqs |= {t for t in st.get("traces") or [] if not str(t).startswith("ISS-")}
    return {"thread": thread, "scenarios": order, "flows": fl, "subfunctions": sf, "elements": elements,
            "actors": actors, "interfaces": interfaces, "requirements": sorted(reqs), "unresolved": unresolved}


def element_slice(project: Path, eid: str) -> dict | None:
    m = load_model(project)
    e = next((x for x in m.get("elements") or [] if x.get("id") == eid), None)
    if e is None:
        return None
    ifs = [i for i in m.get("interfaces") or [] if eid in (i.get("ends") or [])]
    targets = {eid} | {i["id"] for i in ifs}
    mts = [x for x in m.get("methods") or [] if x.get("element") == eid]

    def uses(c) -> bool:
        cons = c.get("consumers") or []
        return c.get("source") == eid or eid in ([cons] if isinstance(cons, str) else cons)

    clocks = [c for c in m.get("clocks") or [] if uses(c)]
    resets = [c for c in m.get("resets") or [] if uses(c)]
    allocs = [a for a in m.get("allocations") or [] if targets & set(a.get("to") or [])]
    named = {b for x in [e] + ifs + mts + clocks + resets for b in x.get("basis") or []}
    decs = [d for d in m.get("decisions") or [] if d.get("id") in named]
    return {"element": e, "interfaces": ifs, "methods": mts, "clocks": clocks, "resets": resets,
            "allocations": allocs, "decisions": decs}


def scenario_slice(project: Path, sid: str) -> dict | None:
    m = load_model(project)
    if sid.startswith("WSF-"):
        w = next((x for x in m.get("subfunctions") or [] if x.get("id") == sid), None)
        return None if w is None else {"subfunction": w}
    c = next((x for x in load_catalogue(project).get("scenarios") or [] if x.get("id") == sid), None)
    if c is None:
        return None
    return {"scenario": c, "flow": next((f for f in m.get("flows") or [] if f.get("scenario") == sid), None)}


def dump(d) -> str:
    return yaml.safe_dump(d, sort_keys=False, default_flow_style=False, allow_unicode=True)


# --- synthetic project, shared by the selftests of the scripts -------------------------------------------

def fixture() -> dict:
    """Documents of a synthetic project: model, catalogue, thread."""
    wait = {"from": "app", "wait": {"condition": "locked", "issue": "ISS-1"}, "traces": ["ISS-1"]}
    return {
        "model": {
            "elements": [
                {"id": "app", "name": "App", "parent": "PSPSPS", "kind": "ps-component", "origin": "developed", "function": "f", "basis": ["AAAAAA"]},
                {"id": "mod", "name": "Mod", "parent": "PLPLPL", "kind": "pl-module", "origin": "developed", "function": "f", "basis": ["AAAAAA", "SD-001"]},
                {"id": "oth", "name": "Oth", "parent": "PLPLPL", "kind": "pl-module", "origin": "developed", "function": "f", "basis": ["CCCCCC"]}],
            "interfaces": [
                {"id": "if1", "ends": ["app", "mod"], "items": ["control"], "methods": ["mod.set"], "basis": ["BBBBBB"]},
                {"id": "if2", "ends": ["app", "oth"], "items": ["control"], "methods": ["oth.go"], "basis": ["CCCCCC"]},
                {"id": "if3", "ends": ["EXTEXT", "app"], "items": ["command"], "basis": ["AAAAAA"]}],
            "methods": [
                {"id": "mod.set", "element": "mod", "purpose": "set it", "parameters": [], "precondition": "p", "completion": "c", "idempotent": "yes", "basis": ["AAAAAA"]},
                {"id": "oth.go", "element": "oth", "purpose": "go", "parameters": [], "precondition": "p", "completion": "c", "idempotent": "yes", "basis": ["CCCCCC"]}],
            "clocks": [{"id": "clk", "source": "oth", "consumers": ["mod"], "basis": ["AAAAAA"]}],
            "resets": [],
            "decisions": [{"id": "SD-001", "question": "q", "options": ["a", "b"], "choice": "a", "rationale": "r", "anchors": ["RC-001"], "status": "draft"}],
            "allocations": [{"requirement": "AAAAAA", "to": ["mod"]}, {"requirement": "BBBBBB", "to": ["if1"]},
                            {"requirement": "CCCCCC", "to": ["oth"]}, {"requirement": "DDDDDD", "to": ["mod"]},
                            {"requirement": "EEEEEE", "to": ["mod"]}],
            "subfunctions": [{"id": "WSF-01", "name": "w", "actor": "app", "trigger": "t", "preconditions": [], "outcome": "o",
                              "satisfies": ["BBBBBB"], "invokes": [], "lifelines": ["app", "mod"], "on_call_failure": "W_ACCESS in telemetry; stop",
                              "steps": [{"from": "app", "to": "mod", "call": "mod.set", "traces": ["BBBBBB"]}]}],
            "flows": [
                {"scenario": "OPS-01", "anchors": ["RC-001"], "lifelines": ["EXTEXT", "app", "mod"], "on_call_failure": "F_ACCESS in telemetry; stop",
                 "steps": [{"from": "EXTEXT", "to": "app", "message": "enable", "traces": ["AAAAAA"]},
                           {"from": "app", "to": "mod", "call": "mod.set", "traces": ["AAAAAA"],
                            "alt": [{"when": "fails", "steps": [{"from": "app", "to": "EXTEXT", "reply": "error", "traces": ["ISS-1"]}]}]},
                           wait,
                           {"from": "app", "invoke": "WSF-01", "traces": ["BBBBBB"]}]},
                {"scenario": "OPS-03", "anchors": [], "lifelines": ["app", "oth"], "on_call_failure": "G_ACCESS in telemetry; stop",
                 "steps": [{"from": "app", "to": "oth", "call": "oth.go", "traces": ["CCCCCC"]}]}],
        },
        "cat": {
            "scenarios": [
                {"id": "OPS-01", "name": "one", "level": "user-goal", "actor": "EXTEXT", "trigger": "t1", "outcome": "o1", "satisfies": ["AAAAAA"], "invokes": []},
                {"id": "OPS-02", "name": "two", "level": "summary", "actor": "EXTEXT", "trigger": "t2", "outcome": "o2", "invokes": ["OPS-01"]},
                {"id": "OPS-03", "name": "three", "level": "user-goal", "actor": "EXTEXT", "trigger": "t3", "outcome": "o3", "satisfies": ["CCCCCC"], "invokes": []}],
            "coverage": {"uncovered": [{"requirement": "DDDDDD", "group": "constraint", "reason": "r"}]},
        },
        "thr": {"thread": "t", "scope": "s", "scenarios": ["OPS-02"]},
    }


def write_fixture(p: Path, docs: dict) -> None:
    for sub in ("syr/graph", "syr/context", "arch/model", "arch/threads", "arch/recovery", "eli"):
        (p / sub).mkdir(parents=True, exist_ok=True)
    (p / "syr/graph/a.yaml").write_text(
        "rows:\n- id: AAAAAA\n  sid: S1\n  text: first\n  subrequirements:\n  - id: BBBBBB\n    text: second\n"
        "- id: GGGGGG\n  sid: S2\n  subrequirements:\n  - id: CCCCCC\n    text: third\n"
        "- id: DDDDDD\n  sid: S3\n  text: fourth\n- id: EEEEEE\n  sid: S4\n  text: fifth\n"
        "parameters:\n- id: PPPPPP\n  name: n\n  value: 1\n")
    (p / "syr/issues.md").write_text("| ISS-1 | x |\n")
    (p / "syr/context/product-tree.yaml").write_text(yaml.safe_dump({"items": [
        {"id": "PLPLPL", "name": "Pl", "kind": "element"}, {"id": "PSPSPS", "name": "Ps", "kind": "element"},
        {"id": "EXTEXT", "name": "Ext", "kind": "external"}, {"id": "IFIFIF", "name": "Link", "kind": "interface"}]}, sort_keys=False))
    (p / "arch/model/system.yaml").write_text(yaml.safe_dump(docs["model"], sort_keys=False))
    (p / "eli/opscon.yaml").write_text(yaml.safe_dump(docs["cat"], sort_keys=False))
    (p / f"arch/threads/{docs['thr']['thread']}.yaml").write_text(yaml.safe_dump(docs["thr"], sort_keys=False))


def selftest() -> int:
    ok = True

    def expect(name: str, got, want) -> None:
        nonlocal ok
        hit = got == want
        print(f"{'OK  ' if hit else 'MISS'} {name}" + ("" if hit else f"  got {got!r}, want {want!r}"))
        ok &= hit

    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        docs = fixture()
        write_fixture(p, docs)
        v = thread_view(p, "t")
        expect("transitive scenarios (catalogue invokes, flow invoke)", v["scenarios"], ["OPS-02", "OPS-01", "WSF-01"])
        expect("flows of the view", [f["scenario"] for f in v["flows"]], ["OPS-01"])
        expect("subfunctions of the view", [w["id"] for w in v["subfunctions"]], ["WSF-01"])
        expect("elements are the lifelines that are elements", v["elements"], ["app", "mod"])
        expect("actors are the lifelines that are product-tree items", v["actors"], ["EXTEXT"])
        expect("interfaces with both ends among its elements and actors", v["interfaces"], ["if1", "if3"])
        expect("requirements: satisfies and non-issue traces", v["requirements"], ["AAAAAA", "BBBBBB"])
        expect("nothing unresolved", v["unresolved"], [])
        s = element_slice(p, "mod")
        expect("element slice: interfaces, methods, clocks", ([i["id"] for i in s["interfaces"]], [x["id"] for x in s["methods"]], [c["id"] for c in s["clocks"]]), (["if1"], ["mod.set"], ["clk"]))
        expect("element slice: allocations to it or its interfaces", [a["requirement"] for a in s["allocations"]], ["AAAAAA", "BBBBBB", "DDDDDD", "EEEEEE"])
        expect("element slice: decisions named in a basis", [x["id"] for x in s["decisions"]], ["SD-001"])
        expect("scenario slice: entry and flow", sorted(scenario_slice(p, "OPS-01")), ["flow", "scenario"])
        expect("scenario slice: subfunction", sorted(scenario_slice(p, "WSF-01")), ["subfunction"])
        docs["thr"]["scenarios"] = ["OPS-02", "OPS-99", "WSF-77"]
        write_fixture(p, docs)
        expect("seeded fault: unknown ids are unresolved", thread_view(p, "t")["unresolved"], ["OPS-99", "WSF-77"])
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 4 or argv[2] not in ("--thread", "--element", "--scenario"):
        print(__doc__)
        return 1
    project, mode, arg = Path(argv[1]), argv[2], argv[3]
    try:
        if mode == "--thread":
            v = thread_view(project, arg)
            out = {"thread": arg, "scenarios": v["scenarios"], "flows": [f["scenario"] for f in v["flows"]],
                   "subfunctions": [w["id"] for w in v["subfunctions"]], "elements": v["elements"],
                   "actors": v["actors"], "interfaces": v["interfaces"], "requirements": v["requirements"], "unresolved": v["unresolved"]}
        elif mode == "--element":
            out = element_slice(project, arg)
        else:
            out = scenario_slice(project, arg)
    except ValueError as e:
        print(f"error: {e}")
        return 1
    if out is None:
        print(f"error: {arg} not found")
        return 1
    sys.stdout.write(dump(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
