# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Check the structure and allocation of level 1, the whole system (spec process.md §4, §7; AD-17, AD-18).

A part type is approved when its latest tag `sya-part-<type>-v<n>` holds arch/model/parts/<type>.yaml as it is now.

Usage:
  uv run check_structure.py <project>   # reads level 1 (archmodel.py), every file of arch/recovery/, arch/threads/*.yaml
  uv run check_structure.py --selftest
Exit 0 OK, 2 failures, 1 error.
"""
import copy
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel
import req_texts

KINDS = archmodel.OTS_KINDS | archmodel.DEV_KINDS
HOSTED = {"pl-firmware", "ps-software"}  # loaded into or run on a bought block as a whole
ORIGIN = {"ps-component": {"developed", "off-the-shelf"}}  # a vendor driver: off-the-shelf, the part type it drives
METHOD_FIELDS = {"purpose", "parameters", "precondition", "completion", "idempotent"}
THREAD_KEYS = {"thread", "scope", "scenarios", "agrees_with", "mapping", "excludes"}


def load(p: Path):
    return yaml.safe_load(p.read_text()) if p.exists() else None


def graph_ids(project: Path) -> set[str]:
    ids: set[str] = set()
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        ids |= set(re.findall(r"^\s*-?\s*id:\s*['\"]?([A-Z0-9]{6})['\"]?\s*$", f.read_text(), re.M))
    return ids


def approval(project: Path, pt: str) -> str | None:
    """None if the part type's latest release tag holds its file as it is now, else the reason."""
    r = subprocess.run(["git", "-C", str(project), "tag", "--list", f"sya-part-{pt}-v*"], capture_output=True, text=True)
    tags = [t for t in r.stdout.split() if re.fullmatch(rf"sya-part-{re.escape(pt)}-v\d+", t)]
    if not tags:
        return f"part type {pt} not approved (no tag sya-part-{pt}-v<n>)"
    tag = max(tags, key=lambda t: int(t.rsplit("v", 1)[1]))
    r = subprocess.run(["git", "-C", str(project), "show", f"{tag}:arch/model/parts/{pt}.yaml"], capture_output=True, text=True)
    f = project / f"arch/model/parts/{pt}.yaml"
    if r.returncode != 0 or not f.exists() or r.stdout != f.read_text():
        return f"part type {pt} changed since {tag} (not approved)"
    return None


def check(project: Path) -> list[str]:
    m = archmodel.load_model(project)
    if not m["elements"]:
        return ["schema: level 1 missing (arch/model/elements/)"]
    F: list[str] = list(m["layout_failures"])
    tree = load(project / "syr/context/product-tree.yaml") or {}
    tree_ids = {x["id"] for x in tree.get("items", [])}
    tree_kind = {x["id"]: x.get("kind") for x in tree.get("items", [])}
    reqs = graph_ids(project)
    pf = load(project / "syr/stated/passages.yaml")
    passages = {x.get("id") for x in (pf.get("passages") or [] if isinstance(pf, dict) else []) if isinstance(x, dict)}
    issues = set(re.findall(r"\bISS-\d+\b", (project / "syr/issues.md").read_text())) if (project / "syr/issues.md").exists() else set()
    rc = {c["id"]: c for f in sorted((project / "arch/recovery").glob("*.yaml")) for c in (load(f) or {}).get("candidates") or []}
    els = {e.get("id"): e for e in m.get("elements") or []}
    ifs = {i.get("id"): i for i in m.get("interfaces") or []}
    mts = {x.get("id"): x for x in m.get("methods") or []}
    dcs = {d.get("id"): d for d in m.get("decisions") or []}
    clk = {c.get("id"): c for c in (m.get("clocks") or []) + (m.get("syncs") or []) + (m.get("resets") or [])}
    parts = m["parts"]
    modes = {c.get("id") for c in m.get("clock_modes") or []}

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

    def ptof(i) -> str | None:
        """The part type of an element, if one (a vendor driver may name several: none here)."""
        t = els.get(i, {}).get("part_type")
        return t if isinstance(t, str) else None

    def ancestors(i: str) -> list[str]:
        out, p = [], els.get(i, {}).get("parent")
        while p in els and p not in out:
            out.append(p)
            p = els[p].get("parent")
        return out

    def tbd(o: str, v) -> None:
        if isinstance(v, dict) and "tbd" in v and v["tbd"] not in issues:
            F.append(f"{o}: tbd {v['tbd']} not an issue of syr/issues.md")

    approved: dict[str, str | None] = {}
    for i, e in els.items():
        kind, ots = e.get("kind"), e.get("origin") == "off-the-shelf"
        if kind not in KINDS:
            F.append(f"{i}: kind '{kind}' not in {sorted(KINDS)}")
        elif e.get("origin") not in ({"off-the-shelf"} if kind in archmodel.OTS_KINDS else ORIGIN.get(kind, {"developed"})):
            F.append(f"{i}: origin '{e.get('origin')}' does not fit kind {kind}")
        if "parent" not in e:
            if tree_kind.get(i) != "element":
                F.append(f"{i}: no parent, and not a first-level element of the product tree")
        elif e.get("parent") not in tree_ids and e.get("parent") not in els:
            F.append(f"{i}: parent {e.get('parent')} not in the product tree or the elements")
        if not e.get("function"):
            F.append(f"{i}: no function")
        basis(i, e.get("basis"))
        pt = e.get("part_type")
        if ots and not pt and e.get("issue") not in issues:
            F.append(f"{i}: off-the-shelf element without part_type or an issue of syr/issues.md")
        if pt and not ots:
            F.append(f"{i}: part_type on a developed element")
        if isinstance(pt, list) and kind != "ps-component":
            F.append(f"{i}: a list of part types only on a vendor driver (ps-component)")
        for t in (pt if isinstance(pt, list) else [pt] if pt and ots else []):
            if t not in parts:
                F.append(f"{i}: part type {t} has no device model (arch/model/parts/{t}.yaml)")
            elif e.get("issue") not in issues:
                approved.setdefault(t, approval(project, t))
                if approved[t]:
                    F.append(f"{i}: {approved[t]}")
        pt = pt if isinstance(pt, str) else None
        host = e.get("allocated_to")
        if kind in HOSTED:
            h = els.get(host) or {}
            if h.get("kind") not in ("block", "device"):
                F.append(f"{i}: {kind} not allocated to the bought block that hosts it (allocated_to {host})")
            if host in ancestors(i):
                F.append(f"{i}: contained in its host {host}: allocated to it, not below it")
        elif host is not None:
            F.append(f"{i}: allocated_to only on {sorted(HOSTED)}")
        prof = {x.get("id"): x for x in (parts.get(pt) or {}).get("profile") or []}
        for v in e.get("values") or []:
            o = f"{i}: value {v.get('profile')}"
            if not ots or any(els[a].get("origin") == "developed" for a in ancestors(i) if a in els):
                F.append(f"{o}: values only on an off-the-shelf element no developed element holds or wraps (else in its spec.yaml)")
            elif v.get("profile") not in prof:
                F.append(f"{o}: not a profile item of {pt}")
            else:
                val = v.get("value")
                for md, x in (val.items() if isinstance(val, dict) and "tbd" not in val else [(None, val)]):
                    if md is not None and md not in modes:
                        F.append(f"{o}: {md} not a clock mode of system.yaml")
                    tbd(o, x)
                    why = archmodel.within(x, v.get("unit"), prof[v["profile"]].get("range"))
                    if why:
                        F.append(f"{o}: {why} (device model range)")
            basis(o, v.get("basis"))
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
        if x.get("part_type"):  # offered from a device model: checked by check_device.py
            continue
        e = els.get(x.get("element"))
        if not e:
            F.append(f"{i}: element {x.get('element')} not declared")
        elif x.get("vendor"):
            F.append(f"{i}: a vendor method belongs in the device model of its part type")
        else:
            if e.get("kind") != "pl-module" or e.get("origin") != "developed":
                F.append(f"{i}: a specified driver method must be on a developed pl-module (else cite a vendor)")
            miss = METHOD_FIELDS - set(x)
            if miss:
                F.append(f"{i}: lacks {sorted(miss)}")
        if re.search(r"\b(register|REG_|0x[0-9A-Fa-f]+)\b", str(x.get("purpose", ""))):
            F.append(f"{i}: purpose names a register (AD-05)")
        basis(i, x.get("basis"))
    def port(el: str, pid, kinds: tuple) -> dict | None:
        """The port of an element's part type, if of one of the kinds."""
        pt = parts.get(ptof(el)) or {}
        p = next((x for x in pt.get("ports") or [] if x.get("id") == pid), None)
        return p if p and p.get("kind") in kinds else None

    def states(el: str) -> set:
        pt = parts.get(ptof(el)) or {}
        return {x.get("id") for k in ("states", "monitors") for x in pt.get(k) or []}

    feeds: dict[str, list[str]] = {}  # "<element>.<port>" -> clocks and syncs into it
    for kind_ in ("clocks", "syncs"):
        for c in m.get(kind_) or []:
            for x in c.get("consumers") or []:
                feeds.setdefault(str(x), []).append(c.get("id"))

    reached: set[tuple] = set()  # (part type, port, internal, state or monitor) on a walked clock path

    def external(cid: str, seen: set, md=None) -> bool:
        """The clock or sync, in clock mode md (None: any), reaches an external item of the product tree through the
        device models' clocks, an oscillator of a part or a lane's clock."""
        if cid in seen or cid not in clk:
            return False
        seen.add(cid)
        c = clk[cid]
        if md is not None and md not in (c.get("modes") or [md]):
            return False
        src = c.get("source")
        if src not in els:
            return tree_kind.get(src) == "external"
        if c.get("port") is None:
            return any(external(x, seen, md) for x in c.get("from") or [])
        pt = parts.get(ptof(src)) or {}
        nodes = {x.get("id"): x for k in ("ports", "internals") for x in pt.get(k) or []}
        todo, ins, done, born = [c.get("port")], [], set(), False
        while todo:
            n = todo.pop()
            if n in done or n not in nodes:
                continue
            done.add(n)
            reached.add((ptof(src), n))
            if nodes[n].get("lock"):
                reached.add((ptof(src), nodes[n]["lock"]))
            x = nodes[n]
            born |= x.get("kind") == "oscillator"  # a clock born in the part, cited in its device model
            if x.get("kind") in ("clock-in", "sync-in", "data"):  # data: a clock embedded in a serial lane (cdr)
                ins.append(n)
            todo += list(x.get("from") or []) + list(x.get("inputs") or [])
        return born or any(external(f, seen, md) for q in ins for f in feeds.get(f"{src}.{q}", []))

    for kind_ in ("clocks", "syncs", "resets"):
        for c in m.get(kind_) or []:
            i, src = c.get("id"), c.get("source")
            if not src or not c.get("consumers"):
                F.append(f"{i}: clock, sync or reset without source or consumers")
            basis(i, c.get("basis"))
            if kind_ == "resets":
                continue
            out_k, in_k = (("clock-out",), ("clock-in", "data")) if kind_ == "clocks" else (("sync-out",), ("sync-in", "data"))
            ranges = []
            if ptof(src):
                p = port(src, c.get("port"), out_k)
                if p is None:
                    F.append(f"{i}: port {c.get('port')} not a {out_k[0]} port of the device model of {src}")
                else:
                    ranges.append(p)
                    if p.get("lock") is not None and p["lock"] not in states(src):
                        F.append(f"{i}: lock condition {p['lock']} of port {p['id']} not a state or monitoring point of the device model of {src}")
            cm = set(c.get("modes") or modes)
            for md in sorted(cm - modes):
                F.append(f"{i}: mode {md} not a clock mode of system.yaml")
            for x in c.get("consumers") or []:
                el, _, pid = str(x).partition(".")
                if el not in els and el not in tree_ids:
                    F.append(f"{i}: consumer {x} not an element or product-tree item")
                elif pid:
                    p = port(el, pid, in_k)
                    if p is None:
                        F.append(f"{i}: consumer {x} not a {in_k[0]} or data port of the device model of {el}")
                    elif p.get("range"):
                        ranges.append(p)
            if kind_ == "clocks":
                fq = c.get("frequency")
                if not isinstance(fq, dict) or not fq:
                    F.append(f"{i}: no frequency per clock mode")
                else:
                    for md, v in fq.items():
                        if md not in cm:
                            F.append(f"{i}: frequency for {md}, not a clock mode of system.yaml or of its modes")
                        tbd(f"{i}: frequency in {md}", v)
                        for p in ranges:
                            why = archmodel.within(v, c.get("unit"), p.get("range"))
                            if why:
                                F.append(f"{i}: frequency in {md}: {why} (port {p.get('id')})")
                    for md in sorted(cm & modes - set(fq)):
                        F.append(f"{i}: no frequency in clock mode {md}")
            for md in sorted(cm & modes) or [None]:
                if not external(i, set(), md):
                    F.append(f"{i}: not traced to an external source through the device models' clocks" + (f" in clock mode {md}" if md else ""))
    used_pts = {ptof(e) for e in els}
    marked = {(t, x.get("id")) for t in used_pts for k in ("ports", "internals", "states", "monitors")
              for x in (parts.get(t) or {}).get(k) or [] if "clock-view" in (x.get("uses") or [])}
    ends = [(c.get("source"), c.get("port")) for c in clk.values()] + [tuple(str(x).split(".", 1)) for c in clk.values() for x in c.get("consumers") or [] if "." in str(x)]
    on_path = {(ptof(e), q) for e, q in ends} | reached
    for t, pid in sorted(marked - on_path):
        F.append(f"{t}: {pid} is used by the clock and synchronization view but is on no clock or sync path of level 1")
    for c in m.get("clock_modes") or []:
        if not c.get("id") or not c.get("name"):
            F.append(f"clock mode {c.get('id')}: needs id and name")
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
    for r, (kind, *_) in sorted(req_texts.collect(project).items()):
        if kind in ("row", "sub", "reworded") and r not in count:
            F.append(f"allocation: subrequirement {r} has no allocation record and no issue")
    roots = {archmodel.root(els, i) for i in els}
    for t in tree.get("items", []):  # every first-level element of the product tree is represented
        if t.get("kind") == "element":
            if t["id"] not in roots:
                F.append(f"{t['id']}: first-level element of the product tree has no element in the model")
    for f in sorted((project / "arch/threads").glob("*.yaml")):  # no allocation outside level 1
        extra = set(load(f) or {}) - THREAD_KEYS
        if extra:
            F.append(f"{f.name}: thread file holds {sorted(extra)}, outside {sorted(THREAD_KEYS)} (no allocation outside level 1)")
    return F


def selftest() -> int:
    def git(p: Path, *args: str) -> None:
        subprocess.run(["git", "-C", str(p), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        for sub in ("syr/graph", "syr/stated", "syr/context", "arch/recovery", "arch/threads"):
            (p / sub).mkdir(parents=True)
        (p / "syr/graph/a.yaml").write_text("rows:\n- id: AAAAAA\n  sid: S1\n  text: t\n  subrequirements:\n  - id: BBBBBB\n    text: u\nparameters:\n- id: PPPPPP\n  name: n\n  value: 1\n")
        (p / "syr/stated/passages.yaml").write_text(yaml.safe_dump({"passages": [{"id": "QQQQQQ", "text": "t"}]}))
        (p / "syr/issues.md").write_text("| ISS-1 | x |\n")
        (p / "syr/context/product-tree.yaml").write_text(yaml.safe_dump({"items": [
            {"id": "PLPLPL", "kind": "element"}, {"id": "PSPSPS", "kind": "element"}, {"id": "RFRFRF", "kind": "element"},
            {"id": "BRDBRD", "kind": "element"}, {"id": "EXTEXT", "kind": "external"}, {"id": "OSCOSC", "kind": "external"}]}))
        (p / "arch/recovery/system.yaml").write_text(yaml.safe_dump({"candidates": [{"id": "RC-001", "level": "system", "outcome": "taken"}]}))
        (p / "arch/recovery/mod.yaml").write_text(yaml.safe_dump({"element": "mod", "thread": "t", "candidates": [{"id": "RC-002", "level": "pl", "outcome": "taken"}]}))
        thread = {"thread": "t", "scope": "s", "scenarios": ["OPS-01"], "mapping": []}
        tf = p / "arch/threads/t.yaml"
        E = lambda i, kind, parent, **k: {"id": i, "name": i, **({"parent": parent} if parent else {}), "kind": kind,
                                          "origin": "off-the-shelf" if kind in archmodel.OTS_KINDS else "developed", "function": "f", "basis": ["AAAAAA"], **k}
        good = {
            "elements": [
                E("RFRFRF", "device", None, part_type="soc"), E("pl_blk", "block", "RFRFRF", part_type="fabric"),
                E("fw", "pl-firmware", "PLPLPL", allocated_to="pl_blk"), E("mod", "pl-module", "fw"), E("sub", "pl-module", "mod"),
                E("ipx", "ip", "mod", part_type="pll"), E("drv", "ps-component", "PSPSPS", basis=["RC-001"]),
                E("vdrv", "ps-component", "PSPSPS", origin="off-the-shelf", part_type="pll"),
                E("clkdev", "device", "BRDBRD", part_type="pll", basis=["SD-001", "QQQQQQ"], values=[{"profile": "mode", "value": "a", "basis": ["AAAAAA"]}])],
            "interfaces": [{"id": "if1", "ends": ["drv", "mod"], "items": ["control"], "methods": ["mod.set"], "basis": ["AAAAAA"]},
                           {"id": "if2", "ends": ["drv", "clkdev"], "items": ["control"], "methods": ["clkdev.init"], "basis": ["AAAAAA"]}],
            "methods": [{"id": "mod.set", "element": "mod", "purpose": "set it", "parameters": [], "precondition": "p", "completion": "c", "idempotent": "yes", "basis": ["AAAAAA"]}],
            "clocks": [{"id": "ref", "source": "OSCOSC", "consumers": ["clkdev.ref_in"], "frequency": {"m1": 50}, "unit": "MHz", "basis": ["AAAAAA"]},
                       {"id": "clk", "source": "clkdev", "port": "out0", "consumers": ["mod", "pl_blk.clk_in"], "frequency": {"m1": 250}, "unit": "MHz", "basis": ["AAAAAA"]},
                       {"id": "dclk", "source": "mod", "from": ["clk"], "consumers": ["sub"], "frequency": {"m1": 125}, "unit": "MHz", "basis": ["AAAAAA"]}],
            "syncs": [{"id": "sy", "source": "clkdev", "port": "sync_out", "consumers": ["mod"], "basis": ["AAAAAA"]}],
            "resets": [{"id": "rst", "source": "drv", "consumers": ["mod"], "basis": ["AAAAAA"]}],
            "crossings": [{"id": "X-1", "from": "clk", "to": "rst", "at": "mod", "basis": ["AAAAAA"]}],
            "clock_modes": [{"id": "m1", "name": "Mode 1"}],
            "decisions": [{"id": "SD-001", "question": "q", "options": ["a", "b"], "choice": "a", "rationale": "r", "anchors": ["RC-001"]}],
            "allocations": [{"requirement": "AAAAAA", "to": ["mod"]}, {"requirement": "BBBBBB", "issue": "ISS-1"}],
            "parts": {
                "pll": {"part_type": "pll", "ports": [
                    {"id": "ref_in", "kind": "clock-in", "range": {"min": 10, "max": 100, "unit": "MHz"}},
                    {"id": "out0", "kind": "clock-out", "range": {"min": 100, "max": 500, "unit": "MHz"}, "from": ["vco"], "lock": "locked", "uses": ["clock-view"]},
                    {"id": "out1", "kind": "clock-out", "range": {"min": 100, "max": 500, "unit": "MHz"}, "from": ["vco"]},
                    {"id": "sync_out", "kind": "sync-out", "from": ["ref_in"]}],
                    "internals": [{"id": "vco", "kind": "pll", "inputs": ["ref_in"]}],
                    "states": [{"id": "locked", "entry": "lock detect high"}], "monitors": [{"id": "ld", "reads": "pin"}],
                    "profile": [{"id": "mode", "range": {"set": ["a", "b"]}}],
                    "methods": [{"id": "init", "purpose": "start", "vendor": "p_init"}]},
                "soc": {"part_type": "soc", "blocks": [{"id": "pl_blk", "part_type": "fabric"}]},
                "fabric": {"part_type": "fabric", "ports": [{"id": "clk_in", "kind": "clock-in", "range": {"min": 50, "max": 600, "unit": "MHz"}}]}},
        }

        def put(g, th=thread):
            import shutil
            shutil.rmtree(p / "arch/model", ignore_errors=True)
            archmodel.save_model(p, g)
            tf.write_text(yaml.safe_dump(th))

        put(good)
        git(p, "init", "-q")
        git(p, "add", "arch/model/parts")
        git(p, "commit", "-q", "-m", "parts")
        for t in ("pll", "soc", "fabric"):
            git(p, "tag", f"sya-part-{t}-v1")
        bad = check(p)
        if bad:
            print("selftest: good input fails:", bad)
            return 1
        el = lambda g, i: next(e for e in g["elements"] if e["id"] == i)
        ck = lambda g, i: next(c for c in g["clocks"] if c["id"] == i)
        seeds = {
            "id defined twice": lambda g: g["clocks"].append({**ck(g, "clk"), "id": "mod"}),
            "kind": lambda g: el(g, "mod").update(kind="box"),
            "does not fit kind": lambda g: el(g, "mod").update(origin="off-the-shelf"),
            "origin 'developed' does not fit kind block": lambda g: el(g, "pl_blk").update(origin="developed"),
            "parent": lambda g: el(g, "mod").update(parent="NOPE"),
            "parent cycle": lambda g: (el(g, "mod").update(parent="sub"), el(g, "sub").update(parent="mod")),
            "no parent, and not a first-level": lambda g: el(g, "drv").pop("parent"),
            "no function": lambda g: el(g, "mod").pop("function"),
            "no basis": lambda g: el(g, "mod").update(basis=[]),
            "not in syr/graph or syr/stated/passages.yaml": lambda g: el(g, "mod").update(basis=["ZZZZZZ"]),
            "not a taken system candidate": lambda g: el(g, "mod").update(basis=["RC-002"]),
            "needs 2 ends": lambda g: g["interfaces"][0].update(ends=["drv"]),
            "end ": lambda g: g["interfaces"][0].update(ends=["drv", "nowhere"]),
            "no items": lambda g: g["interfaces"][0].pop("items"),
            "not declared": lambda g: g["interfaces"][0].update(methods=["mod.nope"]),
            "not on an end": lambda g: g["interfaces"][0].update(methods=["clkdev.init"]),
            "belongs in the device model": lambda g: g["methods"][0].update(vendor="x"),
            "must be on a developed pl-module": lambda g: g["methods"].append({**g["methods"][0], "id": "drv.x", "element": "drv"}),
            "lacks": lambda g: g["methods"][0].pop("completion"),
            "names a register": lambda g: g["methods"][0].update(purpose="write register ENABLE"),
            "without part_type or an issue": lambda g: el(g, "ipx").pop("part_type"),
            "part_type on a developed": lambda g: el(g, "mod").update(part_type="pll"),
            "has no device model": lambda g: el(g, "ipx").update(part_type="ghost"),
            "not approved (no tag": lambda g: (el(g, "ipx").update(part_type="new"), g["parts"].update(new={"part_type": "new"})),
            "changed since sya-part-pll-v1": lambda g: g["parts"]["pll"]["states"].append({"id": "off", "entry": "e"}),
            "not allocated to the bought block": lambda g: el(g, "fw").update(allocated_to="drv"),
            "allocated_to only on": lambda g: el(g, "mod").update(allocated_to="pl_blk"),
            "values only on an off-the-shelf element no developed": lambda g: el(g, "ipx").update(values=[{"profile": "mode", "value": "a", "basis": ["AAAAAA"]}]),
            "not a profile item": lambda g: el(g, "clkdev")["values"][0].update(profile="nope"),
            "(device model range)": lambda g: el(g, "clkdev")["values"][0].update(value="c"),
            "not a clock-out port": lambda g: ck(g, "clk").update(port="ref_in"),
            "lock condition ghost of port out0": lambda g: g["parts"]["pll"]["ports"][1].update(lock="ghost"),
            "mode m9 not a clock mode": lambda g: ck(g, "clk").update(modes=["m9"]),
            "frequency for m1, not a clock mode of system.yaml or of its modes": lambda g: (g["clock_modes"].append({"id": "m2", "name": "Mode 2"}), ck(g, "dclk").update(modes=["m2"]), ck(g, "dclk")["frequency"].update(m2=125)),
            "tbd ISS-9 not an issue": lambda g: ck(g, "clk")["frequency"].update(m1={"tbd": "ISS-9"}),
            "contained in its host": lambda g: el(g, "fw").update(parent="pl_blk"),
            "not traced to an external source through the device models' clocks in clock mode m2": lambda g: (g["clock_modes"].append({"id": "m2", "name": "Mode 2"}), ck(g, "ref").update(modes=["m1"]), [ck(g, x)["frequency"].update(m2=ck(g, x)["frequency"]["m1"]) for x in ("ref", "clk", "dclk")]),
            "a list of part types only on a vendor driver": lambda g: el(g, "clkdev").update(part_type=["pll"]),
            "m3 not a clock mode": lambda g: el(g, "clkdev")["values"][0].update(value={"m3": "a"}),
            "vco2 is used by the clock": lambda g: (g["parts"]["pll"]["internals"].append({"id": "vco2", "kind": "pll", "inputs": ["ref_in"], "uses": ["clock-view"]}), g["parts"]["pll"]["internals"][0].update(uses=["clock-view"])) and None,
            "not a clock-in or data port": lambda g: ck(g, "clk")["consumers"].append("pl_blk.nope"),
            "not an element or product-tree item": lambda g: ck(g, "clk")["consumers"].append("ghost"),
            "no frequency per clock mode": lambda g: ck(g, "clk").pop("frequency"),
            "not a clock mode": lambda g: ck(g, "clk")["frequency"].update(m9=250),
            "outside 100 to 500": lambda g: ck(g, "clk")["frequency"].update(m1=0.6, ) or ck(g, "clk").update(unit="GHz"),
            "no frequency in clock mode m2": lambda g: g["clock_modes"].append({"id": "m2", "name": "Mode 2"}),
            "not traced to an external source": lambda g: g["clocks"].remove(ck(g, "ref")),
            "out1 is used by the clock and synchronization view": lambda g: g["parts"]["pll"]["ports"][2].update(uses=["clock-view"]),
            "without source": lambda g: g["syncs"][0].pop("source"),
            "at least 2 options": lambda g: g["decisions"][0].update(options=["a"], choice="a"),
            "choice is not": lambda g: g["decisions"][0].update(choice="c"),
            "no anchor": lambda g: g["decisions"][0].pop("anchors"),
            "crossing from ghost": lambda g: g["crossings"][0].update({"from": "ghost"}),
            "target": lambda g: g["allocations"][0].update(to=["ghost"]),
            "neither targets": lambda g: g["allocations"][0].pop("to"),
            "has no allocation record": lambda g: g.update(allocations=g["allocations"][:1]),
            "needs exactly one": lambda g: g["allocations"].append({"requirement": "AAAAAA", "to": ["drv"]}),
            "has no element in the model": lambda g: el(g, "clkdev").update(parent="PLPLPL"),
        }
        ok = True
        for name, seed in seeds.items():
            g = copy.deepcopy(good)
            try:
                seed(g)
                put(g)
            except ValueError as e:  # a seed save_model cannot place
                print(f"MISS {name}  ({e})")
                ok = False
                continue
            res = check(p)
            hit = any(name in x for x in res)
            print(f"{'OK  ' if hit else 'MISS'} {name}" + ("" if hit else f"  {res}"))
            ok &= hit
        put(good)
        mf = p / "arch/model/elements/mod.yaml"
        mf.write_text(mf.read_text().replace("at: mod", "at: nowhere"))
        res = check(p)
        hit = any("crossing at nowhere" in x for x in res) and any("X-1: held by elements/mod.yaml, belongs to no element" in x for x in res)
        print(f"{'OK  ' if hit else 'MISS'} crossing at nowhere, held by no element")
        ok &= hit
        g = copy.deepcopy(good)
        el(g, "ipx").update(part_type="new", issue="ISS-1")
        g["parts"]["new"] = {"part_type": "new"}
        put(g)
        hit = not check(p)
        print(f"{'OK  ' if hit else 'MISS'} an unapproved part type held by an issue passes")
        ok &= hit
        for name, tweak in {"a clock born in an oscillator of the part": lambda g: (g["clocks"].remove(ck(g, "ref")), g["parts"]["pll"]["internals"].append({"id": "xo", "kind": "oscillator"}), g["parts"]["pll"]["internals"][0].update(inputs=["xo"]), g["parts"]["pll"]["ports"][3].update({"from": ["vco"]})),
                            "a clock recovered from a data lane": lambda g: (ck(g, "ref").update(consumers=["clkdev.rx"]), g["parts"]["pll"]["ports"].append({"id": "rx", "kind": "data"}), g["parts"]["pll"]["internals"][0].update(inputs=["rx"]), g["parts"]["pll"]["ports"][3].update({"from": ["vco"]}))}.items():
            g = copy.deepcopy(good)
            tweak(g)
            put(g)
            res = [x for x in check(p) if "changed since" not in x]
            print(f"{'OK  ' if not res else 'MISS'} {name} passes" + ("" if not res else f"  {res}"))
            ok &= not res
        put(good, {**thread, "excludes": [{"element": "mod", "ruling": "r"}]})
        res = [x for x in check(p) if "outside level 1" in x]
        print(f"{'OK  ' if not res else 'MISS'} thread file with exclusions passes" + ("" if not res else f"  {res}"))
        ok &= not res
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
