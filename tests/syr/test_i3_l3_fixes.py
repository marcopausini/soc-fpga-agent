"""The two defects of the driver found at L3 (WI-031, I3), each on made-up data: E1 a status written on an item that
inherits it (SYRA-19, §2.4), E2 a null `section` of an `ext-ref` copied from a reconcile reply (SYRA.R178)."""
from types import SimpleNamespace

from syr import reconcile
from syr.review import Graph

REL = "syr/graph/area.yaml"


def make_graph(rows):
    cfg = {"graph": {"parameters": "syr/graph/parameters.yaml", "issues": "syr/graph/issues.yaml"}}
    g = {"header": {"status": "draft"}, "rows": rows}
    store = SimpleNamespace(cfg=cfg, read_graph=lambda rel: g, graph_files=lambda: [REL])
    return Graph(store), g


def test_e1_reworded_child_approved_under_a_draft_row_loses_its_status_when_the_row_is_approved():
    """E1: the child is approved while its row is draft (it then holds `status: approved`); the row approved by the
    same answers file makes the child's status the inherited one, and it is removed."""
    node = {"id": "NODE01", "text": "a node", "reworded_children": [{"id": "CHLD01", "text": "reworded"}]}
    row = {"id": "ROW001", "tree": [node], "reworded_children": [{"id": "CHLD02", "text": "reworded too"}]}
    graph, g = make_graph([row])
    graph.set_status("CHLD01", "approved")
    graph.set_status("CHLD02", "approved")
    assert node["reworded_children"][0]["status"] == "approved" and row["reworded_children"][0]["status"] == "approved"
    graph.set_status("ROW001", "approved")
    assert row["status"] == "approved"
    assert "status" not in node["reworded_children"][0] and "status" not in row["reworded_children"][0]
    assert graph.status("CHLD01") == graph.status("CHLD02") == "approved"


def test_e2_a_null_section_of_an_ext_ref_is_left_out():
    """E2: `ext-ref: [{doc: X, section: null}]` of a reply is written as `ext-ref: [{doc: X}]`."""
    row = {"id": "ROW001"}
    reconcile.set_fields(row, {"ext-ref": [{"doc": "X", "section": None}, {"doc": "Y", "section": "4"}]}, False)
    assert row["ext-ref"] == [{"doc": "X"}, {"doc": "Y", "section": "4"}]
