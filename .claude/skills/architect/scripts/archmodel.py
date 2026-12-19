# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Read and write level 1, the catalogue and a thread file; slice the model (spec process.md §3, §4, §5; AD-15, AD-17).

Level 1 is stored as files (AD-15): arch/model/elements/<id>.yaml, one per element, with the items it holds;
arch/model/parts/<part type>.yaml, one device model per off-the-shelf part type; arch/model/system.yaml, the
items of the whole system (SYSTEM_KEYS). load_model merges them into one model, `layout_failures` listing what is
stored in the wrong place, and offers each part type's methods on its elements as `<element>.<method>`.
Module: load_model, save_model, load_catalogue, load_thread, iter_steps, thread_view, root, within (used by the
checks and views).
Command (YAML on stdout):
  uv run archmodel.py <project> --thread <thread>     # the thread's view: scenarios, flows, subfunctions, elements, actors, interfaces, requirements (ids), exclusions
  uv run archmodel.py <project> --element <id>        # the element, its interfaces, methods, clocks, syncs, resets, allocations, decisions
  uv run archmodel.py <project> --part <part type>    # the device model and the elements of that part type
  uv run archmodel.py <project> --scenario <id>       # a catalogue entry with its flow, or a subfunction
  uv run archmodel.py --selftest
Also read: eli/opscon.yaml, arch/threads/<thread>.yaml. Exit 0 OK, 1 error.
"""
import copy
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

HELD = ("interfaces", "clocks", "syncs", "resets", "crossings", "methods")  # items an element file holds
SYSTEM_KEYS = ("clock_modes", "allocations", "decisions", "subfunctions", "flows")
OTS_KINDS = {"device", "block", "ip"}
DEV_KINDS = {"pl-firmware", "ps-software", "pl-module", "ps-component"}


def _load(p: Path):
    return yaml.safe_load(p.read_text()) if p.exists() else None


def _el(x) -> str:
    """The element of a consumer: `<element>.<port>` or `<element>`."""
    return str(x).split(".", 1)[0]


def holder(kind: str, x: dict, els, ifs: dict) -> str | None:
    """The element whose file holds the item: an interface its first end that is an element; a clock, sync or
    reset its source, or its first consuming element for an external source; a crossing the element it is at, or
    the holder of the interface it is at; a method its element."""
    if kind == "interfaces":
        return next((e for e in x.get("ends") or [] if e in els), None)
    if kind in ("clocks", "syncs", "resets"):
        cons = x.get("consumers") or []
        cand = [x.get("source")] + [_el(c) for c in ([cons] if isinstance(cons, str) else cons)]
        return next((e for e in cand if e in els), None)
    if kind == "crossings":
        at = x.get("at")
        return at if at in els else holder("interfaces", ifs.get(at) or {}, els, ifs)
    return x.get("element")


def load_model(project: Path) -> dict:
    """The merged model: elements and the items they hold, the keys of system.yaml, `parts` (part type -> device
    model), `layout_failures`. Each part type's methods are added to `methods` once per element of that type, as
    `<element>.<method>` with `element`, `part_type` and the device model's fields."""
    d = project / "arch/model"
    sysm = _load(d / "system.yaml") or {}
    m: dict = {"elements": [], **{k: [] for k in HELD}, **{k: list(sysm.get(k) or []) for k in SYSTEM_KEYS}, "parts": {}}
    bad: list[str] = [f"system.yaml: {k} belongs in an element file or is not an item of level 1" for k in sysm if k not in SYSTEM_KEYS]
    where: dict[tuple[str, str], str] = {}
    for f in sorted((d / "elements").glob("*.yaml")):
        e = _load(f) or {}
        if e.get("id") != f.stem:
            bad.append(f"elements/{f.name}: id '{e.get('id')}' is not the file name")
        m["elements"].append({k: v for k, v in e.items() if k not in HELD})
        for k in HELD:
            for x in e.get(k) or []:
                m[k].append(x)
                where[(k, str(x.get("id")))] = e.get("id")
    for f in sorted((d / "parts").glob("*.yaml")):
        pt = _load(f) or {}
        if pt.get("part_type") != f.stem:
            bad.append(f"parts/{f.name}: part_type '{pt.get('part_type')}' is not the file name")
        m["parts"][f.stem] = pt
    els = {e.get("id") for e in m["elements"]}
    ifs = {i.get("id"): i for i in m["interfaces"]}
    for k in HELD:
        for x in m[k]:
            h, w = holder(k, x, els, ifs), where[(k, str(x.get("id")))]
            if h != w:
                bad.append(f"{x.get('id')}: held by elements/{w}.yaml, belongs to {h or 'no element'}")
    ids = [x.get("id") for k in ("elements",) + HELD for x in m[k]] + [x.get("id") for x in m["decisions"]]
    bad += [f"{x}: id defined twice" for x in sorted({str(i) for i in ids if ids.count(i) > 1})]
    for e in m["elements"]:  # on the driven element, never on a vendor driver component (spec §4 driver-method row)
        if e.get("kind") not in OTS_KINDS or not isinstance(e.get("part_type"), str):
            continue
        for mt in (m["parts"].get(e.get("part_type")) or {}).get("methods") or []:
            m["methods"].append({**mt, "id": f"{e['id']}.{mt.get('id')}", "element": e["id"], "part_type": e["part_type"]})
    m["layout_failures"] = bad
    return m


def save_model(project: Path, m: dict) -> None:
    """Write a merged model as files (the inverse of load_model, offered methods left out): each item of HELD in the
    file of its holder, `parts` one file each, SYSTEM_KEYS in system.yaml."""
    d = project / "arch/model"
    for sub in ("elements", "parts"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    els = {e["id"]: {**e} for e in m.get("elements") or []}
    ifs = {i.get("id"): i for i in m.get("interfaces") or []}
    for k in HELD:
        for x in m.get(k) or []:
            if k == "methods" and x.get("part_type"):
                continue
            h = holder(k, x, els, ifs)
            if h is None:
                raise ValueError(f"{x.get('id')}: no element holds it")
            els[h].setdefault(k, []).append(x)
    for i, e in els.items():
        (d / f"elements/{i}.yaml").write_text(dump(e))
    for t, pt in (m.get("parts") or {}).items():
        (d / f"parts/{t}.yaml").write_text(dump(pt))
    (d / "system.yaml").write_text(dump({k: m[k] for k in SYSTEM_KEYS if m.get(k)}))


def root(els: dict, i: str) -> str:
    """The first-level item an element is below: its id if it has no parent, else its topmost ancestor's."""
    seen: set[str] = set()
    while i in els and i not in seen and els[i].get("parent"):
        seen.add(i)
        i = els[i]["parent"]
    return i


SI = {"": 1.0, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "G": 1e9}


def _factor(a: str, b: str) -> float | None:
    """Factor that turns a value in unit a into unit b; None if not comparable."""
    a, b = str(a or ""), str(b or "")
    if a == b:
        return 1.0
    for base in ("Hz", "s", "V", "A", "W"):
        if a.endswith(base) and b.endswith(base) and a[:-len(base)] in SI and b[:-len(base)] in SI:
            return SI[a[:-len(base)]] / SI[b[:-len(base)]]
    return None


def within(value, unit, rng) -> str | None:
    """None if the value lies within the range ({min, max, unit} or {set: [...]}) or either is a TBD (`{tbd: ISS-n}`),
    else the reason."""
    if isinstance(value, dict) and "tbd" in value or isinstance(rng, dict) and "tbd" in rng:
        return None
    if not isinstance(rng, dict):
        return "no range"
    if "set" in rng:
        if "unit" not in rng:
            return None if value in rng["set"] else f"{value} not in {rng['set']}"
        f = _factor(unit if unit is not None else rng["unit"], rng["unit"])
        try:
            hit = f is not None and any(abs(float(value) * f - float(x)) <= 1e-9 * max(1.0, abs(float(x))) for x in rng["set"])
        except (TypeError, ValueError):  # a set of names: compared as they are
            hit = value in rng["set"]
        return None if hit else f"{value} {unit or rng['unit']} not in {rng['set']} {rng['unit']}"
    f = _factor(unit if unit is not None else rng.get("unit"), rng.get("unit"))
    if f is None:
        return f"unit {unit} not comparable with {rng.get('unit')}"
    try:
        v = float(value) * f
    except (TypeError, ValueError):
        return f"{value} is not a number"
    lo, hi = rng.get("min"), rng.get("max")
    tol = 1e-9 * max(1.0, abs(v))
    if lo is not None and v < float(lo) - tol or hi is not None and v > float(hi) + tol:
        return f"{value} {unit or rng.get('unit')} outside {lo} to {hi} {rng.get('unit')}"
    return None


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


def _cut(body: dict, gone: set[str], skip) -> dict:
    """A copy of a flow or subfunction without the lifelines in `gone`, the steps from or to them, and the
    invocations `skip(target)` excludes, each with its branches (spec §1.1)."""
    def keep(steps):
        out = []
        for st in steps or []:
            if st.get("from") in gone or st.get("to") in gone or ("invoke" in st and skip(st["invoke"])):
                continue
            st = {**st}
            if st.get("alt"):
                st["alt"] = [{**a, "steps": keep(a.get("steps"))} for a in st["alt"]]
            out.append(st)
        return out
    b = copy.deepcopy(body)
    b["lifelines"] = [x for x in b.get("lifelines") or [] if x not in gone]
    b["steps"] = keep(b.get("steps"))
    return b


def thread_view(project: Path, thread: str) -> dict:
    """The thread's scenarios (its OPS ids, then every OPS or WSF they invoke, transitively), with flows,
    subfunctions, elements, actors (lifelines that are product-tree items), interfaces (both ends among its
    elements and actors) and requirements. `unresolved` lists ids reached but not found. The thread's `excludes`
    (spec §1.1) are honoured: an excluded invocation ({invoke, from?, ruling}) is not followed, from the
    catalogue's `invokes` nor from a step, and its step leaves the view; an excluded element ({element, ruling})
    leaves the lifelines with every step from or to it. `excluded` lists each exclusion with `used`: whether it
    left out something the thread would otherwise take. The model's flows are not changed."""
    th = load_thread(project, thread)
    if th is None:
        raise ValueError(f"arch/threads/{thread}.yaml missing")
    m, cat = load_model(project), load_catalogue(project)
    exs = [x for x in th.get("excludes") or [] if isinstance(x, dict)]
    gone = {x["element"] for x in exs if x.get("element")}
    used: set[int] = set()

    def skip(caller: str):
        def f(target: str) -> bool:
            hit = [k for k, x in enumerate(exs) if x.get("invoke") == target and x.get("from") in (None, caller)]
            used.update(hit)
            return bool(hit)
        return f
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
        sk = skip(i)
        queue += [x for x in entry.get("invokes") or [] if not sk(x)]
        if body is not None:
            for x in body.get("lifelines") or []:
                used.update(k for k, e in enumerate(exs) if e.get("element") == x)
            cut = _cut(body, gone, sk)
            queue += [st["invoke"] for st in iter_steps(cut.get("steps")) if "invoke" in st]
            if str(i).startswith("WSF-"):
                wsf[i] = cut
            else:
                flows[i] = cut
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
    excluded = [{**x, "used": k in used} for k, x in enumerate(exs)]
    return {"thread": thread, "scenarios": order, "flows": fl, "subfunctions": sf, "elements": elements,
            "actors": actors, "interfaces": interfaces, "requirements": sorted(reqs), "unresolved": unresolved,
            "excluded": excluded}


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
        return c.get("source") == eid or eid in {_el(x) for x in ([cons] if isinstance(cons, str) else cons)}

    clocks = [c for c in m.get("clocks") or [] if uses(c)]
    syncs = [c for c in m.get("syncs") or [] if uses(c)]
    resets = [c for c in m.get("resets") or [] if uses(c)]
    allocs = [a for a in m.get("allocations") or [] if targets & set(a.get("to") or [])]
    named = {b for x in [e] + ifs + mts + clocks + syncs + resets for b in x.get("basis") or []}
    decs = [d for d in m.get("decisions") or [] if d.get("id") in named]
    return {"element": e, "interfaces": ifs, "methods": mts, "clocks": clocks, "syncs": syncs, "resets": resets,
            "allocations": allocs, "decisions": decs}


def part_slice(project: Path, pt: str) -> dict | None:
    m = load_model(project)
    if pt not in m["parts"]:
        return None
    return {"part": m["parts"][pt], "elements": [e["id"] for e in m["elements"] if e.get("part_type") == pt]}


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
                {"id": "oth", "name": "Oth", "parent": "PLPLPL", "kind": "pl-module", "origin": "developed", "function": "f", "basis": ["CCCCCC"]},
                {"id": "DEVDEV", "name": "Dev", "kind": "device", "origin": "off-the-shelf", "function": "f", "basis": ["AAAAAA"], "part_type": "xchip"}],
            "interfaces": [
                {"id": "if1", "ends": ["app", "mod"], "items": ["control"], "methods": ["mod.set"], "basis": ["BBBBBB"]},
                {"id": "if2", "ends": ["app", "oth"], "items": ["control"], "methods": ["oth.go"], "basis": ["CCCCCC"]},
                {"id": "if3", "ends": ["EXTEXT", "app"], "items": ["command"], "basis": ["AAAAAA"]},
                {"id": "if4", "ends": ["app", "DEVDEV"], "items": ["control"], "methods": ["DEVDEV.init"], "basis": ["AAAAAA"]}],
            "methods": [
                {"id": "mod.set", "element": "mod", "purpose": "set it", "parameters": [], "precondition": "p", "completion": "c", "idempotent": "yes", "access": "read", "basis": ["AAAAAA"]},  # read: two flows call it
                {"id": "oth.go", "element": "oth", "purpose": "go", "parameters": [], "precondition": "p", "completion": "c", "idempotent": "yes", "access": "write", "basis": ["CCCCCC"]}],
            "clocks": [{"id": "clk", "source": "oth", "consumers": ["mod"], "basis": ["AAAAAA"]}],
            "resets": [],
            "parts": {"xchip": {"part_type": "xchip", "methods": [{"id": "init", "purpose": "start", "parameters": [], "precondition": "p",
                                                                     "completion": "c", "errors": ["e"], "vendor": "x_init", "access": "write", "cite": "x.pdf p.1 (b:0001)", "uses": ["AAAAAA"]}],
                                "profile": [{"id": "rate", "range": {"min": 1, "max": 4, "unit": "GHz"}, "cite": "x.pdf p.1 (b:0001)", "uses": ["AAAAAA"]}]}},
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
        {"id": "DEVDEV", "name": "Dev", "kind": "element"},
        {"id": "EXTEXT", "name": "Ext", "kind": "external"}, {"id": "IFIFIF", "name": "Link", "kind": "interface"}]}, sort_keys=False))
    shutil.rmtree(p / "arch/model", ignore_errors=True)
    save_model(p, docs["model"])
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
        expect("part slice: device model and its elements", part_slice(p, "xchip")["elements"], ["DEVDEV"])
        m = load_model(p)
        expect("files: one per element, one per part type", (sorted(f.stem for f in (p / "arch/model/elements").glob("*.yaml")),
               [f.stem for f in (p / "arch/model/parts").glob("*.yaml")]), (["DEVDEV", "app", "mod", "oth"], ["xchip"]))
        expect("an interface held by its first end that is an element", [i["id"] for i in yaml.safe_load((p / "arch/model/elements/app.yaml").read_text())["interfaces"]], ["if1", "if2", "if3", "if4"])
        expect("a part type's method offered on its element", [(x["element"], x["vendor"]) for x in m["methods"] if x["id"] == "DEVDEV.init"], [("DEVDEV", "x_init")])
        expect("no layout failure", m["layout_failures"], [])
        expect("within: SI prefixes", (within(0.2, "GHz", {"set": [200, 400], "unit": "MHz"}) or within(0.12288, "GHz", {"min": 122.88, "max": 122.88, "unit": "MHz"}) or within("lo", None, {"set": ["lo", "hi"], "unit": "-"}) or within(250, "MHz", {"min": 0.1, "max": 0.3, "unit": "GHz"}), within(2, "GHz", {"min": 1, "max": 1500, "unit": "MHz"}) is not None,
                                       within("b", None, {"set": ["a", "b"]}), within(1, "V", {"min": 0, "max": 2, "unit": "Hz"}) is not None), (None, True, None, True))
        E = p / "arch/model/elements"
        seeds = {
            "is not the file name": lambda: (E / "mod.yaml").rename(E / "mod2.yaml"),
            "belongs to app": lambda: (E / "oth.yaml").write_text(dump({**yaml.safe_load((E / "oth.yaml").read_text()), "interfaces": [{"id": "ifx", "ends": ["app", "oth"]}]})),
            "id defined twice": lambda: (E / "oth.yaml").write_text(dump({**yaml.safe_load((E / "oth.yaml").read_text()), "clocks": [{"id": "mod", "source": "oth", "consumers": ["mod"]}]})),
            "system.yaml: elements belongs": lambda: (p / "arch/model/system.yaml").write_text(dump({"elements": []})),
            "parts/xchip.yaml: part_type": lambda: (p / "arch/model/parts/xchip.yaml").write_text(dump({"part_type": "y"})),
        }
        for name, seed in seeds.items():
            write_fixture(p, fixture())
            seed()
            got = load_model(p)["layout_failures"]
            expect(f"seeded fault: {name}", any(name in x for x in got), True)
        flows_before = load_model(p)["flows"]
        for name, ex, want in (
                ("excluded invocation: not followed, its step and traces leave", [{"invoke": "WSF-01", "ruling": "r"}],
                 (["OPS-02", "OPS-01"], 3, ["app", "mod"], ["AAAAAA"], [True])),
                ("invocation excluded from another caller: kept", [{"invoke": "OPS-01", "from": "OPS-03", "ruling": "r"}],
                 (["OPS-02", "OPS-01", "WSF-01"], 4, ["app", "mod"], ["AAAAAA", "BBBBBB"], [False])),
                ("excluded element: its lifeline, steps and interfaces leave", [{"element": "mod", "ruling": "r"}],
                 (["OPS-02", "OPS-01", "WSF-01"], 3, ["app"], ["AAAAAA", "BBBBBB"], [True])),
                ("element the thread does not take: excludes nothing", [{"element": "oth", "ruling": "r"}],
                 (["OPS-02", "OPS-01", "WSF-01"], 4, ["app", "mod"], ["AAAAAA", "BBBBBB"], [False]))):
            write_fixture(p, {**docs, "thr": {**docs["thr"], "excludes": ex}})
            v = thread_view(p, "t")
            expect(name, (v["scenarios"], len(v["flows"][0]["steps"]), v["elements"], v["requirements"], [x["used"] for x in v["excluded"]]), want)
        write_fixture(p, {**docs, "thr": {**docs["thr"], "excludes": [{"element": "mod", "ruling": "r"}]}})
        v = thread_view(p, "t")
        expect("excluded element: interfaces and subfunction body", (v["interfaces"], v["subfunctions"][0]["lifelines"], v["subfunctions"][0]["steps"]), (["if3"], ["app"], []))
        expect("the model's flows unchanged by an exclusion", load_model(p)["flows"], flows_before)
        docs["thr"]["scenarios"] = ["OPS-02", "OPS-99", "WSF-77"]
        write_fixture(p, docs)
        expect("seeded fault: unknown ids are unresolved", thread_view(p, "t")["unresolved"], ["OPS-99", "WSF-77"])
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 4 or argv[2] not in ("--thread", "--element", "--part", "--scenario"):
        print(__doc__)
        return 1
    project, mode, arg = Path(argv[1]), argv[2], argv[3]
    try:
        if mode == "--thread":
            v = thread_view(project, arg)
            out = {"thread": arg, "scenarios": v["scenarios"], "flows": [f["scenario"] for f in v["flows"]],
                   "subfunctions": [w["id"] for w in v["subfunctions"]], "elements": v["elements"],
                   "actors": v["actors"], "interfaces": v["interfaces"], "requirements": v["requirements"], "unresolved": v["unresolved"],
                   "excluded": v["excluded"]}
        elif mode == "--element":
            out = element_slice(project, arg)
        elif mode == "--part":
            out = part_slice(project, arg)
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
