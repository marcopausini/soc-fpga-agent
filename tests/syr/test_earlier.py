"""Outputs of an earlier method or pilot (specification §3.9), on the fixture project's earlier outputs and the
made-up graph state of `i2d_state` standing for what the import has staged.

Test cases: TC-143 (SYRA.R219, SYRA.R172), the earlier-output parts of TC-125 (SYRA.R219, SYRA.R197 on the page),
TC-115 (SYRA.R170) and TC-123 (SYRA.R173), TC-144 (SYRA.R174).
"""
import hashlib
from types import SimpleNamespace

import pytest

import i2d_state as st
from syr import earlier
from syr.common import load_yaml
from syr.ids import new_ids

DATE = "2026-12-14"


@pytest.fixture
def state(project, monkeypatch):
    st.only_checks(monkeypatch)
    return st.install(project)


def rows_of(project):
    from syr.issues import split_cells
    return {c[0]: c for c in (split_cells(x) for x in project.read("syr/issues.md").splitlines() if x.startswith("| ISS-"))}


def import_end(project, tmp_path, store=None, out=None):
    s = store or project.store(out=out)
    lines, _ = earlier.import_end(s, new_ids(s, tmp_path / "import-run", 7), DATE)
    s.flush()
    return s, lines


def after_import(project):
    """Work-around of a defect of the foundation, reported: `config.load` requires `adopt.graph` to exist for every
    command, while the import removes it when `earlier.replace` names it too (SYRA.R170), so every later command stops
    with exit 1. The tests drop `adopt.graph` after the import."""
    project.edit_config(lambda c: c["adopt"].pop("graph"))
    project.commit_all("import")


def test_tc_143_findings_and_rulings(state, tmp_path):
    """TC-143 (SYRA.R219, SYRA.R172): each answered finding a closed issue item with mark, subtype, `concerns` its row
    (a sentence child mapped to its row), anchors, and a row closed with the chosen option's text naming the answers
    file; the one its answers file does not answer `open`, no recommendation taken; the second file's unanswered one
    `closed` with its recommendation, marked as taken without an answer; the rulings appended once; a second import
    adds neither."""
    s, lines = import_end(state, tmp_path)
    rows = rows_of(state)
    a31, b31, a32, b32 = (rows[f"ISS-{n}"] for n in (18, 19, 20, 21))  # after ISS-17, ISS-13 on the base branch
    assert a31[1:6] == ["Does the reset hold apply to the baud rate and the parity?", "syr/pilot/3.1/reconcile.yaml F1",
                        "project authority", "closed", "Both (answers file syr/answers/pilot-answers.md)"]
    assert b31[2] == "syr/pilot/3.1/reconcile.yaml F2" and b31[4:6] == ["open", ""]
    assert a32[2] == "syr/pilot/3.2/reconcile.yaml F1" and a32[4] == "closed"
    assert a32[5] == ("Keep TBD open (recommendation taken without an answer, under the rule of answers file "
                      "syr/answers/pilot2-answers.md)")
    assert b32[4:6] == ["closed", "Held in reset (answers file syr/answers/pilot2-answers.md)"]
    items = {i["iss"]: i for i in st.graph(state, "issues")["issues"]}
    f1 = items["ISS-18"]
    assert (f1["mark"], f1["subtype"], f1["concerns"], f1["area"]) == ("packed", "gap", [st.IF02], "io")
    assert f1["source"] == [{"section": "3.2", "exact": "shall hold their settings after reset", "role": "requirement-table-row"}]
    assert "reworded" not in f1  # answered: no reworded text held
    assert (items["ISS-19"]["mark"], items["ISS-19"]["subtype"], items["ISS-19"]["concerns"]) == ("condition-added", "contradiction", [st.IF01])
    assert (items["ISS-20"]["subtype"], items["ISS-20"]["concerns"]) == ("gap", [st.PWR05])
    assert items["ISS-21"]["concerns"] == [st.IF03]
    rulings = load_yaml(state.path("syr/rulings.yaml"))["rulings"]
    assert rulings == load_yaml(state.path("syr/pilot/rulings.yaml"))["rulings"]
    before = {r: state.read(r) for r in ("syr/issues.md", "syr/graph/issues.yaml", "syr/rulings.yaml")}
    _, again = import_end(state, tmp_path, store=s)  # the second import (the store of the first: see the report)
    assert {r: state.read(r) for r in before} == before and again == []


def test_tc_125_earlier_finding_answered_before(state, tmp_path):
    """TC-125, the parts of this build: the answered finding of the earlier-findings file, raised on a sentence child of
    row DUT-IF-02, imported on that row (SYRA.R219); a new finding equal to it is listed on the review page as answered
    before, under the earlier issue, the earlier answer as its recommendation, and asks no question (SYRA.R197)."""
    import_end(state, tmp_path)
    after_import(state)
    st.write_gate(state, st.items_record(answered=[{"issue": "ISS-18", "mark": "packed", "quotes": [
        {"section": "3.2", "exact": "hold their settings", "role": "requirement-table-row"}]}]))
    text = state.read("syr/review/items-2.1.md")
    block = text.split("## Answered before")[1].split("## Questions on areas")[0]
    assert "### ISS-18: Does the reset hold apply to the baud rate and the parity?" in block
    assert "Recommendation, the earlier answer: Both (answers file syr/answers/pilot-answers.md)" in block
    assert not any(q.get("issue") == "ISS-18" for q in load_yaml(state.path("syr/review/items-2.1.yaml"))["questions"])


def test_tc_115_replaced_files_removed_and_reserved(state, tmp_path):
    """TC-115, SYRA.R170: the files of `earlier.replace` removed at the end of the import; their identifiers that no
    new file holds in `reserved.yaml` (the `sentence-child` items among them), those of the new files not."""
    import_end(state, tmp_path)
    assert not state.path("syr/stated/graph.yaml").exists()
    assert not state.path("syr/pilot/split-tree/split-tree.yaml").exists()
    res = load_yaml(state.path("syr/stated/reserved.yaml"))["reserved"]
    assert sorted(r["id"] for r in res) == ["DAF2VY", "DRD9MQ", "E52JVO"]
    assert all(r["file"] == "syr/stated/graph.yaml" and r["date"] == DATE for r in res)


def test_tc_115_under_out(state, tmp_path):
    """SYRA.R170 with SYRA.R218: under `--out`, the files only the project holds are not removed but named in the
    folder's `syr/removed.yaml`; the project unchanged."""
    out = tmp_path / "out"
    out.mkdir()
    head = state.head()
    s, _ = import_end(state, tmp_path, out=out)
    assert state.path("syr/stated/graph.yaml").exists() and state.head() == head
    assert state.git("status", "--porcelain").strip() == ""
    assert load_yaml(out / "syr/removed.yaml")["removed"] == ["syr/pilot/split-tree/split-tree.yaml", "syr/stated/graph.yaml"]
    assert any("removed under --out" in h or "only the project holds it" in h for _, h in s.removals)


def test_tc_123_chapter_graph_removed(state, tmp_path):
    """TC-123, SYRA.R173: when the last unit of chapter 3 is run, the earlier graph of chapter 3 is removed and its
    identifiers written to `reserved.yaml`; a chapter without such a file removes nothing."""
    s = state.store()
    assert earlier.graphs_of_chapter(s.cfg, "3") == ["syr/graph/3.yaml"] and earlier.chapter_done(s, "2", DATE) == []
    lines = earlier.chapter_done(s, "3", DATE)
    s.flush()
    assert lines and not state.path("syr/graph/3.yaml").exists()
    res = load_yaml(state.path("syr/stated/reserved.yaml"))["reserved"]
    assert sorted(r["id"] for r in res) == sorted(["92VNY4", "7M8857", "4TJN8D", "DVI3VR"])


def test_tc_144_other_files_unchanged(state, tmp_path):
    """TC-144 (SYRA.R174), the part of this build: the architecture-definition graph under `syr/graph/` and the product
    tree byte-identical after the earlier outputs, a gate, its answers and `syr review`."""
    def digest(rel):
        return hashlib.sha256(state.path(rel).read_bytes()).hexdigest()
    keep = ("syr/graph/architecture.yaml", "syr/tree/product-tree.yaml", "sources/spec.html", "syr/areas/areas.yaml")
    before = {r: digest(r) for r in keep}
    import_end(state, tmp_path)
    after_import(state)
    st.write_gate(state, st.items_record(chapter="2"))
    assert st.answer(state, "items-2.1", "Q1a Q2a Q3a Q0y\n") == 0
    assert state.syr("review", "items-2.1") == 0
    assert {r: digest(r) for r in keep} == before


def test_import_earlier_hook(state, tmp_path):
    """The function the import calls (`importer.EARLIER_HOOK`), given an import as the `Import` docstring of I2b states
    it: the issue items added to the import's staged list and staged with its `write_issue_file`, a sentence child
    mapped by the import's `adopted_children`, the lines given to its `info`."""
    s = state.store()
    rel = s.cfg["graph"]["issues"]
    gdata = s.read_yaml(rel)
    infos = []
    imp = SimpleNamespace(store=s, ids=new_ids(s, tmp_path / "import-run", 7), date=DATE, book=None,
                          issue_items=gdata["issues"], adopted_children={"E52JVO": "DUT-IF-02"}, info=infos.append,
                          write_issue_file=lambda: s.write_yaml(rel, gdata))
    n = len(imp.issue_items)
    earlier.import_earlier(imp)
    s.flush()
    items = {i["iss"]: i for i in st.graph(state, "issues")["issues"]}
    assert len(items) == n + 4 and items["ISS-18"]["concerns"] == [st.IF02]
    assert any("ISS-18" in x for x in infos) and any("SYRA.R170" in x for x in infos)
    assert not state.path("syr/stated/graph.yaml").exists()


def test_tc_143_second_import_new_process(state, tmp_path):
    """TC-143, the second import in a new process: the earlier graph file is gone (SYRA.R170) and the issue file staged
    again by the import without the items of the first; no issue row is appended twice, each item is written again
    with its number, and the finding raised on a sentence child of the removed file concerns the row its quote names."""
    import_end(state, tmp_path)
    after_import(state)
    rows_before = state.read("syr/issues.md")
    s = state.store()
    rel = s.cfg["graph"]["issues"]
    g = s.read_yaml(rel)
    g["issues"] = [i for i in g["issues"] if i["iss"] not in ("ISS-18", "ISS-19", "ISS-20", "ISS-21")]
    s.write_yaml(rel, g)
    _, lines = import_end(state, tmp_path, store=s)
    assert state.read("syr/issues.md") == rows_before
    items = {i["iss"]: i for i in st.graph(state, "issues")["issues"]}
    assert items["ISS-18"]["concerns"] == [st.IF02] and items["ISS-21"]["concerns"] == [st.IF03]
    assert not any("ISS-2" in x and "removed" in x for x in lines)
