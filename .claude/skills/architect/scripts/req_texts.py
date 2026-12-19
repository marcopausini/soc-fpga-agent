# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Print the text of requirements of the SYR graph, walking every nested list.

Usage:
  uv run req_texts.py <project> --thread <thread>        # the requirements of the thread's view (archmodel.py)
  uv run req_texts.py <project> <id> [<id> ...]
  uv run req_texts.py <project> --all                    # every id
  uv run req_texts.py --selftest
Each line: id, kind (row, sub, reworded, parameter), the code of its stated row, the conditions (`when`)
of its parents, its text. Under a `sub` or `reworded`, one line `parent <id>: <text>` per ancestor that has
a text, its row first: a subrequirement is read with its parent's statement (spec §4 rule 2).
Use it for the thread list and for the brief of an independent reading.
Kinds `row`, `sub` and `reworded` are the subrequirements; `group` and `parameter` are not.
"""
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel


def walk(node, sid: str, whens: list[str], kind: str, out: dict, parents: tuple = ()) -> None:
    """out[id] = (kind, when, text, sid, parents); parents: (id, text) of each ancestor with a text, row first."""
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
        out[node["id"]] = (kind, " / ".join(w), text, sid, parents)
    elif node.get("id") and node.get("subrequirements"):
        out.setdefault(node["id"], ("group", " / ".join(w), "", sid, parents))
    below = parents + (((node["id"], node["text"]),) if node.get("id") and node.get("text") else ())
    for sub in node.get("subrequirements") or []:
        walk(sub, sid, w, "sub", out, below)
    for sub in node.get("reworded_subrequirements") or []:
        walk(sub, sid, w, "reworded", out, below)


def collect(project: Path) -> dict:
    out: dict = {}
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        d = yaml.safe_load(f.read_text()) or {}
        for row in d.get("rows") or []:
            walk(row, row.get("sid", ""), [], "row", out)
        for p in d.get("parameters") or []:
            walk(p, "parameter", [], "parameter", out)
    return out


def selftest() -> int:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        archmodel.write_fixture(p, archmodel.fixture())
        c = collect(p)
        kinds = {i: v[0] for i, v in c.items()}
        want = {"AAAAAA": "row", "BBBBBB": "sub", "GGGGGG": "group", "CCCCCC": "sub", "DDDDDD": "row", "EEEEEE": "row", "PPPPPP": "parameter"}
        hit = kinds == want
        print(f"{'OK  ' if hit else 'MISS'} kinds per id" + ("" if hit else f"  {kinds}"))
        ids = archmodel.thread_view(p, "t")["requirements"]
        hit2 = ids == ["AAAAAA", "BBBBBB"] and all(i in c for i in ids)
        print(f"{'OK  ' if hit2 else 'MISS'} requirements of the thread view")
        # a subrequirement nested two deep carries its row's statement and its parent's, row first
        (p / "syr/graph/b.yaml").write_text(
            "rows:\n- id: RRRRRR\n  sid: S9\n  text: The unit shall support two taps, T1 and T2\n"
            "  subrequirements:\n  - id: MMMMMM\n    text: two taps\n    subrequirements:\n"
            "    - id: LLLLLL\n      text: T1 (before the gain)\n"
            "  reworded_subrequirements:\n  - id: WWWWWW\n    text: T2 after the gain\n")
        c = collect(p)
        row = ("RRRRRR", "The unit shall support two taps, T1 and T2")
        got = {i: c[i][4] for i in ("RRRRRR", "MMMMMM", "LLLLLL", "WWWWWW", "BBBBBB", "CCCCCC")}
        want3 = {"RRRRRR": (), "MMMMMM": (row,), "LLLLLL": (row, ("MMMMMM", "two taps")), "WWWWWW": (row,),
                 "BBBBBB": (("AAAAAA", "first"),), "CCCCCC": ()}
        hit3 = got == want3
        print(f"{'OK  ' if hit3 else 'MISS'} parent statements of each subrequirement" + ("" if hit3 else f"  {got}"))
        return 0 if hit and hit2 and hit3 else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) < 3:
        print(__doc__)
        return 1
    project = Path(argv[1])
    allr = collect(project)
    if argv[2] == "--thread":
        try:
            ids = archmodel.thread_view(project, argv[3])["requirements"]
        except ValueError as e:
            print(f"error: {e}")
            return 1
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
        kind, when, text, sid, parents = allr[i]
        print(f"{i}\t{kind}\t{sid}\t" + (f"[{when}] " if when else "") + text)
        if kind in ("sub", "reworded"):
            for pid, ptext in parents:
                print(f"\tparent {pid}: {ptext}")
    return 2 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
