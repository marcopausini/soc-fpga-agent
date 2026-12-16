"""Analysis unit of one functional area (process.md §5a, scope), assembled by script for activities 4 and 5.

  python -m syr.unit --project <p> --area <id> [--out <file.md>]
  python -m syr.unit --project <p> --new-ids <n> --seed <text>   n identifiers no file under syr/ holds yet

The unit holds: the area's stated requirements (cells verbatim) and issue items; the passages of the sections that
the section map places in the area, with their subsections; the passages of other sections that name one of these
sections (by the configured cite patterns), one of the area's row codes, or the name of a parameter whose source
cell cites one of these sections. Nothing is judged or shortened. Exit 0 done, 1 error.
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

from syr.importer import cites


def _load(p):
    return yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}


def _in(sec, secs):
    """True when section `sec` is one of `secs` or a subsection of one."""
    return any(sec == s or sec.startswith(s + ".") for s in secs)


def build(project, area):
    """dict: rows, issues, parameters, own (passages of the area's sections), named (passages elsewhere naming them)."""
    project = Path(project)
    cfg = _load(project / "syr/config.yaml")
    graph = cfg.get("graph") or {}
    files = graph.get("areas") or {}
    if area not in files:
        raise SystemExit(f"unit: area {area} has no graph file in graph.areas")
    smap = _load(project / cfg["areas"]).get("sections") or {}
    secs = [str(k) for k, v in smap.items() if (v or {}).get("area") == area]
    rows = [r for r in _load(project / files[area]).get("rows") or []]
    issues = [i for i in (_load(project / graph["issues"]).get("issues") or []) if i.get("area") == area] \
        if graph.get("issues") else []
    params = [q for q in (_load(project / graph["parameters"]).get("parameters") or [])
              if any(_in(s, secs) for s in cites(q.get("source_cell", ""), cfg))] if graph.get("parameters") else []
    passages = _load(project / cfg["adopt"]["passages"]).get("passages") or []
    sids = [str(r["sid"]) for r in rows]
    names = [str(q["name"]) for q in params if q.get("name")]
    own, named = [], []
    for p in passages:
        sec, text = str(p.get("section", "")), str(p.get("text", ""))
        if _in(sec, secs):
            own.append(p)
            continue
        why = [f"§{c}" for c in cites(text, cfg) if _in(c, secs)] + [s for s in sids if s in text] \
            + [n for n in names if n in text]
        if why:
            named.append({**p, "names": why})
    return {"area": area, "sections": secs, "rows": rows, "issues": issues, "parameters": params,
            "own": own, "named": named}


def markdown(u):
    out = [f"# Analysis unit: {u['area']}", "",
           f"Sections: {', '.join('§' + s for s in u['sections'])} (and their subsections)", "",
           f"## Stated requirements ({len(u['rows'])})", ""]
    for r in u["rows"]:
        out += [f"### {r['sid']} ({r['id']})", "", f"> {r['text']}", ""]
        for k, lab in (("value", "Value"), ("apply", "Apply mechanism"), ("source_cell", "Source cell")):
            if r.get(k):
                out.append(f"- {lab}: {r[k]}")
        out.append("")
    out += [f"## Issue items ({len(u['issues'])})", ""]
    out += [f"- {i.get('iss', i['id'])} ({i.get('subtype', '')}): "
            + " ".join(s.get("exact", "") for s in i.get("source") or []) for i in u["issues"]] + [""]
    out += [f"## Parameters citing the sections ({len(u['parameters'])})", ""]
    out += [f"- {q['name']}: {q.get('value', '')} {q.get('unit', '')} (source {q.get('source_cell', '')})".rstrip()
            for q in u["parameters"]] + [""]
    out += [f"## Passages of the sections ({len(u['own'])})", ""]
    out += [f"- [{p['id']}] §{p['section']} {p.get('block', '')}: {p['text']}" for p in u["own"]] + [""]
    out += [f"## Passages of other sections that name them ({len(u['named'])})", ""]
    out += [f"- [{p['id']}] §{p['section']} names {', '.join(p['names'])}: {p['text']}" for p in u["named"]] + [""]
    return "\n".join(out)


def new_ids(project, n, seed):
    """`n` identifiers of the graph's form that no YAML file under `<project>/syr/` holds; `graph.id` checks again."""
    from syr.ids import Drawer
    used = set()
    for f in (Path(project) / "syr").rglob("*.yaml"):
        used |= set(re.findall(r"\b[A-Z2-9]{6}\b", f.read_text(encoding="utf-8", errors="replace")))
    d = Drawer(seed, used)
    return [d.draw() for _ in range(n)]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m syr.unit")
    ap.add_argument("--project", required=True)
    ap.add_argument("--area")
    ap.add_argument("--out")
    ap.add_argument("--new-ids", type=int)
    ap.add_argument("--seed", default="unit")
    a = ap.parse_args(argv)
    if a.new_ids:
        print("\n".join(new_ids(a.project, a.new_ids, a.seed)))
        return 0
    if not a.area:
        ap.error("--area is required")
    u = build(a.project, a.area)
    text = markdown(u)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    print(f"unit {u['area']}: {len(u['rows'])} rows, {len(u['issues'])} issue items, {len(u['parameters'])} parameters, "
          f"{len(u['own'])} passages of {len(u['sections'])} sections, {len(u['named'])} passages naming them",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
