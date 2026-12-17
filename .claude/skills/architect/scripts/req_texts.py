# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Print the text of requirements of the SYR graph, walking every nested list.

Usage:
  uv run req_texts.py <project> --thread <thread>        # the requirements of arch/recovery/<thread>.yaml
  uv run req_texts.py <project> <id> [<id> ...]
  uv run req_texts.py <project> --all                    # every id
Each line: id, kind (row, sub, reworded, parameter), the conditions (`when`) of its parents, its text,
and the code of its stated row. Use it for the thread list and for the brief of an independent reading.
"""
import sys
from pathlib import Path

import yaml


def walk(node, sid: str, whens: list[str], kind: str, out: dict) -> None:
    if not isinstance(node, dict):
        return
    w = whens + ([node["when"]] if node.get("when") else [])
    if node.get("id") and (node.get("text") or kind == "parameter"):
        if kind == "parameter":
            text = f'{node.get("name")}: {node.get("value")} {node.get("unit") or ""}'.strip()
            if node.get("notes"):
                text += f' ({node["notes"]})'
        else:
            text = node["text"]
        out[node["id"]] = (kind, " / ".join(w), text, sid)
    elif node.get("id") and node.get("subrequirements"):
        out.setdefault(node["id"], ("group", " / ".join(w), "", sid))
    for sub in node.get("subrequirements") or []:
        walk(sub, sid, w, "sub", out)
    for sub in node.get("reworded_subrequirements") or []:
        walk(sub, sid, w, "reworded", out)


def collect(project: Path) -> dict:
    out: dict = {}
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        d = yaml.safe_load(f.read_text()) or {}
        for row in d.get("rows") or []:
            walk(row, row.get("sid", ""), [], "row", out)
        for p in d.get("parameters") or []:
            walk(p, "parameter", [], "parameter", out)
    return out


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 1
    project = Path(argv[1])
    allr = collect(project)
    if argv[2] == "--thread":
        rec = yaml.safe_load((project / f"arch/recovery/{argv[3]}.yaml").read_text())
        ids = rec["thread"]["requirements"]
    elif argv[2] == "--all":
        ids = list(allr)
    else:
        ids = argv[2:]
    missing = 0
    for i in ids:
        if i not in allr:
            print(f"{i}\tMISSING")
            missing += 1
            continue
        kind, when, text, sid = allr[i]
        print(f"{i}\t{kind}\t{sid}\t" + (f"[{when}] " if when else "") + text)
    return 2 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
