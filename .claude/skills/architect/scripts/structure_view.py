# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Generate the structure view of a thread (spec process.md §4) as PlantUML, from arch/model/<thread>.yaml.

Usage: uv run structure_view.py <project> <thread>   # writes arch/views/<thread>-structure.puml
Render it with the plantuml skill of aeo-agent. Never edit the .puml by hand.
"""
import re
import sys
from pathlib import Path

import yaml


def alias(i: str) -> str:
    return "n_" + re.sub(r"\W", "_", i)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 1
    project, thread = Path(argv[1]), argv[2]
    m = yaml.safe_load((project / f"arch/model/{thread}.yaml").read_text())
    tree = {x["id"]: x for x in yaml.safe_load((project / "syr/context/product-tree.yaml").read_text())["items"]}
    els = {e["id"]: e for e in m.get("elements") or []}
    methods: dict[str, list[str]] = {}
    for x in m.get("methods") or []:
        methods.setdefault(x["element"], []).append(x["id"].split(".")[-1])
    groups: dict[str, list[str]] = {}
    for i, e in els.items():
        p = e["parent"]
        while p in els:
            p = els[p]["parent"]
        groups.setdefault(p, []).append(i)
    out = ["@startuml", f"title Structure view, thread {thread} (generated from arch/model/{thread}.yaml)",
           "skinparam componentStyle rectangle", "left to right direction"]
    used_tree: set[str] = set()
    for g, members in groups.items():
        name = tree.get(g, {}).get("name", g)
        out.append(f'package "{name}" as {alias(g)} {{')
        for i in members:
            e = els[i]
            st = "<<off-the-shelf>>" if e["origin"] == "off-the-shelf" else ""
            out.append(f'  component "{e["name"]}\\n[{i}]" as {alias(i)} {st}')
        out.append("}")
    for f in m.get("interfaces") or []:
        a, b = f["ends"]
        for x in (a, b):
            if x not in els and x not in groups and x not in used_tree:
                used_tree.add(x)
                out.insert(4, f'node "{tree.get(x, {}).get("name", x)}" as {alias(x)}')
        label = ", ".join(f["items"][:3]) + (" …" if len(f["items"]) > 3 else "")
        out.append(f"{alias(a)} -- {alias(b)} : {label}")
    for i, ms in methods.items():
        if i in els:
            out.append(f'note bottom of {alias(i)}\n  ' + "\\n".join(sorted(ms)) + "\nend note")
    out.append("@enduml")
    dst = project / f"arch/views/{thread}-structure.puml"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(out) + "\n")
    print(dst)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
