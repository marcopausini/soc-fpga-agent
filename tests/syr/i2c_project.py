"""Helpers of the tests of part I2c (split, reconcile, propose): the made-up project in its state after the import,
fake replies of the calls, and reads of the graph files.

`imported(project)`: the fixture project of `conftest.py` with the files that the import writes, made up in
`fixtures/i2c/project/` (no project content, SYRA.R57): the passage index of the source's version 2; the graph files
`control`, `io`, `power`, `none` (the live rows by the area of their first cited section, the withdrawn row
`rejected`), `parameters` and `issues` (the stub issue ISS-14 on section 1.2); `reserved.yaml` with the
identifiers of the sentence children of the removed flat graph. The files of `earlier.replace` are removed, as the
import removes them, and `adopt.graph` is taken out of the configuration (its file is one of them). Committed on
branch `run`, so that a project run passes the guard of SYRA.R188.
"""
import shutil
from pathlib import Path

from syr.adapter import Backends
from syr.common import dump_yaml

FIX = Path(__file__).resolve().parent / "fixtures" / "i2c"
USAGE = {"input_tokens": 600, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 300, "output_tokens": 100}


def imported(project, commit=True):
    shutil.copytree(FIX / "project", project.root, dirs_exist_ok=True)
    for rel in ("syr/stated/graph.yaml", "syr/pilot/split-tree/split-tree.yaml"):
        p = project.path(rel)
        if p.exists():
            p.unlink()
    project.edit_config(lambda c: c["adopt"].pop("graph", None))
    p = project.path("syr/issues.md")
    p.write_text(p.read_text(encoding="utf-8") + "| ISS-14 | Section 1.2 is a stub. `section 1.2` | import | project authority | open | |\n",
                 encoding="utf-8")
    if commit:
        project.commit_all("state after the import")
    return project


def fake(replies):
    """Backends `fake` from {call name: [reply, …]}; a reply is a mapping (the YAML of the block), a callable of the
    call giving it, or a mapping with `text`, `exit`, `stop_reason` as the adapter's fake entries."""
    calls = {}
    for name, rs in replies.items():
        out = []
        for r in rs:
            if callable(r):
                out.append({"fn": r, "usage": USAGE})
            elif isinstance(r, dict) and ({"text", "exit", "stop_reason", "fn"} & set(r)):
                out.append({"usage": USAGE, **r})
            else:
                out.append({"yaml": r, "usage": USAGE})
        calls[name] = {"replies": out}
    return Backends("fake", calls)


def graph(store, area):
    return store.read_graph(store.cfg.area_files()[area]) or {}


def row(store, sid):
    for rel in store.cfg.area_files().values():
        for r in (store.read_graph(rel) or {}).get("rows") or []:
            if r["sid"] == sid:
                return r
    return None


def issues(store):
    return (store.read_graph(store.cfg["graph"]["issues"]) or {}).get("issues") or []


def nodes(r):
    out = []

    def walk(ns):
        for n in ns or []:
            out.append(n)
            walk(n.get("children"))

    walk(r.get("tree"))
    return out


TREES = {
    "DUT-IF-01": [{"key": "1", "when": "When the host link is enabled", "text": "the DUT shall answer each host request",
                   "children": [{"key": "1.1", "text": "within 10 µs"}]}],
    "DUT-IF-02": [{"key": "1", "text": "The DUT shall provide two serial ports"},
                  {"key": "2", "text": "shall hold their settings after reset",
                   "reworded": "The DUT shall hold the settings of the serial ports after reset.",
                   "reason": "Its subject is named only in the first sentence"}],
    "DUT-IF-03": [{"key": "1", "when": "While the supply is below P_VMIN", "text": "the DUT shall keep the serial ports disabled"}],
    "DUT-DBG-04": [{"key": "1", "text": "The DUT shall log debug events"}],
    "DUT-PWR-05": [{"key": "1", "text": "The DUT shall draw at most TBD mA from the supply"}],
    "DUT-IF-06": [{"key": "1", "text": "The DUT shall drive the status pin high", "children": [{"key": "1.1", "text": "within 1 ms of power-up"}]}],
    "DUT-GEN-08": [{"key": "1", "text": "The DUT shall load the values of section 3.1 at reset",
                    "children": [{"key": "1.1", "text": "for every requirement of section 3.2"}]}],
}
SETS = ("DUT-IF-01", "DUT-IF-03", "DUT-PWR-05", "DUT-GEN-08")  # first rows of the split sets of `split.rows: 2`


def sids_of(call):
    """The source identifiers of the rows of a split request."""
    text = Path(call.inputs[-1]).read_text(encoding="utf-8")
    return [line[3:].strip() for line in text.splitlines() if line.startswith("## ")]


def tree_reply(call):
    return {"rows": [{"row": s, "tree": TREES[s], "no_obligation": []} for s in sids_of(call)]}


def split_all(project, out=None):
    """`syr split --all` with the trees of `TREES`."""
    b = fake({f"split-{s}": [tree_reply] for s in SETS})
    assert project.syr("split", "--all", out=out, backends=b) == 0
    return b


def split_reply(*sids, trees=None):
    """A split reply giving each row a simple tree: one top node holding the row's first words and one child."""
    rows = []
    for sid in sids:
        t = (trees or {}).get(sid)
        rows.append({"row": sid, "tree": t if t is not None else [{"key": "1", "text": "The DUT shall"}],
                     "no_obligation": []})
    return {"rows": rows}


def fields_for(store, section, **extra):
    """A reconcile `rows` part giving every row and node of a unit its fields."""
    from syr.packet import Project
    u = Project(store).unit(section)
    out = [{"id": i, "type": "functional", "verification": "test", **extra.get(i, {})} for i in u.row_ids() + u.node_ids()]
    return out


def request(calls_dir, folder, name):
    return (Path(calls_dir) / folder / "calls" / f"{name}.request.md").read_text(encoding="utf-8")


def write_yaml(path, data):
    Path(path).write_text(dump_yaml(data), encoding="utf-8")
