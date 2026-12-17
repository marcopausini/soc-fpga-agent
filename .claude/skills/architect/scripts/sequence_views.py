# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Generate one PlantUML sequence diagram per operational scenario (spec process.md §5) from arch/scenarios/<thread>.yaml.

Usage: uv run sequence_views.py <project> <thread>   # writes arch/views/<thread>-<scenario id>.puml
Render with the plantuml skill of aeo-agent. Never edit the .puml by hand.
"""
import re
import sys
from pathlib import Path

import yaml


def a(i: str) -> str:
    return "n_" + re.sub(r"\W", "_", i)


def params(st: dict) -> str:
    p = st.get("args")
    if not p:
        return "()"
    if isinstance(p, dict):
        return "(" + ", ".join(f"{k}={v}" for k, v in p.items()) + ")"
    return f"({p})"


NAMES: dict[str, str] = {}


def steps(lines: list[str], ss, depth: int = 0) -> None:
    for st in ss or []:
        tr = ", ".join(st.get("traces") or [])
        if "call" in st:
            lines.append(f'{a(st["from"])} -> {a(st["to"])} : {st["call"].split(".")[-1]}{params(st)}  [{tr}]')
        elif "message" in st:
            lines.append(f'{a(st["from"])} -> {a(st["to"])} : {st["message"]}  [{tr}]')
        elif "reply" in st:
            lines.append(f'{a(st["from"])} --> {a(st["to"])} : {st["reply"]}  [{tr}]')
        elif "invoke" in st:
            lines.append(f'ref over {a(st["from"])} : {st["invoke"]} {NAMES.get(st["invoke"], "")}{params(st)}  [{tr}]')
        elif "wait" in st:
            w = st["wait"]
            dl = w.get("deadline") or f'TBD {w.get("issue", "")}'
            lines.append(f'note over {a(st["from"])} : wait until {w["condition"]}\\nwithin {dl}  [{tr}]')
        for alt in st.get("alt") or []:
            lines.append(f'alt {alt["when"]}')
            steps(lines, alt.get("steps"), depth + 1)
            lines.append("end")


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 1
    project, thread = Path(argv[1]), argv[2]
    s = yaml.safe_load((project / f"arch/scenarios/{thread}.yaml").read_text())
    m = yaml.safe_load((project / f"arch/model/{thread}.yaml").read_text())
    tree = {x["id"]: x for x in yaml.safe_load((project / "syr/context/product-tree.yaml").read_text())["items"]}
    els = {e["id"]: e for e in m.get("elements") or []}
    NAMES.update({x["id"]: x["name"] for x in s.get("scenarios") or []})
    out_dir = project / "arch/views"
    out_dir.mkdir(parents=True, exist_ok=True)
    for sc in s.get("scenarios") or []:
        L = ["@startuml", f'title {sc["id"]} {sc["name"]} (generated from arch/scenarios/{thread}.yaml)', "autonumber"]
        for x in sc["lifelines"]:
            e = els.get(x)
            kind = "actor" if (e and e.get("kind") == "external") or (not e and tree.get(x, {}).get("kind") == "external") else "participant"
            name = (e or tree.get(x, {})).get("name", x)
            L.append(f'{kind} "{name}" as {a(x)}')
        L.append(f'note over {a(sc["lifelines"][0])} : trigger: {sc["trigger"]}')
        if sc.get("on_call_failure"):
            L.append(f'note over {a(sc["lifelines"][0])} : on a failed call: {sc["on_call_failure"]}')
        if sc.get("preconditions"):
            L.append(f'note over {a(sc["lifelines"][0])} : preconditions: ' + "; ".join(sc["preconditions"]))
        steps(L, sc["steps"])
        L.append(f'note over {a(sc["lifelines"][0])} : outcome: {sc["outcome"]}')
        L.append("@enduml")
        f = out_dir / f'{thread}-{sc["id"]}.puml'
        f.write_text("\n".join(L) + "\n")
        print(f)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
