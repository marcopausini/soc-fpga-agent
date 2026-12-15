"""CA-17 of WI-033: a node rejected at its items gate of SYR is not an input of the thread (ADA.R15, "not approved at
its items gate of `SYR`"; AD §1 inputs, "gated in `SYR`"; SYR §4.5, `rejected`: "Not kept; stays for trace").

The input adapter leaves a rejected row or statement part out of the input form and lists it, with its row, in the
manifest and the command's output, so that nothing is dropped silently; an item not yet gated (`draft`, or no status of
its own under a `draft` header) still stops a project run.

Made-up fixtures only.
"""
import yaml

from archdef.cli import main
from archdef.common import load_yaml

FORM = "architecture/widget/inputs/requirements.yaml"
MANIFEST = "architecture/widget/inputs/manifest.yaml"
LINK = "syr/out/graph/area-link.yaml"
TONE = "syr/out/graph/area-tone.yaml"


def edit(project, rel, fn):
    p = project / rel
    d = yaml.safe_load(p.read_text())
    fn(d)
    p.write_text(yaml.safe_dump(d, sort_keys=False))


def row(d, rid):
    return next(r for r in d["rows"] if r["id"] == rid)


def walk(nodes):
    for n in nodes or []:
        yield n
        yield from walk(n.get("children"))


def node(d, nid):
    return next(n for r in d["rows"] for n in walk(r.get("tree")) if n["id"] == nid)


def gated(project):
    """The fixture with its draft row and proposals approved and two statement parts rejected at their items gate."""
    edit(project, LINK, lambda d: (row(d, "REQAAF").__setitem__("status", "approved"),
                                   node(d, "CHDAAG").__setitem__("status", "rejected"),
                                   [p.__setitem__("status", "approved") for p in d.get("proposals") or []]))
    edit(project, TONE, lambda d: node(d, "CHDAAB").__setitem__("status", "rejected"))


def form_ids(form):
    return {n["id"] for a in form["areas"] for r in a["rows"] for n in [r, *walk(r.get("tree"))]}


def test_a_project_run_leaves_rejected_nodes_out_and_lists_them_with_their_row(project, capsys):
    gated(project)
    assert main(["inputs", "--project", str(project)]) == 0, capsys.readouterr().err
    out = capsys.readouterr().out
    form = load_yaml(project / FORM)
    ids = form_ids(form)
    assert "CHDAAG" not in ids and "CHDAAB" not in ids                    # not inputs of the thread
    assert {"REQAAF", "CHDAAE", "REQAAA", "CHDAAA"} <= ids                 # their rows and siblings kept
    left = load_yaml(project / MANIFEST)["left out"]
    assert {"id": "CHDAAG", "row": "REQAAF", "sid": "TW-06", "status": "rejected"} in left
    assert {"id": "CHDAAB", "row": "REQAAA", "sid": "TW-01", "status": "rejected"} in left
    assert "2 items rejected at their items gate of SYR left out" in out and "CHDAAG (row TW-06)" in out


def test_a_rejected_row_is_left_out_with_its_statement_parts(project, capsys):
    gated(project)
    edit(project, TONE, lambda d: row(d, "REQAAA").__setitem__("status", "rejected"))
    assert main(["inputs", "--project", str(project)]) == 0, capsys.readouterr().err
    ids = form_ids(load_yaml(project / FORM))
    assert not {"REQAAA", "CHDAAA", "CHDAAB"} & ids
    left = {x["id"] for x in load_yaml(project / MANIFEST)["left out"]}
    assert {"REQAAA", "CHDAAA", "CHDAAB"} <= left


def test_a_draft_node_still_stops_a_project_run(project, capsys):
    gated(project)
    edit(project, LINK, lambda d: node(d, "CHDAAE").__setitem__("status", "draft"))
    before = (project / FORM).read_text()
    assert main(["inputs", "--project", str(project)]) == 1
    err = capsys.readouterr().err
    assert "CHDAAE (child of REQAAF): draft" in err and "ADA.R15" in err
    assert (project / FORM).read_text() == before


def test_a_row_with_no_status_under_a_draft_header_still_stops_a_project_run(project, capsys):
    gated(project)
    edit(project, LINK, lambda d: (d["header"].__setitem__("status", "draft"), row(d, "REQAAF").pop("status")))
    assert main(["inputs", "--project", str(project)]) == 1
    err = capsys.readouterr().err
    assert "REQAAF (row TW-06): draft" in err
    assert "CHDAAG" not in err                                             # rejected: left out, not a stop
