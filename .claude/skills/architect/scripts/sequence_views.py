# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Generate one PlantUML sequence diagram per flow and white-box subfunction of a thread's view (spec process.md §5).

Usage:
  uv run sequence_views.py <project> <thread>   # writes arch/views/<scenario id>.puml (flows from arch/model/system.yaml, names and triggers from eli/opscon.yaml)
  uv run sequence_views.py --selftest
Render with the plantuml skill of aeo-agent. Never edit the .puml by hand.
"""
import re
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel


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


def build(project: Path, thread: str) -> list[Path]:
    m = archmodel.load_model(project)
    cat = {x["id"]: x for x in archmodel.load_catalogue(project).get("scenarios") or []}
    v = archmodel.thread_view(project, thread)
    tree = {x["id"]: x for x in yaml.safe_load((project / "syr/context/product-tree.yaml").read_text())["items"]}
    els = {e["id"]: e for e in m.get("elements") or []}
    info = {**cat, **{w["id"]: w for w in v["subfunctions"]}}  # name, trigger, preconditions, outcome per scenario id
    NAMES.update({i: x.get("name", "") for i, x in info.items()})
    out_dir = project / "arch/views"
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for body in [(f["scenario"], f) for f in v["flows"]] + [(w["id"], w) for w in v["subfunctions"]]:
        sid, sc = body
        head = info.get(sid, {})
        first = a(sc["lifelines"][0])
        L = ["@startuml", f'title {sid} {head.get("name", "")} (generated from arch/model/system.yaml)', "autonumber"]
        for x in sc["lifelines"]:
            e = els.get(x)
            kind = "actor" if (e and e.get("kind") == "external") or (not e and tree.get(x, {}).get("kind") == "external") else "participant"
            name = (e or tree.get(x, {})).get("name", x)
            L.append(f'{kind} "{name}" as {a(x)}')
        L.append(f'note over {first} : trigger: {head.get("trigger", "")}')
        if sc.get("on_call_failure"):
            L.append(f'note over {first} : on a failed call: {sc["on_call_failure"]}')
        if head.get("preconditions"):
            L.append(f'note over {first} : preconditions: ' + "; ".join(head["preconditions"]))
        steps(L, sc["steps"])
        L.append(f'note over {first} : outcome: {head.get("outcome", "")}')
        L.append("@enduml")
        f = out_dir / f"{sid}.puml"
        f.write_text("\n".join(L) + "\n")
        written.append(f)
    return written


def selftest() -> int:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        archmodel.write_fixture(p, archmodel.fixture())
        got = sorted(f.name for f in build(p, "t"))
        t1 = (p / "arch/views/OPS-01.puml").read_text()
        checks = {
            "one diagram per flow and subfunction of the view": got == ["OPS-01.puml", "WSF-01.puml"],
            "title names the scenario and the model": t1.splitlines()[1] == "title OPS-01 one (generated from arch/model/system.yaml)",
            "invoke step is a reference": "ref over n_app : WSF-01 w" in t1,
            "alt branch drawn": "alt fails" in t1,
        }
        ok = True
        for k, hit in checks.items():
            print(f"{'OK  ' if hit else 'MISS'} {k}")
            ok &= hit
        return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 3:
        print(__doc__)
        return 1
    try:
        for f in build(Path(argv[1]), argv[2]):
            print(f)
    except ValueError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
