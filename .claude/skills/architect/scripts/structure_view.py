# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Generate the structure view (spec process.md §4) as PlantUML, from level 1 (archmodel.py).

Usage:
  uv run structure_view.py <project>            # the whole model: arch/views/system-structure.puml
  uv run structure_view.py <project> <thread>   # the elements, actors and interfaces of the thread's view (archmodel.py): arch/views/<thread>-structure.puml
  uv run structure_view.py --selftest
Interfaces are labelled by id (their items are in the model); method notes one per line.
Render it with the plantuml skill of aeo-agent. Never edit the .puml by hand.
"""
import re
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel


def alias(i: str) -> str:
    return "n_" + re.sub(r"\W", "_", i)


def render(m: dict, tree: dict, title: str, keep: set[str] | None, keep_ifs: set[str] | None,
           actors: set[str] | None = None) -> list[str]:
    """Lines of the diagram; `keep` is the element ids drawn (None: all), `keep_ifs` the interface ids,
    `actors` the product-tree items drawn as nodes (a thread's actors) besides those the interfaces reach."""
    all_els = {e["id"]: e for e in m.get("elements") or []}
    els = {i: e for i, e in all_els.items() if keep is None or i in keep}
    ifs = [f for f in m.get("interfaces") or [] if keep_ifs is None or f["id"] in keep_ifs]
    methods: dict[str, list[str]] = {}
    for x in m.get("methods") or []:
        methods.setdefault(x["element"], []).append(x["id"].split(".")[-1])
    groups: dict[str, list[str]] = {}
    for i in els:
        groups.setdefault(archmodel.root(all_els, i), []).append(i)
    out = ["@startuml", f"title {title}", "skinparam componentStyle rectangle"]
    used_tree: set[str] = set()
    for g, members in groups.items():
        name = tree.get(g, {}).get("name", g)
        out.append(f'package "{name}" as {alias(g)} {{')
        for i in members:
            if i == g:  # a first-level element is its package
                continue
            e = els[i]
            st = "<<off-the-shelf>>" if e["origin"] == "off-the-shelf" else ""
            out.append(f'  component "{e["name"]}\\n[{i}]" as {alias(i)} {st}')
        out.append("}")
    for x in sorted(actors or []):
        if x not in els and x not in groups:
            used_tree.add(x)
            out.insert(3, f'node "{tree.get(x, {}).get("name", x)}" as {alias(x)}')
    for f in ifs:
        a, b = f["ends"]
        for x in (a, b):
            if x not in els and x not in groups and x not in used_tree:
                used_tree.add(x)
                out.insert(3, f'node "{tree.get(x, {}).get("name", x)}" as {alias(x)}')
        out.append(f'{alias(a)} -- {alias(b)} : {f["id"]}')
    for i, e in els.items():
        if e.get("allocated_to") in all_els:
            out.append(f'{alias(i)} ..> {alias(e["allocated_to"])} : allocated to')
    for i, ms in methods.items():
        if i in els:
            out.append(f"note bottom of {alias(i)}\n" + "\n".join(f"  {x}" for x in sorted(ms)) + "\nend note")
    out.append("@enduml")
    return out


def build(project: Path, thread: str | None) -> Path:
    m = archmodel.load_model(project)
    tree = {x["id"]: x for x in yaml.safe_load((project / "syr/context/product-tree.yaml").read_text())["items"]}
    if thread:
        v = archmodel.thread_view(project, thread)
        title = f"Structure view, thread {thread} (generated from level 1)"
        lines = render(m, tree, title, set(v["elements"]), set(v["interfaces"]), set(v["actors"]))
        dst = project / f"arch/views/{thread}-structure.puml"
    else:
        lines = render(m, tree, "Structure view, system (generated from level 1)", None, None)
        dst = project / "arch/views/system-structure.puml"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(lines) + "\n")
    return dst


def selftest() -> int:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        archmodel.write_fixture(p, archmodel.fixture())
        whole = build(p, None).read_text()
        part = build(p, "t").read_text()
        checks = {
            "whole model: every element and interface": all(x in whole for x in ("[app]", "[mod]", "[oth]", ": if1", ": if2", ": if3")),
            "whole model: file name": (p / "arch/views/system-structure.puml").exists(),
            "thread view: its elements, actor and interfaces only": "[mod]" in part and "[oth]" not in part and ": if1" in part and ": if2" not in part and ": if3" in part and '"Ext" as n_EXTEXT' in part,
            "nodes outside every package": all(not l.startswith("node ") or i < next((k for k, x in enumerate(part.splitlines()) if x.startswith("package ")), 10**6)
                                               for i, l in enumerate(part.splitlines())),
            "thread view: file name": (p / "arch/views/t-structure.puml").exists(),
        }
        ok = True
        for k, hit in checks.items():
            print(f"{'OK  ' if hit else 'MISS'} {k}")
            ok &= hit
        return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) not in (2, 3):
        print(__doc__)
        return 1
    try:
        print(build(Path(argv[1]), argv[2] if len(argv) == 3 else None))
    except ValueError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
