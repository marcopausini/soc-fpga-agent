"""Deterministic helpers of activity 3, import (process.md §5): the identifiers file the import adopts, and the
placement of the stated requirements in the functional areas. No call; the session decides, these apply.

  python -m syr.placement adopt-ids --project <p> --out <file>   earlier graph files -> flat identifiers file
  python -m syr.placement list --project <p>                     each row: file, cited sections and their areas
  python -m syr.placement move --project <p> --sid <code> --area <id>   move a row to the graph file of an area

`adopt-ids` reads every graph file in `syr/graph/` and writes, in the flat form that `adopt.graph` of the import
reads, the identifier of each stated row (by its row code `sid`) and of each parameter (by its anchor quote). Nothing
else of the earlier graph is written: no tree, finding, issue item or placement (process.md §5 rule 4).

`list` prints a Markdown table of every stated row of the configured area files: its row code, the area of the file
it stands in, the sections its source cell cites with the area of each (section map), and `provisional` when the
cited sections lie in more than one area or in none (rule 3).

`move` takes the row out of its graph file and appends it to the file of the area, unchanged. Exit 0 done, 1 error.
"""
import argparse
import sys
from pathlib import Path

import yaml

from syr.common import dump_yaml
from syr.importer import cites


def _load(p):
    return yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}


def _cfg(project):
    return _load(Path(project) / "syr/config.yaml")


def adopt_ids(project, out):
    items = []
    for f in sorted((Path(project) / "syr/graph").glob("*.yaml")):
        d = _load(f)
        for r in d.get("rows") or []:
            if isinstance(r, dict) and r.get("sid") and r.get("id"):
                items.append({"id": str(r["id"]), "kind": "requirement", "basis": "stated", "sid": str(r["sid"])})
        for p in d.get("parameters") or []:
            if isinstance(p, dict) and p.get("id"):
                exact = ((p.get("source") or [{}])[0] or {}).get("exact") or p.get("name") or ""
                items.append({"id": str(p["id"]), "kind": "parameter", "name": p.get("name"), "source": [{"exact": exact}]})
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("# Identifiers of the earlier graph, adopted by the import (process.md §5 rule 4); nothing else.\n"
                         + dump_yaml({"items": items}), encoding="utf-8")
    return items


def _area_files(project):
    return {str(a): Path(project) / f for a, f in ((_cfg(project).get("graph") or {}).get("areas") or {}).items()}


def rows(project):
    """[(sid, area of its file, [(section, area)], provisional)] in file order."""
    cfg = _cfg(project)
    smap = (_load(Path(project) / cfg["areas"]).get("sections") or {})
    out = []
    for area, f in _area_files(project).items():
        for r in (_load(f).get("rows") or []) if f.is_file() else []:
            secs = [(s, str((smap.get(s) or smap.get(s.rstrip("abcdefghij")) or {}).get("area", "?")))
                    for s in cites(r.get("source_cell", ""), cfg)]
            named = {a for _, a in secs if a not in ("none", "?")}
            out.append((str(r["sid"]), area, secs, len(named) != 1))
    return out


def decided(path):
    """Rows whose Answer cell is filled in the Markdown table(s) of `path` that have the columns Row and Answer."""
    out, head = set(), None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.lstrip().startswith("|"):
            head = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if head is None:
            head = cells if "Row" in cells and "Answer" in cells else []
            continue
        if not head or set(line) <= set("|-: "):
            continue
        rec = dict(zip(head, cells))
        answer = cells[-1] if len(cells) > len(head) else rec.get("Answer")  # a row with a stray empty cell
        if answer and rec.get("Row"):
            out.add(rec["Row"])
    return out


def move(project, sid, area):
    files = _area_files(project)
    if area not in files:
        raise SystemExit(f"placement: area {area} has no graph file in the configured graph.areas")
    for a, f in files.items():
        if not f.is_file():
            continue
        d = _load(f)
        hit = [r for r in d.get("rows") or [] if str(r.get("sid")) == sid]
        if not hit:
            continue
        if a == area:
            return f"{sid} already in {area}"
        d["rows"] = [r for r in d["rows"] if str(r.get("sid")) != sid]
        f.write_text(dump_yaml(d), encoding="utf-8")
        t = files[area]
        td = _load(t)
        td.setdefault("rows", []).append(hit[0])
        t.write_text(dump_yaml(td), encoding="utf-8")
        return f"{sid}: {a} -> {area}"
    raise SystemExit(f"placement: no row {sid} in the area files")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m syr.placement")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("adopt-ids")
    a.add_argument("--project", required=True)
    a.add_argument("--out", required=True)
    b = sub.add_parser("list")
    b.add_argument("--project", required=True)
    b.add_argument("--decided", help="a Markdown file with a placement table (columns Row and Answer): a row whose "
                   "Answer cell is filled is decided")
    c = sub.add_parser("move")
    c.add_argument("--project", required=True)
    c.add_argument("--sid", required=True)
    c.add_argument("--area", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "adopt-ids":
        items = adopt_ids(args.project, args.out)
        print(f"written {args.out}: {sum(i['kind'] == 'requirement' for i in items)} rows, "
              f"{sum(i['kind'] == 'parameter' for i in items)} parameters")
    elif args.cmd == "list":
        rs = rows(args.project)
        done = decided(args.decided) if args.decided else set()
        print("| Row | In | Cited sections (area) | Provisional |\n|---|---|---|---|")
        for sid, area, secs, prov in rs:
            mark = ("decided" if sid in done else "yes") if prov else ""
            print(f"| {sid} | {area} | {', '.join(f'{s} ({x})' for s, x in secs) or '—'} | {mark} |")
        prov = [sid for sid, *_, p in rs if p]
        print(f"\n{len(rs)} rows, {len(prov)} provisional, {sum(s not in done for s in prov)} open")
    else:
        print(move(args.project, args.sid, args.area))
    return 0


if __name__ == "__main__":
    sys.exit(main())
