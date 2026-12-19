# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Generate the clock and synchronization view (spec process.md §4 "Views"; AD-06) and the part views, as PlantUML.

From level 1 (archmodel.py): the clock modes, clocks and syncs of the element files, the device models' ports,
internals, states and monitoring points.
  arch/views/clock-<mode>.puml   one per clock mode: every clock and sync from its external source through the parts
                                 to the clock domains of the elements, with its frequency in that mode; the lock
                                 condition of each part on the path; each part links to its part view. A clock or
                                 sync with `modes` is drawn in those modes only
  arch/views/part-<type>.puml    the internals of a part type between its ports (reference)

Usage:
  uv run clock_view.py <project>                 # every clock mode, and the part view of each part type on a clock path
  uv run clock_view.py <project> --part <type>   # the part view only (device gate)
  uv run clock_view.py --selftest
Render to SVG with the plantuml skill of aeo-agent: the links work in SVG. Never edit the .puml by hand.
"""
import re
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel


def a(*i: str) -> str:
    return "n_" + "__".join(re.sub(r"\W", "_", str(x)) for x in i)


def part_view(m: dict, pt: str) -> list[str]:
    d = m["parts"][pt]
    L = ["@startuml", f"title Part view, {pt} (generated from arch/model/parts/{pt}.yaml)", "left to right direction",
         f'component "{pt}" as {a(pt)} {{']
    for p in d.get("ports") or []:
        kw = "portin" if str(p.get("kind", "")).endswith("-in") else "portout"
        L.append(f'  {kw} "{p["id"]}" as {a(pt, p["id"])}')
    for x in d.get("internals") or []:
        L.append(f'  component "{x["id"]}\\n<<{x.get("kind", "")}>>" as {a(pt, x["id"])}')
    L.append("}")
    for x in (d.get("ports") or []) + (d.get("internals") or []):
        for src in (x.get("from") or []) + (x.get("inputs") or []):
            L.append(f'{a(pt, src)} --> {a(pt, x["id"])}')
    for p in d.get("ports") or []:
        if p.get("lock"):
            L.append(f'note right of {a(pt, p["id"])} : lock: {p["lock"]}')
    L.append("@enduml")
    return L


def mode_view(m: dict, tree: dict, mode: dict) -> list[str]:
    els = {e["id"]: e for e in m["elements"]}
    sigs = [(k, c) for k, key in (("clock", "clocks"), ("sync", "syncs")) for c in m.get(key) or []
            if mode["id"] in (c.get("modes") or [mode["id"]])]  # the signals of this mode
    ends: dict[str, set] = {}  # element or external item -> its ports on the path
    for _, c in sigs:
        ends.setdefault(c.get("source"), set()).update([c["port"]] if c.get("port") else [])
        for x in c.get("consumers") or []:
            el, _, pid = str(x).partition(".")
            ends.setdefault(el, set()).update([pid] if pid else [])
    locks: dict[str, set] = {}  # the lock condition of each part on the path, from its device model
    for i in ends:
        for p in (m["parts"].get(str(els.get(i, {}).get("part_type"))) or {}).get("ports") or []:
            if p.get("id") in ends[i] and p.get("lock"):
                locks.setdefault(i, set()).add(p["lock"])
    L = ["@startuml", f'title Clock and synchronization view, clock mode {mode.get("name", mode["id"])} [{mode["id"]}] (generated from level 1)',
         "left to right direction", "skinparam componentStyle rectangle"]
    for i in sorted(ends):
        e = els.get(i)
        if e is None:
            L.append(f'node "{tree.get(i, {}).get("name", i)}" as {a(i)}')
            continue
        pt = str(e.get("part_type"))
        link = f" [[part-{pt}.svg]]" if pt in m["parts"] else ""
        st = " <<off-the-shelf>>" if e.get("origin") == "off-the-shelf" else ""
        body = "".join(f'\n  {"portin" if p in {str(x).partition(".")[2] for _, c in sigs for x in c.get("consumers") or [] if str(x).startswith(i + ".")} else "portout"} "{p}" as {a(i, p)}'
                       for p in sorted(ends[i]))
        L.append(f'component "{e.get("name", i)}\\n[{i}]" as {a(i)}{st}{link}' + (f" {{{body}\n}}" if body else ""))
        if i in locks:
            L.append(f'note bottom of {a(i)} : lock: {", ".join(sorted(locks[i]))}')
    for kind, c in sigs:
        src = a(c["source"], c["port"]) if c.get("port") else a(c.get("source"))
        f = (c.get("frequency") or {}).get(mode["id"]) if kind == "clock" else None
        label = c["id"] + (f"\\n{f.get('tbd') if isinstance(f, dict) else f} {c.get('unit', '')}".rstrip() if f is not None else "")
        arrow = "-->" if kind == "clock" else "..>"
        for x in c.get("consumers") or []:
            el, _, pid = str(x).partition(".")
            L.append(f"{src} {arrow} {a(el, pid) if pid else a(el)} : {label}")
    L.append("@enduml")
    return L


def build(project: Path, part: str | None = None) -> list[Path]:
    m = archmodel.load_model(project)
    out = project / "arch/views"
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    if part:
        if part not in m["parts"]:
            raise ValueError(f"arch/model/parts/{part}.yaml missing")
        pts = [part]
    else:
        tf = project / "syr/context/product-tree.yaml"
        tree = {x["id"]: x for x in ((yaml.safe_load(tf.read_text()) if tf.exists() else {}) or {}).get("items") or []}
        if not m.get("clock_modes"):
            raise ValueError("no clock_modes in arch/model/system.yaml")
        for md in m["clock_modes"]:
            f = out / f"clock-{md['id']}.puml"
            f.write_text("\n".join(mode_view(m, tree, md)) + "\n")
            written.append(f)
        els = {e["id"]: e for e in m["elements"]}
        on = {str(x).partition(".")[0] for k in ("clocks", "syncs") for c in m.get(k) or [] for x in [c.get("source")] + list(c.get("consumers") or [])}
        pts = sorted({els[i].get("part_type") for i in on if i in els and str(els[i].get("part_type")) in m["parts"]})
    for pt in pts:
        f = out / f"part-{pt}.puml"
        f.write_text("\n".join(part_view(m, pt)) + "\n")
        written.append(f)
    return written


def selftest() -> int:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        docs = archmodel.fixture()
        md = docs["model"]
        md["parts"]["xchip"].update(ports=[
            {"id": "ref_in", "kind": "clock-in", "range": {"min": 1, "max": 100, "unit": "MHz"}},
            {"id": "out0", "kind": "clock-out", "range": {"min": 1, "max": 2, "unit": "GHz"}, "from": ["vco"], "lock": "ld"},
            {"id": "sy", "kind": "sync-out", "from": ["ref_in"]}],
            internals=[{"id": "vco", "kind": "pll", "inputs": ["ref_in"]}], monitors=[{"id": "ld"}], states=[{"id": "locked"}])
        md["clock_modes"] = [{"id": "m1", "name": "One"}, {"id": "m2", "name": "Two"}]
        md["clocks"] = [{"id": "ref", "source": "EXTEXT", "consumers": ["DEVDEV.ref_in"], "frequency": {"m1": 10, "m2": 20}, "unit": "MHz"},
                        {"id": "clk", "source": "DEVDEV", "port": "out0", "consumers": ["mod"], "frequency": {"m1": 1.5, "m2": {"tbd": "ISS-1"}}, "unit": "GHz"}]
        md["syncs"] = [{"id": "sync", "source": "DEVDEV", "port": "sy", "consumers": ["mod", "oth"], "modes": ["m1"]}]
        archmodel.write_fixture(p, docs)
        got = sorted(x.name for x in build(p))
        v1 = (p / "arch/views/clock-m1.puml").read_text()
        v2 = (p / "arch/views/clock-m2.puml").read_text()
        pv = (p / "arch/views/part-xchip.puml").read_text()
        checks = {
            "one view per clock mode, one part view per part type on a path": got == ["clock-m1.puml", "clock-m2.puml", "part-xchip.puml"],
            "external source as a node": 'node "Ext" as n_EXTEXT' in v1,
            "a part opens to its part view": "[[part-xchip.svg]]" in v1,
            "the part's ports on the path": 'portin "ref_in" as n_DEVDEV__ref_in' in v1 and 'portout "out0" as n_DEVDEV__out0' in v1,
            "frequency of the mode on the edge": "n_DEVDEV__out0 --> n_mod : clk\\n1.5 GHz" in v1 and "clk\\nISS-1 GHz" in v2,
            "sync dashed to each receiver": "n_DEVDEV__sy ..> n_mod : sync" in v1 and "n_DEVDEV__sy ..> n_oth : sync" in v1,
            "lock condition of the part, from its device model": "lock: ld" in v1,
            "a sync absent in a mode is not drawn": "sync" in v1 and ": sync" not in v2,
            "part view: internals between the ports": "n_xchip__ref_in --> n_xchip__vco" in pv and "n_xchip__vco --> n_xchip__out0" in pv,
            "--part writes the part view only": [x.name for x in build(p, "xchip")] == ["part-xchip.puml"],
        }
        ok = True
        for k, hit in checks.items():
            print(f"{'OK  ' if hit else 'MISS'} {k}")
            ok &= hit
        return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) not in (2, 4) or len(argv) == 4 and argv[2] != "--part":
        print(__doc__)
        return 1
    try:
        for f in build(Path(argv[1]), argv[3] if len(argv) == 4 else None):
            print(f)
    except ValueError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
