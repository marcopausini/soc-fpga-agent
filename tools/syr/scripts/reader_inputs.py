"""Inputs of the quality reader for one unit of a run (reader's brief §1; evaluation §4).

    uv run --project tools/syr python tools/syr/scripts/reader_inputs.py \
        --out <the run's --out> --calls <the run's calls folder> --unit <section> --dest <folder> \
        [--project <project folder>] [--seed <n>]

Writes `<dest>/<section>/` with the six files the reader gets: `packet.md`, `rows.md`, `items.yaml`, `tree.md`,
`rulings.md`, `system.md`; and `keymap.yaml`, which the reader never gets (item key -> the item's identifier in the
run, with the seed of the shuffle).

What the files hold, and where they come from:
- `packet.md`, `rows.md`: the driver's own inputs of the reconcile call (`syr.packet.packet_text`, `live_rows_text`),
  built from the files of `--out` (the project where `--out` lacks a file).
- `tree.md`: the elements and interfaces of the approved product tree whose name the packet holds.
- `rulings.md`: the rulings of `rulings.yaml` that concern the unit's rows, their nodes or the unit's passages.
- `system.md`: `system_names` of the configuration.
- `items.yaml`: one item per split row (the tree with `when`, `text`, `reworded` and each reading, and the parts under
  `no_obligation`), one per finding of `<calls>/reconcile/<section>/unit.yaml` and one per proposal of
  `<calls>/propose/<section>/unit.yaml`, numbered `I1`, `I2`, ... in an order shuffled by the seed. No status, no
  answer, no check result, no identifier of the run.

The project folder is the one the run's `--project` named, read from a `run.json` of the calls folder where `--project`
is not given.
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

from syr import config as config_mod
from syr import packet as P
from syr.common import Refused, dump_yaml, load_yaml, write
from syr.store import Store

DEFAULT_SEED = 1


# ------------------------------------------------------------------ the items


def node_items(nodes, path=()):
    """The tree of a row as the reader reads it: each node with `when`, `text`, `reworded`, its reading and children."""
    out = []
    for n in nodes or []:
        if not isinstance(n, dict):
            continue
        p = (*path, n)
        d = {k: n[k] for k in ("when", "text", "reworded") if n.get(k)}
        d["reading"] = P.reading(p)
        kids = node_items(n.get("children"), p)
        if kids:
            d["children"] = kids
        out.append(d)
    return out


def split_item(row):
    item = {"kind": "split", "row": row["id"], "sid": row.get("sid"), "tree": node_items(row.get("tree")),
            "no_obligation": [{"exact": str(x.get("exact")), "why": str(x.get("why") or "")}
                              for x in row.get("no_obligation") or [] if isinstance(x, dict)]}
    return item


def finding_item(f):
    """A finding of the reader's form: mark, quotes, question, options, recommendation, reason, `reworded`."""
    d = {"kind": "finding", "mark": f.get("mark"),
         "quotes": [{"ref": q.get("ref"), "exact": q.get("exact")} for q in f.get("quotes") or [] if isinstance(q, dict)],
         "question": f.get("question"),
         "options": [{k: o[k] for k in ("key", "text", "effect") if k in o} for o in f.get("options") or []
                     if isinstance(o, dict)],
         "recommendation": f.get("recommendation"), "reason": f.get("reason", "")}
    if f.get("reworded"):
        d["reworded"] = f["reworded"]
    return d


def proposal_item(p):
    """A proposal of the reader's form: the quote (passage and exact part), the text, the reason. The reply of a
    proposal holds no recommendation."""
    return {"kind": "proposal", "quote": {"ref": str(p.get("passage")), "exact": p.get("exact")},
            "text": p.get("text"), "reason": p.get("reason", "")}


def shuffled_keys(n, seed):
    """The order of `n` items after a seeded shuffle: `order[i]` is the index of the item given key `I<i+1>`."""
    order = list(range(n))
    random.Random(seed).shuffle(order)
    return order


def keyed(items, seed):
    """-> (items with their keys in key order, [(key, index in `items`)]) after the seeded shuffle."""
    order = shuffled_keys(len(items), seed)
    out = []
    for i, idx in enumerate(order, 1):
        out.append({"key": f"I{i}", **items[idx]})
    return out, [(f"I{i}", idx) for i, idx in enumerate(order, 1)]


def unit_record(calls, kind, section):
    p = Path(calls) / kind / str(section) / "unit.yaml"
    return load_yaml(p) if p.is_file() else {}


def run_items(model, u, calls):
    """[(item, identifier in the run)] of the unit, in canonical order: splits, findings, proposals."""
    out = []
    for _, r in u.rows:
        if r.get("tree"):
            out.append((split_item(r), {"kind": "split", "row": r["id"], "sid": r.get("sid")}))
    for f in unit_record(calls, "reconcile", u.section).get("findings") or []:
        if f.get("source", "call") == "call":
            out.append((finding_item(f), {"kind": "finding", "issue": f.get("issue"), "item": f.get("item"),
                                          "reply_key": f.get("key")}))
    for p in unit_record(calls, "propose", u.section).get("proposals") or []:
        out.append((proposal_item(p), {"kind": "proposal", "id": p.get("id"), "reply_key": p.get("key")}))
    return out


# ------------------------------------------------------------------ the other inputs


def tree_text(model, packet):
    """The elements and interfaces of the product tree that the unit's packet names."""
    low = packet.lower()
    L = ["# Product tree: elements and interfaces that the unit names", "", "Each item: [identifier] kind: name.", ""]
    n = 0
    for i in model.tree_items:
        name = str(i.get("name", "")).strip()
        if i.get("kind") in ("element", "interface") and name and name.lower() in low:
            L.append(f"[{i['id']}] {i['kind']}: {name}")
            n += 1
    if not n:
        L.append("None.")
    return "\n".join(L) + "\n"


def rulings_text(model, u):
    ids = set(u.row_ids()) | set(u.node_ids()) | set(u.passage_ids())
    L = ["# Rulings of the project authority that concern the unit's rows or passages", ""]
    rs = [r for r in model.rulings if set(map(str, r.get("items") or [])) & ids]
    for r in rs:
        L.append(dump_yaml([{k: r[k] for k in ("id", "gate", "question", "items", "answer") if k in r}]).rstrip())
    if not rs:
        L.append("None.")
    return "\n".join(L) + "\n"


def system_text(cfg):
    return "# Names of the system of interest\n\n" + "\n".join(f"- {n}" for n in cfg["system_names"]) + "\n"


def items_text(items):
    return dump_yaml({"items": items})


def keymap_text(pairs, ids, seed, section):
    return dump_yaml({"unit": section, "seed": seed,
                      "keys": [{"key": k, **ids[idx]} for k, idx in pairs]})


# ------------------------------------------------------------------ the driver of the script


def project_of(calls):
    """The `--project` of a command line recorded in a `run.json` of the calls folder."""
    for f in sorted(Path(calls).glob("*/run.json")) + sorted(Path(calls).glob("*/*/run.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for s in data.get("starts") or []:
            m = re.search(r"--project\s+(\S+)", s.get("command", ""))
            if m:
                return m.group(1)
    return None


def build(out, calls, section, dest, project=None, seed=DEFAULT_SEED):
    """Write the reader's inputs of one unit; returns the folder."""
    project = project or project_of(calls)
    if not project:
        raise Refused("reader_inputs: no --project given and no run.json of the calls folder names one")
    store = Store(project, out)
    store.cfg = config_mod.load(store, "reader-inputs")
    model = P.Project(store)
    section = str(section)
    if section not in model.sections:
        raise Refused(f"reader_inputs: no section {section} in the passage index")
    u = model.unit(section)
    packet = P.packet_text(model, u)
    pairs_items = run_items(model, u, calls)
    items, pairs = keyed([i for i, _ in pairs_items], seed)
    ids = [x for _, x in pairs_items]
    d = Path(dest) / section
    write(d / "packet.md", packet)
    write(d / "rows.md", P.live_rows_text(model))
    write(d / "items.yaml", items_text(items))
    write(d / "tree.md", tree_text(model, packet))
    write(d / "rulings.md", rulings_text(model, u))
    write(d / "system.md", system_text(store.cfg))
    write(d / "keymap.yaml", keymap_text(pairs, ids, seed, section))
    return d


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--out", required=True, help="the run's --out folder")
    a.add_argument("--calls", required=True, help="the run's calls folder")
    a.add_argument("--unit", required=True, help="the section of the unit")
    a.add_argument("--dest", required=True, help="folder that receives <section>/")
    a.add_argument("--project", help="the project folder (default: the --project of a run.json of the calls folder)")
    a.add_argument("--seed", type=int, default=DEFAULT_SEED, help="seed of the shuffle of the item keys")
    args = a.parse_args(argv)
    try:
        d = build(args.out, args.calls, args.unit, args.dest, args.project, args.seed)
    except Refused as e:
        print(f"reader_inputs: {e}", file=sys.stderr)
        return 1
    print(f"wrote {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
