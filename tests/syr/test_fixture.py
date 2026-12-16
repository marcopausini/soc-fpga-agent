"""The made-up fixture project of evaluation §3 holds what its fixture list states (see `conftest.py`), and the
walkers of the data forms (§2.4) read it. No SFU content (SYRA.R57)."""
from syr.common import sha256_file
from syr.forms import CHILD, OLD, PROPOSAL, REWORDED, ROW, ids_in, walk_graph
from syr.issues import IssueBook


def test_fixture_list(project):
    cfg = project.config
    html = project.read("sources/spec.html")
    assert sha256_file(project.path(cfg["source"]["file"])) == cfg["source"]["sha256"]
    for h in ("<h1>1 Introduction</h1>\n<h2>1.1", "<h1>3 Tables</h1>\n<h2>3.1", "Stub: content to be added.", "§2.1a",
              "Withdrawn in version 2", "TBD mA", "<td>OI-7</td><td>Is the status pin active high?</td><td>§2.1</td><td>Closed</td>"):
        assert h in html, h
    assert html.count("<p>The value is reserved.</p>") == 2
    assert "The DUT" in html and cfg["system_names"] == ["The DUT"]

    texts = [p["text"] for p in project.yaml("syr/stated/passages.yaml")["passages"]]
    assert "The ports are disabled while the supply voltage is low." in texts  # edited in the source
    assert "The DUT should draw little current." not in texts  # added in the source
    assert "The supply is monitored." in texts  # removed from the source
    assert texts.count("The value is reserved.") == 2
    flat = project.yaml("syr/stated/graph.yaml")["items"]
    assert sum(1 for i in flat if i.get("basis") == "sentence-child") == 2

    tree = project.yaml("syr/tree/product-tree.yaml")["items"]
    kinds = [(i["kind"], i.get("origin"), i.get("status"), i.get("owner")) for i in tree]
    assert kinds.count(("external", None, None, None)) == 2
    assert ("element", "developed", "draft", "SYR") in kinds
    assert sum(1 for i in tree if i.get("origin") == "developed" and not i.get("status")) == 2
    assert any(i["kind"] == "interface" and "EXTHST" in i["ends"] and i.get("note") for i in tree)

    earlier = project.yaml("syr/graph/3.yaml")["items"]
    iss = [i for i in earlier if i["kind"] == "issue"]
    anchored = {i["id"]: i["source"][0]["section"] for i in earlier if i["kind"] != "issue"}
    assert sorted(anchored[c] for i in iss for c in i["concerns"]) == ["3.1", "3.2"]
    book = IssueBook(project.store())
    assert all(book.is_open(i["iss"]) for i in iss)
    assert "syr/graph/architecture.yaml" not in project.store().graph_files()


def test_walk_graph_and_ids():
    g = {"header": {}, "rows": [{"id": "ROWAA2", "reworded_subrequirements": [{"id": "RWDAA2"}],
                                 "subrequirements": [{"id": "NODAA2", "subrequirements": [{"id": "NODAB2", "reworded_subrequirements": [{"id": "RWDAB2"}]}]}],
                                 "old_tree": [{"id": "OLDAA2"}]}],
         "proposals": [{"id": "PRPAA2"}]}
    got = [(k, i["id"], (h or {}).get("id")) for k, i, h in walk_graph(g)]
    assert got == [(ROW, "ROWAA2", None), (REWORDED, "RWDAA2", "ROWAA2"), (CHILD, "NODAA2", "ROWAA2"),
                   (CHILD, "NODAB2", "NODAA2"), (REWORDED, "RWDAB2", "NODAB2"), (OLD, "OLDAA2", "ROWAA2"),
                   (PROPOSAL, "PRPAA2", None)]
    assert ids_in(g) == ["ROWAA2", "RWDAA2", "NODAA2", "NODAB2", "RWDAB2", "OLDAA2", "PRPAA2"]
